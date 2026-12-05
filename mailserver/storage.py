"""Short atomic SQLite transactions; one connection per operation/thread."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from common.constants import Code
from common.exceptions import MailError
from common.protocol import encode_message
from mailserver.auth import hash_password, verify_password


class Storage:
    def __init__(self, path: Path, domain: str):
        self.path = Path(path)
        self.domain = domain
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(
                Path(__file__).with_name('schema.sql').read_text())
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT OR IGNORE INTO settings VALUES (?, ?)',
                       ('domain', domain))
            stored = db.execute('SELECT value FROM settings WHERE key=?',
                                ('domain',)).fetchone()[0]
            if stored != domain:
                raise ValueError('Database belongs to a different domain')

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Commit before returning; rollback on failure; always close."""
        db = sqlite3.connect(self.path, timeout=5.0)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def register(self, user: str, password: str) -> None:
        # CPU-expensive hashing occurs before acquiring a write lock.
        salt, digest, iterations = hash_password(password)
        with self.connection() as db:
            try:
                db.execute('INSERT INTO users VALUES (?, ?, ?, ?)',
                           (user, salt, digest, iterations))
            except sqlite3.IntegrityError as exc:
                raise MailError(Code.CONFLICT, 'User already exists') from exc

    def authenticate(self, user: str, password: str) -> bool:
        with self.connection() as db:
            row = db.execute('SELECT * FROM users WHERE user=?',
                             (user,)).fetchone()
        if row is None:
            return False
        return verify_password(password, row['salt'], row['password_hash'],
                               row['iterations'])

    def deliver(self, mail: dict[str, Any]) -> bool:
        """Store validated local mail atomically; False means prior delivery.

        Caller must validate identity, recipient domain and metadata. No file
        transfer occurs here; nonempty attachments require an integration.
        """
        content = json.dumps({k: mail[k] for k in (
            'from', 'to', 'subject', 'body', 'attachments'
        )}, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        recipient, domain = mail['to'].rsplit('@', 1)
        if domain != self.domain:
            raise MailError(Code.RECIPIENT_NOT_FOUND, 'Recipient not local')
        if mail['attachments']:
            raise MailError(Code.TEMPORARY_FAILURE,
                            'Attachment storage is not implemented in Part 1')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute(
                'SELECT content FROM delivery_history WHERE msg_id=?',
                (mail['msg_id'],)).fetchone()
            if prior is not None:
                if prior['content'] != content:
                    raise MailError(Code.CONFLICT,
                                    'Message ID has different content')
                return False
            if db.execute('SELECT 1 FROM users WHERE user=?',
                          (recipient,)).fetchone() is None:
                raise MailError(Code.RECIPIENT_NOT_FOUND,
                                'Recipient not found')
            db.execute('INSERT INTO delivery_history VALUES (?, ?)',
                       (mail['msg_id'], content))
            db.execute(
                'INSERT INTO messages '
                '(msg_id, recipient, sender, destination, subject, body, '
                'attachments) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (mail['msg_id'], recipient, mail['from'], mail['to'],
                 mail['subject'], mail['body'],
                 json.dumps(mail['attachments'])))
        return True

    @staticmethod
    def _summary(row: sqlite3.Row) -> dict[str, Any]:
        return {'msg_id': row['msg_id'], 'from': row['sender'],
                'to': row['destination'], 'subject': row['subject'],
                'read': bool(row['is_read'])}

    def list_messages(self, user: str) -> list[dict[str, Any]]:
        with self.connection() as db:
            rows = db.execute(
                'SELECT * FROM messages WHERE recipient=? AND complete=1 '
                'ORDER BY rowid', (user,)).fetchall()
        return [self._summary(row) for row in rows]

    def fetch(self, user: str, msg_id: str, *,
              allow_attachments: bool = False) -> dict[str, Any]:
        """Read owned complete mail; require a transport for attachment mail."""
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute(
                'SELECT * FROM messages WHERE recipient=? AND msg_id=? '
                'AND complete=1', (user, msg_id)).fetchone()
            if row is None:
                raise MailError(Code.NOT_FOUND, 'Message not found')
            mail = self._summary(row)
            mail.update(body=row['body'],
                        attachments=json.loads(row['attachments']), read=True)
            if mail['attachments'] and not allow_attachments:
                raise MailError(Code.TEMPORARY_FAILURE,
                                'Attachment transport is not installed')
            encode_message({'type': 'FETCH', 'code': 200, 'mail': mail})
            db.execute('UPDATE messages SET is_read=1 WHERE msg_id=?',
                       (msg_id,))
        return mail

    def delete(self, user: str, msg_id: str) -> None:
        with self.connection() as db:
            result = db.execute(
                'DELETE FROM messages WHERE recipient=? AND msg_id=? '
                'AND complete=1', (user, msg_id))
            if result.rowcount == 0:
                raise MailError(Code.NOT_FOUND, 'Message not found')
