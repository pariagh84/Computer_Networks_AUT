"""Validate server replies before exposing them to the CLI or changing state."""
import uuid
from typing import Any

from common.constants import Code
from common.exceptions import ProtocolError


def _invalid() -> None:
    raise ProtocolError("Invalid server response")


def _uuid(value: Any) -> uuid.UUID:
    if not isinstance(value, str):
        _invalid()
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ProtocolError("Invalid response UUID") from exc


def _mail(value: Any, full: bool = False) -> None:
    if not isinstance(value, dict):
        _invalid()
    _uuid(value.get("msg_id"))
    for key in ("from", "to", "subject"):
        if not isinstance(value.get(key), str):
            _invalid()
    if type(value.get("read")) is not bool:
        _invalid()
    if full:
        if not isinstance(value.get("body"), str):
            _invalid()
        if type(value.get("attachments")) is not list:
            _invalid()
        if value["attachments"]:
            raise ProtocolError("Attachment download requires Part 3 client")
        if value["read"] is not True:
            _invalid()


def validate_response(request: dict[str, Any], reply: dict[str, Any]) -> None:
    """Reject broken schemas/IDs; callers close to avoid stream desynchronization.

    Extra fields are ignored. Error replies need no success-only payloads.
    Raw attachment transfers remain the responsibility of the Part 3 client.
    """
    command, code = reply.get("type"), reply.get("code")
    if (not isinstance(command, str)
            or command not in (request.get("type"), "ERROR")
            or type(code) is not int or code not in set(Code)):
        _invalid()
    if "message" in reply and not isinstance(reply["message"], str):
        _invalid()
    if code == Code.ATTACHMENT_ACCEPTED:
        raise ProtocolError("Attachment transfer not supported by this client")
    if code == Code.RELAY_ACCEPTED and command != "RELAY":
        _invalid()
    if code != Code.SUCCESS:
        return
    if command == "ERROR":
        _invalid()
    if command == "SEND":
        if _uuid(reply.get("msg_id")) != _uuid(request.get("msg_id")):
            _invalid()
    elif command == "LIST":
        if type(reply.get("messages")) is not list:
            _invalid()
        for mail in reply["messages"]:
            _mail(mail)
    elif command == "FETCH":
        _mail(reply.get("mail"), full=True)
        if _uuid(reply["mail"]["msg_id"]) != _uuid(request.get("msg_id")):
            _invalid()
