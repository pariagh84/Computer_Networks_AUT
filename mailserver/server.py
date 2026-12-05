"""Concurrent TCP server with independent sessions and explicit shutdown."""
import logging
import signal
import socket
import socketserver
import threading
from typing import Any

from common.constants import COMMANDS
from common.exceptions import FrameLengthError, MailError, ProtocolError
from common.protocol import recv_message, send_message
from mailserver.config import Config, parse_config
from mailserver.handlers import Dispatcher, Session, message_id
from mailserver.storage import Storage

LOG = logging.getLogger('minimail')


class RequestHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        server: MailServer = self.server
        sock = self.request
        session = Session()
        sock.settimeout(server.config.timeout)
        with server.active_lock:
            if server.stopping:
                return
            server.active.add(sock)
        request = None
        response_started = False
        LOG.info('connected address=%s', self.client_address)
        try:
            while not server.stopping:
                request = None
                response_started = False
                try:
                    request = recv_message(sock)
                except FrameLengthError:
                    send_message(sock, {'type': 'ERROR', 'code': 400,
                                        'message': 'Invalid frame length'})
                    LOG.warning('command=ERROR code=400 reason=frame_length')
                    break
                except ProtocolError:
                    send_message(sock, {'type': 'ERROR', 'code': 400,
                                        'message': 'Invalid JSON object'})
                    LOG.warning('command=ERROR code=400 reason=invalid_json')
                    continue
                response = server.dispatcher.handle(request, session, sock)
                send_message(sock, response)
                response_started = True
                if (response['type'] == 'FETCH' and response['code'] == 200
                        and response['mail']['attachments']):
                    if server.dispatcher.attachments is None:
                        raise RuntimeError(
                            'Attachment transport not installed')
                    server.dispatcher.attachments.send_after_fetch(
                        response['mail'], sock)
                if response['type'] == 'QUIT' and response['code'] == 200:
                    break
        except TimeoutError:
            LOG.warning('connection_closed reason=timeout')
        except (ConnectionError, OSError):
            LOG.info('connection_closed reason=peer_disconnect_or_io_failure')
        except Exception as exc:
            # Never log request objects, traceback locals, or private content.
            command = request.get('type') if request else None
            command = (command if isinstance(command, str)
                       and command in COMMANDS else 'ERROR')
            failure = {'type': command, 'code': 451,
                       'message': 'Internal server failure'}
            if command in {'SEND', 'RELAY'}:
                try:
                    failure['msg_id'] = message_id(request)
                except MailError:
                    pass
            LOG.error('connection_closed command=%s code=%s msg_id=%s '
                      'reason=internal_error class=%s', command,
                      'none' if response_started else 451,
                      failure.get('msg_id', '-'), type(exc).__name__)
            try:
                if not response_started:
                    send_message(sock, failure)
            except OSError:
                pass
        finally:
            with server.active_lock:
                server.active.discard(sock)
            LOG.info('disconnected address=%s', self.client_address)


class MailServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = False
    block_on_close = True
    request_queue_size = 32

    def __init__(self, config: Config, **extensions: Any):
        self.config = config
        self.storage = Storage(config.database_path, config.domain)
        self.dispatcher = Dispatcher(self.storage, config, **extensions)
        self.active: set[socket.socket] = set()
        self.active_lock = threading.Lock()
        self.stopping = False
        super().__init__((config.host, config.port), RequestHandler)

    def serve_forever(self, poll_interval: float = 0.1) -> None:
        LOG.info('server_started domain=%s address=%s', self.config.domain,
                 self.server_address)
        try:
            super().serve_forever(poll_interval)
        finally:
            LOG.info('server_stopped domain=%s', self.config.domain)

    def server_close(self) -> None:
        """Stop accepting first via shutdown(); wake sockets, then join workers."""
        with self.active_lock:
            self.stopping = True
            sockets = list(self.active)
        for sock in sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        super().server_close()


def main() -> None:
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    server = MailServer(parse_config())
    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    worker = threading.Thread(target=server.serve_forever, name='accept-loop')
    worker.start()
    try:
        stop.wait()
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


if __name__ == '__main__':
    main()
