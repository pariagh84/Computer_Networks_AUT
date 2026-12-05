"""Typed extension seams, not implementations of Parts 2 or 3."""
from socket import socket
from typing import Any, Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from mailserver.handlers import Session


class RelayGateway(Protocol):
    def deliver(self, mail: dict[str, Any]) -> None:
        """Return only after confirmed remote delivery; otherwise MailError.

        No retry/queue. Own outgoing socket; 10s timeout. Translate 250 into
        successful return, and remote failures into MailError(409/451/550).
        """
        ...


class PeerCommands(Protocol):
    def handle(self, request: dict[str, Any], session: 'Session',
               sock: socket) -> dict[str, Any]:
        """Implement HELLO/RELAY; dispatcher already checked state permissions.

        Validate fields; mutate session only after successful HELLO. Return
        final reply. May send 202 and receive bytes before returning for RELAY.
        """
        ...


class AttachmentTransfer(Protocol):
    def receive_and_deliver(self, mail: dict[str, Any], sock: socket,
                            session: 'Session') -> None:
        """Validate/preflight, send 202, receive/verify bytes, commit delivery.

        Return only on real completion. Raise MailError for a fully consumed
        failed transfer; socket errors propagate and force connection close.
        """
        ...

    def send_after_fetch(self, mail: dict[str, Any], sock: socket) -> None:
        """Called after FETCH JSON; send ordered bytes or close on failure."""
        ...
