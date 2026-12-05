"""Isolated real TCP server and temporary database per test."""
import tempfile
import threading
import unittest
from pathlib import Path

from client.client import Client
from mailserver.config import Config
from mailserver.server import MailServer


class ServerCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.clients = []
        self.config = Config(domain='a.test', host='127.0.0.1', port=0,
                             data_dir=Path(self.temp.name), timeout=3)
        self.start()
        self.addCleanup(self.stop)

    def start(self) -> None:
        self.server = MailServer(self.config)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def stop(self) -> None:
        for client in self.clients:
            client.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())

    def restart(self) -> None:
        self.stop()
        self.start()

    def client(self) -> Client:
        client = Client(*self.server.server_address, timeout=3)
        client.connect()
        self.clients.append(client)
        return client

    def account(self, user: str) -> Client:
        client = self.client()
        self.assertEqual(client.register(user, 'test-secret')['code'], 200)
        self.assertEqual(client.login(user, 'test-secret')['code'], 200)
        return client
