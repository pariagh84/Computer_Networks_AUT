"""Input-independent synchronous client API; never automatically retries."""
import copy
import socket
import threading
import uuid
from typing import Any

from common.exceptions import ProtocolError
from common.protocol import encode_message, recv_message, send_message


class Client:
    def __init__(self, host: str = '127.0.0.1', port: int = 2525,
                 timeout: float = 10.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self.user: str | None = None
        self.pending: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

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
        encode_message(message)  # Reject local encoding errors before any bytes.
        with self._lock:
            if self.sock is None:
                raise ConnectionError('Connect first, then log in again')
            try:
                response = self._exchange(message)
                if message['type'] == 'LOGIN' and response['code'] == 200:
                    self.user = message['user']
                if message['type'] == 'QUIT':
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
        if (response.get('type') not in {message.get('type'), 'ERROR'}
                or type(response.get('code')) is not int):
            raise ProtocolError('Unexpected response type or code')
        if response['code'] == 202:
            raise ProtocolError('Attachment transfer not supported by this client')
        if (message.get('type') == 'FETCH' and response['code'] == 200
                and response.get('mail', {}).get('attachments')):
            raise ProtocolError('Attachment download requires Part 3 client')
        return response

    def register(self, user: str, password: str) -> dict[str, Any]:
        return self.request({'type': 'REGISTER', 'user': user,
                             'password': password})

    def login(self, user: str, password: str) -> dict[str, Any]:
        return self.request({'type': 'LOGIN', 'user': user, 'password': password})

    @staticmethod
    def new_mail(to: str, subject: str = '', body: str = '') -> dict[str, Any]:
        return {'type': 'SEND', 'msg_id': str(uuid.uuid4()), 'to': to,
                'subject': subject, 'body': body, 'attachments': []}

    def send(self, draft: dict[str, Any]) -> dict[str, Any]:
        """Retain an independent draft for manual retry on 451/uncertain I/O."""
        snapshot = copy.deepcopy(draft)
        with self._lock:
            self.pending[snapshot['msg_id']] = snapshot
            response = self.request(snapshot)
            if response['code'] != 451:
                self.pending.pop(snapshot['msg_id'], None)
            return response

    def retry(self, msg_id: str) -> dict[str, Any]:
        """Explicit user action only; reuse the exact saved message and UUID."""
        with self._lock:
            return self.send(self.pending[msg_id])

    def list_messages(self) -> dict[str, Any]:
        return self.request({'type': 'LIST'})

    def fetch(self, msg_id: str) -> dict[str, Any]:
        return self.request({'type': 'FETCH', 'msg_id': msg_id})

    def delete(self, msg_id: str) -> dict[str, Any]:
        return self.request({'type': 'DELETE', 'msg_id': msg_id})

    def quit(self) -> dict[str, Any]:
        return self.request({'type': 'QUIT'})
