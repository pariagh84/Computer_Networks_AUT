import os
import unittest
from pathlib import Path
from unittest.mock import patch

from common.constants import Code
from mailserver.config import Config, parse_config


class ConfigTests(unittest.TestCase):
    def test_environment_and_overrides(self):
        """Expected: domain/host/port/data/name-server/timeout load from env/CLI."""
        env = {'DOMAIN': 'Example.TEST.', 'HOST': '127.0.0.1', 'PORT': '4567',
               'DATA_DIR': '/tmp/example', 'NAME_SERVER': '192.0.2.1',
               'SOCKET_TIMEOUT': '2.5'}
        with patch.dict(os.environ, env, clear=True):
            c = parse_config([])
            self.assertEqual(c, Config('example.test', '127.0.0.1', 4567,
                                       Path('/tmp/example'), '192.0.2.1', 2.5))
            self.assertEqual(parse_config(['--port', '2525']).port, 2525)

    def test_default_port(self):
        """Expected: default port=2525, timeout=10; no hardcoded domain default."""
        with patch.dict(os.environ, {}, clear=True):
            c = parse_config(['--domain', 'a.test'])
        self.assertEqual(c.port, 2525)
        self.assertEqual(c.timeout, 10)
        self.assertIsNone(c.name_server)

    def test_codes(self):
        """Expected: all ten response constants match the supplied PDF."""
        self.assertEqual([int(code) for code in Code],
                         [200, 202, 250, 400, 401, 403, 404, 409, 451, 550])

    def test_invalid_numeric_settings(self):
        """Expected: NaN/infinite/nonpositive timeouts and invalid ports fail early."""
        for timeout in (float('nan'), float('inf'), -1, 0):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                Config('a.test', timeout=timeout)
        for port in (-1, 65536, True, 1.5):
            with self.subTest(port=port), self.assertRaises(ValueError):
                Config('a.test', port=port)
