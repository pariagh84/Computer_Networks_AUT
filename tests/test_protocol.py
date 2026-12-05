"""Framing tests use actual loopback TCP connections, including max boundary."""
import socket
import struct
import threading
import time
import unittest

from common.constants import MAX_PAYLOAD
from common.exceptions import FrameLengthError, ProtocolError
from common.protocol import encode_message, recv_exact, recv_message, send_message


class ProtocolTests(unittest.TestCase):
    def setUp(self) -> None:
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        self.writer = socket.create_connection(listener.getsockname())
        self.reader, _ = listener.accept()
        listener.close()
        self.reader.settimeout(2)
        self.writer.settimeout(2)
        self.addCleanup(self.writer.close)
        self.addCleanup(self.reader.close)

    def test_roundtrip(self):
        """Expected: valid JSON round-trips exactly."""
        message = {'type': 'LIST'}
        send_message(self.writer, message)
        self.assertEqual(recv_message(self.reader), message)

    def test_unicode_byte_length(self):
        """Expected: prefix measures UTF-8 bytes, Persian text preserved."""
        message = {'body': 'سلام دنیا 🌍'}
        frame = encode_message(message)
        self.assertEqual(struct.unpack('!I', frame[:4])[0], len(frame[4:]))
        self.writer.sendall(frame)
        self.assertEqual(recv_message(self.reader), message)

    def test_split_header(self):
        """Expected: reader tolerates each header byte arriving separately."""
        frame = encode_message({'type': 'LIST'})
        ready = threading.Event()
        result = []

        def read():
            ready.set()
            result.append(recv_message(self.reader))

        thread = threading.Thread(target=read)
        thread.start()
        ready.wait()
        for part in (frame[:1], frame[1:2], frame[2:3], frame[3:4], frame[4:]):
            self.writer.sendall(part)
            time.sleep(0.005)
        thread.join(3)
        self.assertEqual(result, [{'type': 'LIST'}])

    def test_split_payload(self):
        """Expected: incremental payload is reconstructed without loss."""
        frame = encode_message({'body': 'سلام' * 100})
        thread = threading.Thread(target=lambda: [self.writer.sendall(frame[i:i+7])
                                   for i in range(0, len(frame), 7)])
        thread.start()
        self.assertEqual(recv_message(self.reader), {'body': 'سلام' * 100})
        thread.join()

    def test_consecutive(self):
        """Expected: two concatenated frames remain two independent objects."""
        self.writer.sendall(encode_message({'a': 1}) + encode_message({'b': 2}))
        self.assertEqual(recv_message(self.reader), {'a': 1})
        self.assertEqual(recv_message(self.reader), {'b': 2})

    def test_maximum(self):
        """Expected: exactly 1048576 payload bytes are accepted."""
        message = {'x': 'a' * (MAX_PAYLOAD - 8)}
        self.assertEqual(len(encode_message(message)), MAX_PAYLOAD + 4)
        thread = threading.Thread(target=send_message,
                                  args=(self.writer, message))
        thread.start()
        self.assertEqual(recv_message(self.reader), message)
        thread.join()

    def test_send_oversized(self):
        """Expected: local oversized encoding fails before sending bytes."""
        with self.assertRaises(FrameLengthError):
            send_message(self.writer, {'x': 'x' * MAX_PAYLOAD})

    def test_send_nonfinite(self):
        """Expected: outbound NaN/Infinity are rejected."""
        for value in (float('nan'), float('inf'), -float('inf')):
            with self.subTest(value=value), self.assertRaises(ProtocolError):
                send_message(self.writer, {'x': value})

    def test_eof_header(self):
        """Expected: EOF in header raises ConnectionError, never hangs."""
        self.writer.sendall(b'\x00\x00')
        self.writer.shutdown(socket.SHUT_WR)
        with self.assertRaises(ConnectionError):
            recv_message(self.reader)

    def test_eof_payload(self):
        """Expected: EOF in body raises ConnectionError."""
        self.writer.sendall(struct.pack('!I', 20) + b'{')
        self.writer.shutdown(socket.SHUT_WR)
        with self.assertRaises(ConnectionError):
            recv_message(self.reader)

    def test_timeout(self):
        """Expected: idle recv raises TimeoutError."""
        self.reader.settimeout(0.05)
        with self.assertRaises(TimeoutError):
            recv_exact(self.reader, 1)

    def test_invalid_lengths(self):
        """Expected: zero and >1 MiB lengths raise FrameLengthError."""
        for length in (0, MAX_PAYLOAD + 1):
            self.writer.sendall(struct.pack('!I', length))
            with self.assertRaises(FrameLengthError):
                recv_message(self.reader)


def invalid_payload_case(payload):
    def test(self):
        self.writer.sendall(struct.pack('!I', len(payload)) + payload)
        with self.assertRaises(ProtocolError):
            recv_message(self.reader)
    test.__doc__ = 'Expected: malformed/non-object/non-finite JSON is rejected.'
    return test


for name, payload in {
    'invalid_json': b'{', 'invalid_utf8': b'{"x":"\xff"}',
    'array': b'[]', 'null': b'null', 'scalar': b'1',
    'nan': b'{"x":NaN}', 'infinity': b'{"x":Infinity}',
    'negative_infinity': b'{"x":-Infinity}', 'overflow': b'{"x":1e9999}',
    'surrogate': b'{"x":"\\ud800"}',
}.items():
    setattr(ProtocolTests, 'test_' + name, invalid_payload_case(payload))
