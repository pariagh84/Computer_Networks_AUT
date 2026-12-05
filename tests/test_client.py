import socket
import sqlite3
import threading
import time
import uuid
from unittest.mock import patch

from client.client import Client
from client.cli import display
from common.exceptions import ProtocolError
from common.protocol import recv_message, send_message
from tests.support import ServerCase


class ClientTests(ServerCase):
    def test_retry_requires_original_login(self):
        """Expected: retry before login/as Bob keeps Alice draft, sends nothing."""
        c = self.account('alice')
        self.account('bob')
        draft = c.new_mail('bob@a.test', 'private draft')
        with patch.object(self.server.storage, 'deliver',
                          side_effect=sqlite3.OperationalError):
            self.assertEqual(c.send(draft)['code'], 451)
        c.connect()
        with self.assertRaises(ValueError):
            c.retry(draft['msg_id'])
        c.login('bob', 'test-secret')
        with self.assertRaises(ValueError):
            c.retry(draft['msg_id'])
        self.assertIn(draft['msg_id'], c.pending)
        self.assertEqual(c.list_messages()['messages'], [])
        c.connect()
        c.login('alice', 'test-secret')
        self.assertEqual(c.retry(draft['msg_id'])['code'], 200)

    def test_pending_snapshot_cannot_be_overwritten(self):
        """Expected: editing pending snapshots/reusing an in-flight ID is safe."""
        c = self.account('alice')
        draft = c.new_mail('alice@a.test', 'original')
        with patch.object(self.server.storage, 'deliver',
                          side_effect=sqlite3.OperationalError):
            c.send(draft)
        c.pending[draft['msg_id']]['subject'] = 'mutated'
        with self.assertRaises(ValueError):
            c.send(dict(draft, subject='different'))
        self.assertEqual(c.retry(draft['msg_id'])['code'], 200)
        self.assertEqual(c.fetch(draft['msg_id'])['mail']['subject'], 'original')

    def test_retry_rejects_different_server(self):
        """Expected: changed endpoint cannot send or erase an original draft."""
        c = self.account('alice')
        draft = c.new_mail('alice@a.test')
        with patch.object(self.server.storage, 'deliver',
                          side_effect=sqlite3.OperationalError):
            c.send(draft)
        original = c.port
        c.port = original + 1
        try:
            with self.assertRaises(ValueError):
                c.retry(draft['msg_id'])
        finally:
            c.port = original
        self.assertEqual(c.retry(draft['msg_id'])['code'], 200)

    def test_invalid_client_timeout(self):
        """Expected: invalid numeric settings fail before any socket opens."""
        for timeout in (float('nan'), float('inf'), 0, -1):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                Client(timeout=timeout)
        for port in (0, -1, 65536, True, 2.5):
            with self.subTest(port=port), self.assertRaises(ValueError):
                Client(port=port)

    def test_uuid_generation(self):
        """Expected: new drafts get distinct valid UUID4 values."""
        c = self.client()
        a, b = c.new_mail('a@a.test'), c.new_mail('a@a.test')
        self.assertEqual(uuid.UUID(a['msg_id']).version, 4)
        self.assertNotEqual(a['msg_id'], b['msg_id'])

    def test_manual_retry_keeps_snapshot(self):
        """Expected: 451 retains exact original draft; retry reuses UUID/content."""
        c = self.account('alice')
        draft = c.new_mail('alice@a.test', 'original')
        original_id = draft['msg_id']
        with patch.object(self.server.storage, 'deliver',
                          side_effect=sqlite3.OperationalError) as deliver:
            self.assertEqual(c.send(draft)['code'], 451)
            self.assertEqual(deliver.call_count, 1)  # No automatic retry.
        draft['subject'] = 'edited elsewhere'
        self.assertEqual(c.retry(original_id)['code'], 200)
        self.assertEqual(c.fetch(original_id)['mail']['subject'], 'original')
        self.assertNotIn(original_id, c.pending)

    def test_reconnect_requires_login(self):
        """Expected: connect clears authentication; LIST returns 403 until login."""
        c = self.account('alice')
        c.connect()
        self.assertIsNone(c.user)
        self.assertEqual(c.list_messages()['code'], 403)
        self.assertEqual(c.login('alice', 'test-secret')['code'], 200)

    def test_display(self):
        """Expected: CLI renders error reason/code and read/unread states."""
        self.assertIn('401: Invalid credentials', display(
            {'type': 'LOGIN', 'code': 401, 'message': 'Invalid credentials'}))
        for read in (False, True):
            text = display({'type': 'LIST', 'code': 200, 'messages': [
                {'msg_id': 'id', 'from': 'a', 'to': 'b', 'subject': 'سلام',
                 'read': read}]})
            self.assertIn('[read]' if read else '[unread]', text.replace(' ', ''))

    def test_sequential_exchange_from_threads(self):
        """Expected: shared client lock preserves complete request/reply order."""
        c = self.account('alice')
        results = []
        threads = [threading.Thread(target=lambda: results.append(
            c.list_messages())) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
        self.assertEqual(results, [{'type': 'LIST', 'code': 200,
                                   'messages': []}] * 5)

    def test_timeout_closes_and_preserves_draft(self):
        """Expected: timeout drops old socket/auth; draft retained; no next send."""
        c = self.account('alice')
        c.sock.settimeout(0.05)
        draft = c.new_mail('alice@a.test')
        original = self.server.storage.deliver

        def delayed(mail):
            time.sleep(0.15)
            return original(mail)

        with patch.object(self.server.storage, 'deliver', side_effect=delayed):
            with self.assertRaises(TimeoutError):
                c.send(draft)
            self.assertIsNone(c.sock)
            self.assertIsNone(c.user)
            with self.assertRaises(ConnectionError):
                c.list_messages()
            time.sleep(0.2)
        self.assertIn(draft['msg_id'], c.pending)
        c.connect()
        self.assertEqual(c.list_messages()['code'], 403)
        c.login('alice', 'test-secret')
        self.assertEqual(c.retry(draft['msg_id'])['code'], 200)
        self.assertEqual(len(c.list_messages()['messages']), 1)

    def test_bad_response_closes(self):
        """Expected: wrong response command forces close to prevent desync."""
        c = self.client()
        with patch.object(self.server.dispatcher, 'handle',
                          return_value={'type': 'LOGIN', 'code': 200}):
            with self.assertRaises(ProtocolError):
                c.list_messages()
        self.assertIsNone(c.sock)

    def test_malformed_success_closes(self):
        """Expected: malformed success payloads close socket without CLI crashes."""
        cases = [
            ({"type": "LIST"}, {"type": "LIST", "code": 200}),
            ({"type": "LIST"}, {"type": "LIST", "code": 200, "messages": {}}),
            ({"type": "LIST"}, {"type": [], "code": 200}),
            ({"type": "LIST"}, {"type": "ERROR", "code": 200}),
            ({"type": "LIST"}, {"type": "LIST", "code": 999}),
            ({"type": "FETCH", "msg_id": str(uuid.uuid4())},
             {"type": "FETCH", "code": 200, "mail": []}),
            ({"type": "SEND", "msg_id": str(uuid.uuid4())},
             {"type": "SEND", "code": 200, "msg_id": str(uuid.uuid4())}),
        ]
        for request, reply in cases:
            with self.subTest(reply=reply):
                c = self.client()
                with patch.object(self.server.dispatcher, "handle", return_value=reply):
                    with self.assertRaises(ProtocolError):
                        c.request(request)
                self.assertIsNone(c.sock)
                self.assertIsNone(c.user)

    def test_malformed_mail_fields_close(self):
        """Expected: nonboolean read and missing full-mail fields are rejected."""
        c = self.account("alice")
        draft = c.new_mail("alice@a.test")
        c.send(draft)
        mail = c.fetch(draft["msg_id"])["mail"]
        for key in mail:
            with self.subTest(missing=key):
                malformed = dict(mail)
                del malformed[key]
                c = self.client()
                reply = {"type": "FETCH", "code": 200, "mail": malformed}
                with patch.object(self.server.dispatcher, "handle", return_value=reply):
                    with self.assertRaises(ProtocolError):
                        c.fetch(draft["msg_id"])
                self.assertIsNone(c.sock)
        mail["read"] = "false"
        c = self.client()
        with patch.object(self.server.dispatcher, "handle", return_value={
                "type": "LIST", "code": 200, "messages": [mail]}):
            with self.assertRaises(ProtocolError):
                c.list_messages()

    def test_error_with_extra_fields_is_accepted(self):
        """Expected: legitimate errors and extra reply fields stay compatible."""
        c = self.client()
        reply = {"type": "LIST", "code": 403, "message": "Login first", "extra": 1}
        with patch.object(self.server.dispatcher, "handle", return_value=reply):
            self.assertEqual(c.list_messages(), reply)
        self.assertIsNotNone(c.sock)
