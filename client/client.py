"""Input-independent synchronous client API; never automatically retries."""
import copy
import math
import socket
import threading
import uuid
from typing import Any

from client.responses import validate_response
from common.exceptions import ProtocolError
from common.protocol import encode_message, recv_message, send_message


class Client:
    def __init__(self, host: str = '127.0.0.1', port: int = 2525,
                 timeout: float = 10.0):
        if (type(port) is not int or not 1 <= port <= 65535
                or not math.isfinite(timeout) or timeout <= 0):
            raise ValueError('Invalid port or timeout')
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self.user: str | None = None
        self._pending: dict[str, dict[str, Any]] = {}
        self._pending_owner: dict[str, tuple[str, int, str | None]] = {}
        self._lock = threading.RLock()

    @property
    def pending(self) -> dict[str, dict[str, Any]]:
        """Return a snapshot; callers cannot mutate saved retry content."""
        with self._lock:
            return copy.deepcopy(self._pending)

    def connect(self) -> None:
        with self._lock:
            self.close()
            self.sock = socket.create_connection((self.host, self.port),
                                                 self.timeout)
            self.sock.settimeout(self.timeout)
            self.user = None

    def close(self) -> None:
        with self._lock:
            if self.sock is not None:
                self.sock.close()
            self.sock = None
            self.user = None

    def request(self, message: dict[str, Any]) -> dict[str, Any]:
        """Serialize complete request/response exchanges across calling threads.

        Any timeout, EOF, I/O failure, or invalid reply closes the socket.
        Part 3 should extend _exchange, keeping this lock through raw bytes.
        """
        # Reject local encoding errors before sending any bytes.
        encode_message(message)
        with self._lock:
            if self.sock is None:
                raise ConnectionError('Connect first, then log in again')
            try:
                response = self._exchange(message)
                if message.get('type') == 'LOGIN' and response['code'] == 200:
                    self.user = message['user']
                if message.get('type') == 'QUIT':
                    self.close()
                return response
            except (OSError, ConnectionError, ProtocolError):
                self.close()
                raise

    def _exchange(self, message: dict[str, Any]) -> dict[str, Any]:
        """Part 1: one JSON request and one final JSON response."""
        assert self.sock is not None
        send_message(self.sock, message)
        response = recv_message(self.sock)
        validate_response(message, response)
        return response

    def register(self, user: str, password: str) -> dict[str, Any]:
        return self.request({'type': 'REGISTER', 'user': user,
                             'password': password})

    def login(self, user: str, password: str) -> dict[str, Any]:
        return self.request(
            {'type': 'LOGIN', 'user': user, 'password': password})

    @staticmethod
    def new_mail(to: str, subject: str = '', body: str = '') -> dict[str, Any]:
        return {'type': 'SEND', 'msg_id': str(uuid.uuid4()), 'to': to,
                'subject': subject, 'body': body, 'attachments': []}

    def send(self, draft: dict[str, Any]) -> dict[str, Any]:
        """Retain an independent draft for manual retry on 451/uncertain I/O."""
        snapshot = copy.deepcopy(draft)
        encode_message(snapshot)
        msg_id = snapshot['msg_id']
        with self._lock:
            owner = (self.host, self.port, self.user)
            if msg_id in self._pending:
                if owner != self._pending_owner[msg_id]:
                    raise ValueError('Log in to the original account/server '
                                     'before retrying this message')
                if snapshot != self._pending[msg_id]:
                    raise ValueError('Pending message content cannot change; '
                                     'use a new UUID for a new message')
            if self.sock is None:
                raise ConnectionError('Connect first, then log in again')
            self._pending[msg_id] = snapshot
            self._pending_owner[msg_id] = owner
            response = self.request(snapshot)
            if response['code'] not in (451, 403):
                self._pending.pop(msg_id, None)
                self._pending_owner.pop(msg_id, None)
            elif owner[2] is None and response['code'] == 403:
                # An unauthenticated SEND was rejected, never in flight.
                self._pending.pop(msg_id, None)
                self._pending_owner.pop(msg_id, None)
            return response

    def retry(self, msg_id: str) -> dict[str, Any]:
        """Reuse exact content only on the originating account and endpoint."""
        with self._lock:
            return self.send(self._pending[msg_id])

    def list_messages(self) -> dict[str, Any]:
        return self.request({'type': 'LIST'})

    def fetch(self, msg_id: str) -> dict[str, Any]:
        return self.request({'type': 'FETCH', 'msg_id': msg_id})

    def delete(self, msg_id: str) -> dict[str, Any]:
        return self.request({'type': 'DELETE', 'msg_id': msg_id})

    def quit(self) -> dict[str, Any]:
        return self.request({'type': 'QUIT'})
