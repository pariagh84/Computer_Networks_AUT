"""Request validation and connection-local state, separate from transport."""
import logging
import sqlite3
import uuid
from dataclasses import dataclass
from enum import Enum
from socket import socket
from typing import Any

from common.constants import COMMANDS, Code
from common.exceptions import MailError, ProtocolError
from common.protocol import encode_message
from mailserver.config import Config
from mailserver.interfaces import (
    AttachmentTransfer, PeerCommands, RelayGateway,
)
from mailserver.storage import Storage

LOG = logging.getLogger('minimail')


class State(Enum):
    UNAUTHENTICATED = 'unauthenticated'
    AUTHENTICATED = 'authenticated_user'
    PEER = 'peer_server'


@dataclass
class Session:
    state: State = State.UNAUTHENTICATED
    user: str | None = None
    peer_domain: str | None = None


ALLOWED = {
    State.UNAUTHENTICATED: {'REGISTER', 'LOGIN', 'HELLO', 'QUIT'},
    State.AUTHENTICATED: {'SEND', 'LIST', 'FETCH', 'DELETE', 'QUIT'},
    State.PEER: {'RELAY', 'QUIT'},
}


def require(request: dict[str, Any], name: str, kind: type) -> Any:
    value = request.get(name)
    if type(value) is not kind:
        raise MailError(Code.INVALID_REQUEST, f'Invalid or missing {name}')
    return value


def message_id(request: dict[str, Any]) -> str:
    value = require(request, 'msg_id', str)
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise MailError(Code.INVALID_REQUEST, 'Invalid msg_id UUID') from exc


def validate_mail(request: dict[str, Any], sender: str) -> dict[str, Any]:
    mail = {'msg_id': message_id(request), 'from': sender}
    for key in ('to', 'subject', 'body'):
        mail[key] = require(request, key, str)
    if mail['to'].count('@') != 1 or not all(mail['to'].split('@')):
        raise MailError(Code.INVALID_REQUEST, 'Invalid recipient address')
    local, domain = mail['to'].split('@')
    if any(c.isspace() for c in domain):
        raise MailError(Code.INVALID_REQUEST, 'Invalid recipient domain')
    mail['to'] = local + '@' + domain.rstrip('.').lower()
    if not domain.rstrip('.'):
        raise MailError(Code.INVALID_REQUEST, 'Invalid recipient domain')
    mail['attachments'] = require(request, 'attachments', list)
    for item in mail['attachments']:
        if type(item) is not dict:
            raise MailError(Code.INVALID_REQUEST,
                            'Invalid attachment metadata')
        name = require(item, 'name', str)
        size = require(item, 'size', int)
        digest = require(item, 'sha256', str)
        if (not name or name in {'.', '..'} or '/' in name or '\\' in name
                or '\x00' in name or size < 0 or len(digest) != 64
                or any(c not in '0123456789abcdef' for c in digest)):
            raise MailError(Code.INVALID_REQUEST,
                            'Invalid attachment metadata')
    mail['attachments'] = [{k: item[k] for k in ('name', 'size', 'sha256')}
                           for item in mail['attachments']]
    try:
        encode_message({'type': 'FETCH', 'code': 200,
                        'mail': dict(mail, read=False)})
    except ProtocolError as exc:
        raise MailError(Code.INVALID_REQUEST,
                        'Mail too large for FETCH response') from exc
    return mail


class Dispatcher:
    def __init__(self, storage: Storage, config: Config,
                 relay: RelayGateway | None = None,
                 peers: PeerCommands | None = None,
                 attachments: AttachmentTransfer | None = None):
        self.storage = storage
        self.config = config
        self.relay = relay
        self.peers = peers
        self.attachments = attachments

    def handle(self, request: dict[str, Any], session: Session,
               sock: socket) -> dict[str, Any]:
        command = request.get('type')
        command = command if isinstance(command, str) and command in COMMANDS \
            else 'ERROR'
        response: dict[str, Any] = {'type': command}
        if command in {'SEND', 'RELAY'}:
            try:
                response['msg_id'] = message_id(request)
            except MailError:
                pass
        try:
            if command == 'ERROR':
                raise MailError(Code.INVALID_REQUEST,
                                'Unknown or invalid type')
            if command not in ALLOWED[session.state]:
                raise MailError(Code.FORBIDDEN,
                                'Command forbidden in this state')
            response.update(self._execute(command, request, session, sock))
            encode_message(response)
        except MailError as exc:
            response.update(code=exc.code, message=exc.message)
        except sqlite3.Error as exc:
            # Exception type is safe; database text may contain private values.
            LOG.error('database_failure command=%s reason=%s',
                      command, type(exc).__name__)
            response.update(code=451, message='Temporary storage failure')
        except ProtocolError:
            response = {'type': command, 'code': 451,
                        'message': 'Response exceeds protocol capacity'}
        log_id = '-'
        if command in {'SEND', 'RELAY', 'FETCH', 'DELETE'}:
            try:
                log_id = message_id(request)
            except MailError:
                pass
        LOG.info('command=%s code=%s msg_id=%s reason=%s', command,
                 response['code'], log_id,
                 response.get('message', 'success'))
        return response

    def _execute(self, command: str, request: dict[str, Any], session: Session,
                 sock: socket) -> dict[str, Any]:
        if command == 'QUIT':
            return {'code': 200}
        if command in {'HELLO', 'RELAY'}:
            if self.peers is None:
                raise MailError(Code.TEMPORARY_FAILURE,
                                'Peer commands not implemented in Part 1')
            return self.peers.handle(request, session, sock)
        if command in {'REGISTER', 'LOGIN'}:
            user = require(request, 'user', str)
            password = require(request, 'password', str)
            if not user or '@' in user or not password:
                raise MailError(Code.INVALID_REQUEST, 'Invalid account fields')
            if command == 'REGISTER':
                self.storage.register(user, password)
            else:
                if not self.storage.authenticate(user, password):
                    raise MailError(Code.INVALID_CREDENTIALS,
                                    'Invalid credentials')
                session.user = user
                session.state = State.AUTHENTICATED
            return {'code': 200}
        assert session.user is not None
        if command == 'SEND':
            mail = validate_mail(request,
                                 f'{session.user}@{self.config.domain}')
            if mail['attachments']:
                if self.attachments is None:
                    raise MailError(Code.TEMPORARY_FAILURE,
                                    'Attachments not implemented in Part 1')
                self.attachments.receive_and_deliver(mail, sock, session)
            elif mail['to'].rsplit('@', 1)[1] != self.config.domain:
                if self.relay is None:
                    raise MailError(Code.TEMPORARY_FAILURE,
                                    'External relay not implemented in Part 1')
                self.relay.deliver(mail)
            else:
                self.storage.deliver(mail)
            return {'code': 200, 'msg_id': mail['msg_id']}
        if command == 'LIST':
            return {'code': 200,
                    'messages': self.storage.list_messages(session.user)}
        msg_id = message_id(request)
        if command == 'FETCH':
            return {'code': 200,
                    'mail': self.storage.fetch(
                        session.user, msg_id,
                        allow_attachments=self.attachments is not None)}
        self.storage.delete(session.user, msg_id)
        return {'code': 200}
