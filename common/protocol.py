"""Strict length-prefixed JSON over a byte-stream socket."""
import json
import math
import socket
import struct
from typing import Any

from common.constants import MAX_PAYLOAD
from common.exceptions import FrameLengthError, ProtocolError


def recv_exact(sock: socket.socket, count: int) -> bytes:
    """Read exactly count bytes; EOF and timeout propagate to the owner."""
    if count < 0:
        raise ValueError('Negative byte count')
    data = bytearray()
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError('Connection closed during receive')
        data.extend(chunk)
    return bytes(data)


def _constant(value: str) -> None:
    raise ProtocolError('Non-finite JSON number')


def _float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ProtocolError('Non-finite JSON number')
    return number


def encode_message(message: dict[str, Any]) -> bytes:
    """Validate and encode once, also usable for response-size preflight."""
    if not isinstance(message, dict):
        raise ProtocolError('Expected a JSON object')
    try:
        payload = json.dumps(message, ensure_ascii=False, separators=(',', ':'),
                             allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise ProtocolError('Invalid JSON object') from exc
    if not 0 < len(payload) <= MAX_PAYLOAD:
        raise FrameLengthError('Invalid frame length')
    return struct.pack('!I', len(payload)) + payload


def recv_message(sock: socket.socket) -> dict[str, Any]:
    """Consume one frame, never bytes from the following message."""
    length = struct.unpack('!I', recv_exact(sock, 4))[0]
    if not 0 < length <= MAX_PAYLOAD:
        raise FrameLengthError('Invalid frame length')
    payload = recv_exact(sock, length)
    try:
        message = json.loads(payload.decode('utf-8'), parse_constant=_constant,
                             parse_float=_float)
        if not isinstance(message, dict):
            raise ProtocolError('Expected a JSON object')
        # Reject unpaired Unicode surrogates, including escaped ones.
        json.dumps(message, ensure_ascii=False).encode('utf-8')
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ProtocolError('Invalid UTF-8 JSON object') from exc
    return message


def send_message(sock: socket.socket, message: dict[str, Any]) -> None:
    """Send the entire frame; callers close on timeout or socket failure."""
    sock.sendall(encode_message(message))
