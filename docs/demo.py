"""Reproducible live-process demonstration with temporary persistent storage."""
import concurrent.futures
import json
import logging
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from client.client import Client
from common.protocol import encode_message, recv_message


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'results' / 'part1'


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory, \
            (RESULTS / 'demo_server.log').open('w') as log, \
            (RESULTS / 'demo.txt').open('w', encoding='utf-8') as output:
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
        listener.close()
        clients = []
        process = None

        def show(label, response):
            output.write(label + '\n' + json.dumps(response, ensure_ascii=False,
                                                  indent=2) + '\n')
            output.flush()

        def start():
            proc = subprocess.Popen(
                [sys.executable, '-m', 'mailserver.server', '--domain', 'a.test',
                 '--host', '127.0.0.1', '--port', str(port),
                 '--data-dir', directory], cwd=ROOT, stdout=log, stderr=log)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError('Demo server exited')
                try:
                    with socket.create_connection(('127.0.0.1', port), 0.1):
                        return proc
                except OSError:
                    time.sleep(0.02)
            proc.terminate()
            proc.wait(timeout=5)
            raise TimeoutError('Demo server startup')

        def client():
            c = Client('127.0.0.1', port)
            c.connect()
            clients.append(c)
            return c

        try:
            process = start()
            show('1. Server started', {'domain': 'a.test', 'port': port})
            alice, bob = client(), client()
            show('2a. Register Alice', alice.register('alice', 'demo-pass'))
            show('2b. Register Bob', bob.register('bob', 'demo-pass'))
            show('3. Duplicate Alice', alice.register('alice', 'demo-pass'))
            show('4. Incorrect login', alice.login('alice', 'wrong'))
            show('5. Alice login', alice.login('alice', 'demo-pass'))
            draft = alice.new_mail('bob@a.test', 'سلام', 'Hello Bob — demo')
            show('6. Send', alice.send(draft))
            show('7. Bob login', bob.login('bob', 'demo-pass'))
            show('8. Inbox unread', bob.list_messages())
            show('9. Read', bob.fetch(draft['msg_id']))
            show('10. Inbox read', bob.list_messages())
            show('11. Unauthorized Alice fetch', alice.fetch(draft['msg_id']))
            show('12. Delete', bob.delete(draft['msg_id']))
            survivor = alice.new_mail('bob@a.test', 'Persistence', 'Keep me')
            alice.send(survivor)
            bob.fetch(survivor['msg_id'])
            for c in clients:
                c.close()
            process.terminate()
            process.wait(timeout=5)
            show('13. Stopped for restart', {'exit_code': process.returncode})
            assert process.returncode == 0
            process = start()
            alice, bob = client(), client()
            show('14a. New session', bob.list_messages())
            alice.login('alice', 'demo-pass')
            bob.login('bob', 'demo-pass')
            inbox = bob.list_messages()
            show('14b. Account/mail/read persistence', inbox)
            assert len(inbox['messages']) == 1 and inbox['messages'][0]['read']
            show('14c. Deleted still absent', bob.fetch(draft['msg_id']))
            show('14d. Duplicate after deletion', alice.send(draft))
            assert len(bob.list_messages()['messages']) == 1
            barrier = threading.Barrier(5)

            def simultaneous(index):
                c = client()
                barrier.wait(timeout=5)
                response = c.login('bob', 'demo-pass')
                assert response['code'] == 200
                rows = c.list_messages()['messages']
                c.quit()
                return {'client': index, 'code': response['code'],
                        'inbox_count': len(rows)}

            with concurrent.futures.ThreadPoolExecutor(5) as pool:
                show('15. Five concurrent clients',
                     list(pool.map(simultaneous, range(5))))
            c = client()
            frame = encode_message({'type': 'LIST'})
            for part in (frame[:1], frame[1:3], frame[3:7], frame[7:]):
                c.sock.sendall(part)
                time.sleep(0.01)
            show('16a. Fragmented frame', recv_message(c.sock))
            c.sock.sendall(encode_message({'type': 'LIST'}) +
                           encode_message({'type': 'QUIT'}))
            show('16b. Consecutive first', recv_message(c.sock))
            show('16c. Consecutive second', recv_message(c.sock))
            cli = subprocess.run(
                [sys.executable, '-m', 'client.cli', '--host', '127.0.0.1',
                 '--port', str(port)], input='connect\nlist\nquit\n',
                text=True, capture_output=True, timeout=5, cwd=ROOT)
            assert cli.returncode == 0
            assert '403' in cli.stdout and '200' in cli.stdout
            (RESULTS / 'cli_smoke.txt').write_text(cli.stdout + cli.stderr)
            show('17. Real CLI process smoke test', {'exit_code': cli.returncode})
        finally:
            for c in clients:
                c.close()
            if process is not None and process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
    print('Demo completed: results/part1/demo.txt and demo_server.log')


if __name__ == '__main__':
    main()
