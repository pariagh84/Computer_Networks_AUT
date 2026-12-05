from pathlib import Path

from mailserver.config import Config
from mailserver.server import MailServer
from tests.support import ServerCase


class PersistenceTests(ServerCase):
    def test_restart_accounts_mail_read_delete_history(self):
        """Expected: accounts/mail/read/deletion/history all survive server restart."""
        alice = self.account('alice')
        bob = self.account('bob')
        read = alice.new_mail('bob@a.test', 'read')
        deleted = alice.new_mail('bob@a.test', 'deleted')
        unread = alice.new_mail('bob@a.test', 'unread')
        for draft in (read, deleted, unread):
            self.assertEqual(alice.send(draft)['code'], 200)
        bob.fetch(read['msg_id'])
        bob.delete(deleted['msg_id'])
        self.restart()
        alice, bob = self.client(), self.client()
        self.assertEqual(alice.list_messages()['code'], 403)
        self.assertEqual(alice.login('alice', 'test-secret')['code'], 200)
        self.assertEqual(bob.login('bob', 'test-secret')['code'], 200)
        inbox = {m['msg_id']: m['read'] for m in bob.list_messages()['messages']}
        self.assertEqual(inbox, {read['msg_id']: True, unread['msg_id']: False})
        self.assertEqual(bob.fetch(deleted['msg_id'])['code'], 404)
        self.assertEqual(alice.send(deleted)['code'], 200)
        self.assertEqual(len(bob.list_messages()['messages']), 2)
        self.assertEqual(alice.send(dict(deleted, body='changed'))['code'], 409)

    def test_independent_databases(self):
        """Expected: two domains have independent accounts and inboxes."""
        other = MailServer(Config('b.test', '127.0.0.1', 0,
                                  Path(self.temp.name) / 'other'))
        try:
            self.account('alice')
            self.assertFalse(other.storage.authenticate('alice', 'test-secret'))
            other.storage.register('alice', 'other-password')
            self.assertTrue(other.storage.authenticate('alice', 'other-password'))
            self.assertFalse(self.server.storage.authenticate('alice',
                                                               'other-password'))
        finally:
            other.server_close()

    def test_domain_database_guard(self):
        """Expected: accidentally reusing another domain's database is rejected."""
        with self.assertRaises(ValueError):
            MailServer(Config('b.test', '127.0.0.1', 0, Path(self.temp.name)))
