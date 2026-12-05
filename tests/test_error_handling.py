import socket
import sqlite3
import struct
import uuid
from unittest.mock import patch

from common.protocol import encode_message, recv_message, send_message
from mailserver.handlers import Session, State
from tests.support import ServerCase


class ErrorTests(ServerCase):
    def test_internal_send_failure_keeps_message_id(self):
        """Expected: internal SEND=451 echoes UUID, redacts details, closes TCP."""
        c = self.account('alice')
        draft = c.new_mail('alice@a.test')
        with patch.object(self.server.storage, 'deliver',
                          side_effect=RuntimeError('private-content')):
            reply = c.send(draft)
        self.assertEqual(reply, {'type': 'SEND', 'code': 451,
                                 'msg_id': draft['msg_id'],
                                 'message': 'Internal server failure'})
        self.assertEqual(c.sock.recv(1), b'')
        self.assertIn(draft['msg_id'], c.pending)

    def test_bad_types_and_unknown_commands(self):
        """Expected: unknown/missing/lowercase/non-string type=ERROR 400."""
        c = self.client()
        for value in (None, '', 'list', 'BOGUS', 4, [], {}):
            send_message(c.sock, {'type': value})
            r = recv_message(c.sock)
            self.assertEqual((r['type'], r['code']), ('ERROR', 400))
        send_message(c.sock, {})
        self.assertEqual(recv_message(c.sock)['code'], 400)

    def test_required_fields(self):
        """Expected: missing account fields=400 and connection remains usable."""
        c = self.client()
        for request in ({'type': 'REGISTER'}, {'type': 'LOGIN', 'user': 'a'}):
            send_message(c.sock, request)
            self.assertEqual(recv_message(c.sock)['code'], 400)
        self.assertEqual(c.register('alice', 'pw')['code'], 200)

    def test_extra_fields_ignored(self):
        """Expected: valid requests ignore extra fields."""
        c = self.client()
        self.assertEqual(c.request({'type': 'REGISTER', 'user': 'a',
                                    'password': 'pw', 'extra': {'x': 2}})
                         ['code'], 200)

    def test_state_permissions(self):
        """Expected: unauthenticated mail/RELAY=403; HELLO=451; user HELLO=403."""
        c = self.client()
        for command in ('SEND', 'LIST', 'FETCH', 'DELETE', 'RELAY'):
            self.assertEqual(c.request({'type': command})['code'], 403)
        self.assertEqual(c.request({'type': 'HELLO', 'domain': 'b.test'})
                         ['code'], 451)
        c.register('alice', 'pw')
        c.login('alice', 'pw')
        for command in ('HELLO', 'RELAY', 'REGISTER', 'LOGIN'):
            self.assertEqual(c.request({'type': command})['code'], 403)
        for command in ('LIST', 'SEND', 'FETCH', 'DELETE', 'LOGIN', 'HELLO'):
            self.assertEqual(self.server.dispatcher.handle(
                {'type': command}, Session(state=State.PEER), None)['code'], 403)

    def test_invalid_fetch_delete_ids(self):
        """Expected: FETCH/DELETE missing, non-string, invalid UUID=400."""
        c = self.account('alice')
        for command in ('FETCH', 'DELETE'):
            for value in ('bad', None, [], 3):
                self.assertEqual(c.request({'type': command, 'msg_id': value})
                                 ['code'], 400)

    def test_invalid_lengths_close(self):
        """Expected: invalid length=400 followed by EOF; server still accepts."""
        for length in (0, 1048577):
            c = self.client()
            c.sock.sendall(struct.pack('!I', length))
            self.assertEqual(recv_message(c.sock)['code'], 400)
            self.assertEqual(c.sock.recv(1), b'')
        self.assertEqual(self.client().quit()['code'], 200)

    def test_invalid_payload_keeps_boundary(self):
        """Expected: invalid complete payload=400; subsequent QUIT still works."""
        for payload in (b'{', b'[]', b'\xff', b'{"x":NaN}'):
            c = self.client()
            c.sock.sendall(struct.pack('!I', len(payload)) + payload +
                           encode_message({'type': 'QUIT'}))
            self.assertEqual(recv_message(c.sock)['code'], 400)
            self.assertEqual(recv_message(c.sock)['code'], 200)

    def test_server_timeout_closes(self):
        """Expected: incomplete header times out and connection closes."""
        self.server.config = type(self.config)(
            domain='a.test', host='127.0.0.1', port=0,
            data_dir=self.config.data_dir, timeout=0.1)
        c = self.client()
        c.sock.sendall(b'\x00')
        self.assertEqual(c.sock.recv(1), b'')
        self.assertEqual(self.client().quit()['code'], 200)

    def test_disconnect_mid_frame(self):
        """Expected: truncated header/payload affect only that connection."""
        for data in (b'\x00', struct.pack('!I', 20) + b'{'):
            c = self.client()
            c.sock.sendall(data)
            c.close()
        self.assertEqual(self.client().quit()['code'], 200)

    def test_internal_failure_isolated(self):
        """Expected: unexpected failure=451 + close, other connections survive."""
        c = self.client()
        with patch.object(self.server.dispatcher, '_execute',
                          side_effect=RuntimeError('private body')):
            self.assertEqual(c.request({'type': 'QUIT'}), {
                'type': 'QUIT', 'code': 451, 'message': 'Internal server failure'})
        self.assertEqual(self.client().quit()['code'], 200)

    def test_logs_redact_private_values(self):
        """Expected: logs include code/cause/UUID but exclude credentials/content."""
        with self.assertLogs('minimail', level='INFO') as capture:
            c = self.client()
            c.register('alice', 'password-marker')
            c.login('alice', 'password-marker')
            draft = c.new_mail('alice@a.test', 'subject-marker', 'body-marker')
            c.send(draft)
            c.fetch(draft['msg_id'])
            with patch.object(self.server.storage, 'list_messages',
                              side_effect=sqlite3.OperationalError('private-sql')):
                self.assertEqual(c.list_messages()['code'], 451)
        logs = '\n'.join(capture.output)
        for secret in ('password-marker', 'subject-marker', 'body-marker',
                       'private-sql'):
            self.assertNotIn(secret, logs)
        self.assertIn(draft['msg_id'], logs)
        self.assertIn('code=200', logs)
        self.assertIn('OperationalError', logs)

    def test_incomplete_mail_hidden(self):
        """Expected: complete=0 rows cannot be listed/fetched/deleted."""
        c = self.account('alice')
        draft = c.new_mail('alice@a.test')
        c.send(draft)
        with self.server.storage.connection() as db:
            db.execute('UPDATE messages SET complete=0')
        self.assertEqual(c.list_messages()['messages'], [])
        self.assertEqual(c.fetch(draft['msg_id'])['code'], 404)
        self.assertEqual(c.delete(draft['msg_id'])['code'], 404)
