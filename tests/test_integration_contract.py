"""Test injected interfaces with doubles; these do not implement DNS or relay."""
from unittest.mock import Mock
import json

from common.protocol import recv_message, send_message

from common.exceptions import MailError
from tests.support import ServerCase


class ExtensionTests(ServerCase):
    def attachment_fixture(self):
        c = self.account('alice')
        draft = c.new_mail('alice@a.test')
        c.send(draft)
        # A future Part 3 database restored under a text-only server.
        metadata = [{'name': 'a.txt', 'size': 3, 'sha256': '0' * 64}]
        with self.server.storage.connection() as db:
            db.execute('UPDATE messages SET attachments=?',
                       (json.dumps(metadata),))
        return c, draft

    def test_fetch_without_attachment_transport_fails_before_success(self):
        """Expected: restored attachment mail gets 451, stays unread and intact."""
        c, draft = self.attachment_fixture()
        self.assertEqual(c.fetch(draft['msg_id'])['code'], 451)
        self.assertFalse(c.list_messages()['messages'][0]['read'])

    def test_fetch_transfer_failure_closes_without_json_in_file(self):
        """Expected: after FETCH JSON/raw bytes, unexpected failure ends in EOF."""
        c, draft = self.attachment_fixture()
        transfer = Mock()

        def fail_after_bytes(mail, sock):
            sock.sendall(b'a')
            raise RuntimeError('synthetic transfer failure')

        transfer.send_after_fetch.side_effect = fail_after_bytes
        self.server.dispatcher.attachments = transfer
        send_message(c.sock, {'type': 'FETCH', 'msg_id': draft['msg_id']})
        self.assertEqual(recv_message(c.sock)['code'], 200)
        data = bytearray()
        while chunk := c.sock.recv(4096):
            data.extend(chunk)
        self.assertEqual(bytes(data), b'a')
        self.assertEqual(self.client().quit()['code'], 200)

    def test_relay_hook_and_failure(self):
        """Expected: external SEND invokes gateway once; failures propagate."""
        c = self.account('alice')
        gateway = Mock()
        self.server.dispatcher.relay = gateway
        draft = c.new_mail('bob@b.test')
        gateway.deliver.side_effect = MailError(451, 'Destination timeout')
        self.assertEqual(c.send(draft)['code'], 451)
        gateway.deliver.assert_called_once()
        self.assertEqual(gateway.deliver.call_args.args[0]['from'], 'alice@a.test')
        self.assertEqual(c.list_messages()['messages'], [])

    def test_missing_msg_id(self):
        """Expected: SEND without UUID=400, with no inbox mutation."""
        c = self.account('alice')
        self.assertEqual(c.request({'type': 'SEND', 'to': 'alice@a.test',
                                    'subject': '', 'body': '',
                                    'attachments': []})['code'], 400)
        self.assertEqual(c.list_messages()['messages'], [])
