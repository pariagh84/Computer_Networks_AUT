from common.protocol import recv_message, send_message
from mailserver.handlers import Session, State
from tests.support import ServerCase


class AuthTests(ServerCase):
    def test_register_no_login(self):
        """Expected: REGISTER=200, subsequent LIST=403 until LOGIN."""
        c = self.client()
        self.assertEqual(c.register('alice', 'pw'), {'type': 'REGISTER', 'code': 200})
        self.assertEqual(c.list_messages()['code'], 403)

    def test_duplicate(self):
        """Expected: duplicate account=409, original password remains valid."""
        c = self.client()
        self.assertEqual(c.register('alice', 'pw')['code'], 200)
        self.assertEqual(c.register('alice', 'other')['code'], 409)
        self.assertEqual(c.login('alice', 'pw')['code'], 200)

    def test_login(self):
        """Expected: unknown/wrong password=401; correct=200; repeat=403."""
        c = self.client()
        self.assertEqual(c.login('nobody', 'pw')['code'], 401)
        c.register('alice', 'pw')
        self.assertEqual(c.login('alice', 'bad')['code'], 401)
        self.assertEqual(c.login('alice', 'pw')['code'], 200)
        self.assertEqual(c.login('alice', 'pw')['code'], 403)
        self.assertEqual(c.register('bob', 'pw')['code'], 403)

    def test_salted_passwords(self):
        """Expected: distinct random salts/hashes, no plaintext password column."""
        c = self.client()
        c.register('alice', 'secret-marker')
        c.register('bob', 'secret-marker')
        with self.server.storage.connection() as db:
            rows = db.execute('SELECT * FROM users ORDER BY user').fetchall()
        self.assertNotEqual(rows[0]['salt'], rows[1]['salt'])
        self.assertNotEqual(rows[0]['password_hash'], rows[1]['password_hash'])
        self.assertEqual(len(rows[0]['salt']), 16)
        self.assertEqual(rows[0]['iterations'], 600000)
        self.assertNotIn('password', rows[0].keys())
        self.assertNotIn(b'secret-marker', self.config.database_path.read_bytes())

    def test_quit_all_states(self):
        """Expected: 200 then EOF in unauthenticated/user/peer states."""
        for authenticated in (False, True):
            c = self.account('alice') if authenticated else self.client()
            sock = c.sock
            send_message(sock, {'type': 'QUIT'})
            self.assertEqual(recv_message(sock), {'type': 'QUIT', 'code': 200})
            self.assertEqual(sock.recv(1), b'')
        # Peer cannot be reached on the wire until Part 2 is installed.
        result = self.server.dispatcher.handle({'type': 'QUIT'},
                                               Session(state=State.PEER), None)
        self.assertEqual(result['code'], 200)

    def test_sql_injection_is_data(self):
        """Expected: SQL-looking username is stored as data; users table survives."""
        c = self.account("x'; DROP TABLE users; --")
        self.assertEqual(c.list_messages()['code'], 200)
        self.assertEqual(self.client().register('normal', 'pw')['code'], 200)


def invalid_account_case(user, password):
    def test(self):
        c = self.client()
        self.assertEqual(c.register(user, password)['code'], 400)
    test.__doc__ = 'Expected: invalid account fields return 400, create no account.'
    return test


for name, pair in {
    'empty_user': ('', 'pw'), 'at_user': ('a@a.test', 'pw'),
    'empty_password': ('alice', ''), 'wrong_user_type': (5, 'pw'),
    'wrong_password_type': ('alice', []),
}.items():
    setattr(AuthTests, 'test_' + name, invalid_account_case(*pair))
