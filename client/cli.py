"""Terminal UI; credentials use getpass; network logic lives in Client."""
import argparse
import getpass
import json
from typing import Any

from client.client import Client


def display(response: dict[str, Any]) -> str:
    """Readable success/error output, including boolean read status."""
    if response['code'] != 200:
        return f"{response['type']} {response['code']}: " + response.get(
            'message', 'Request failed')
    if response['type'] == 'LIST':
        rows = response['messages']
        return '\n'.join(
            f"[{ 'read' if m['read'] else 'unread' }] {m['msg_id']} "
            f"{m['from']} -> {m['to']} | {m['subject']}" for m in rows
        ) or 'Inbox is empty'
    return json.dumps(response, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description='MiniMail terminal client')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=2525)
    parser.add_argument('--timeout', type=float, default=10)
    client = Client(**vars(parser.parse_args()))
    print('Commands: connect register login send retry list fetch delete quit')
    print('Use connect to open a connection. Each new connection needs login.')
    try:
        while True:
            try:
                command = input('minimail> ').strip().lower()
                if command == 'connect':
                    client.connect()
                    print('Connected. Register or log in.')
                    continue
                if command in {'register', 'login'}:
                    user = input('User: ')
                    password = getpass.getpass('Password: ')
                    response = getattr(client, command)(user, password)
                elif command == 'send':
                    draft = client.new_mail(input('To: '), input('Subject: '),
                                            input('Body: '))
                    print('Message ID:', draft['msg_id'])
                    response = client.send(draft)
                elif command == 'retry':
                    print('Pending IDs:',
                          ', '.join(client.pending) or '(none)')
                    response = client.retry(input('Message ID: ').strip())
                elif command == 'list':
                    response = client.list_messages()
                elif command in {'fetch', 'delete'}:
                    response = getattr(client, command)(input('Message ID: '))
                elif command == 'quit':
                    if client.sock is not None:
                        print(display(client.quit()))
                    break
                else:
                    print('Unknown command')
                    continue
                print(display(response))
                if response['code'] == 451 and response['type'] == 'SEND':
                    print('Not confirmed. Use retry for the same saved mail.')
            except (OSError, ConnectionError) as exc:
                print(f'Connection failed ({type(exc).__name__}). '
                      'Use connect, then login; retry is manual.')
            except (ValueError, KeyError) as exc:
                print(f'Invalid operation: {exc}')
    except (EOFError, KeyboardInterrupt):
        print('\nClosing client')
    finally:
        client.close()


if __name__ == '__main__':
    main()
