import concurrent.futures
import threading

from tests.support import ServerCase


class ConcurrencyTests(ServerCase):
    def test_conflicting_delivery_race(self):
        """Expected: racing different contents for one ID yield one 200/four 409."""
        owner = self.account('alice')
        draft = owner.new_mail('alice@a.test')
        barrier = threading.Barrier(5)

        def run(index):
            c = self.client()
            c.login('alice', 'test-secret')
            barrier.wait(timeout=10)
            return index, c.send(dict(draft, body=str(index)))['code']

        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            results = list(pool.map(run, range(5)))
        self.assertEqual(sorted(code for _, code in results),
                         [200, 409, 409, 409, 409])
        winner = next(index for index, code in results if code == 200)
        self.assertEqual(len(owner.list_messages()['messages']), 1)
        self.assertEqual(owner.fetch(draft['msg_id'])['mail']['body'],
                         str(winner))

    def test_five_clients_isolated(self):
        """Expected: five simultaneous sessions each see only their own mail."""
        barrier = threading.Barrier(5)

        def run(index):
            c = self.account(f'user{index}')
            barrier.wait(timeout=10)
            d = c.new_mail(f'user{index}@a.test', str(index))
            self.assertEqual(c.send(d)['code'], 200)
            inbox = c.list_messages()['messages']
            self.assertEqual(len(inbox), 1)
            self.assertEqual(inbox[0]['from'], f'user{index}@a.test')
            return c.fetch(d['msg_id'])['mail']['subject']

        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            self.assertEqual(set(pool.map(run, range(5))), set(map(str, range(5))))

    def test_registration_race(self):
        """Expected: simultaneous same username yields one 200 and four 409."""
        barrier = threading.Barrier(5)

        def run(_):
            c = self.client()
            barrier.wait(timeout=10)
            return c.register('same', 'pw')['code']

        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            self.assertEqual(sorted(pool.map(run, range(5))),
                             [200, 409, 409, 409, 409])

    def test_duplicate_delivery_race(self):
        """Expected: five concurrent identical deliveries=200 and one inbox row."""
        self.account('alice')
        bob = self.account('bob')
        draft = bob.new_mail('bob@a.test')
        barrier = threading.Barrier(5)

        def run(_):
            c = self.client()
            c.login('alice', 'test-secret')
            barrier.wait(timeout=10)
            return c.send(draft)['code']

        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            self.assertEqual(list(pool.map(run, range(5))), [200] * 5)
        self.assertEqual(len(bob.list_messages()['messages']), 1)

    def test_slow_and_disconnected_client(self):
        """Expected: incomplete slow frame holds no lock; five other clients finish."""
        slow = self.client()
        slow.sock.sendall(b'\x00')
        broken = self.client()
        broken.close()
        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            responses = list(pool.map(lambda _: self.client().quit()['code'],
                                      range(5)))
        self.assertEqual(responses, [200] * 5)

    def test_shutdown_wakes_idle_clients(self):
        """Expected: shutdown joins workers despite idle sockets."""
        c = self.client()
        self.assertEqual(c.list_messages()['code'], 403)
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(c.sock.recv(1), b'')
