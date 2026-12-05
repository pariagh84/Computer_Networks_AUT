"""Test injected interfaces with doubles; these do not implement DNS or relay."""
from unittest.mock import Mock

from common.exceptions import MailError
from tests.support import ServerCase


class ExtensionTests(ServerCase):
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
