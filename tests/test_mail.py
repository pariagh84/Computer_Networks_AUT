import sqlite3
import uuid
from unittest.mock import patch

from common.constants import MAX_PAYLOAD
from common.protocol import encode_message
from tests.support import ServerCase


class MailTests(ServerCase):
    def test_oversized_list_returns_error_and_preserves_connection(self):
        """Expected: oversized LIST=451, then DELETE/LIST still work normally."""
        drafts = [self.alice.new_mail('bob@a.test', 'x' * 600_000)
                  for _ in range(2)]
        for draft in drafts:
            self.assertEqual(self.alice.send(draft)['code'], 200)
        self.assertEqual(self.bob.list_messages()['code'], 451)
        self.assertEqual(self.bob.delete(drafts[0]['msg_id'])['code'], 200)
        inbox = self.bob.list_messages()['messages']
        self.assertEqual(len(inbox), 1)
        self.assertFalse(inbox[0]['read'])

    def setUp(self):
        super().setUp()
        self.alice = self.account('alice')
        self.bob = self.account('bob')
        self.draft = self.alice.new_mail('bob@a.test', 'سلام', 'متن فارسی 🌍')

    def test_lifecycle_and_exact_fields(self):
        """Expected: SEND/LIST/FETCH/DELETE exact fields and durable read semantics."""
        self.assertEqual(self.bob.list_messages()['messages'], [])
        self.assertEqual(self.alice.send(self.draft),
                         {'type': 'SEND', 'code': 200,
                          'msg_id': self.draft['msg_id']})
        expected = {'msg_id': self.draft['msg_id'], 'from': 'alice@a.test',
                    'to': 'bob@a.test', 'subject': 'سلام', 'read': False}
        self.assertEqual(self.bob.list_messages(),
                         {'type': 'LIST', 'code': 200, 'messages': [expected]})
        self.assertEqual(self.bob.list_messages()['messages'], [expected])
        fetched = self.bob.fetch(self.draft['msg_id'])
        self.assertEqual(fetched, {'type': 'FETCH', 'code': 200,
                                  'mail': dict(expected, body='متن فارسی 🌍',
                                               attachments=[], read=True)})
        self.assertTrue(self.bob.list_messages()['messages'][0]['read'])
        self.assertEqual(self.bob.delete(self.draft['msg_id']),
                         {'type': 'DELETE', 'code': 200})
        self.assertEqual(self.bob.list_messages()['messages'], [])
        self.assertEqual(self.bob.fetch(self.draft['msg_id'])['code'], 404)
        self.assertEqual(self.bob.delete(self.draft['msg_id'])['code'], 404)

    def test_sender_spoofing(self):
        """Expected: extra from field ignored; stored sender is session user."""
        self.draft['from'] = 'admin@a.test'
        self.assertEqual(self.alice.send(self.draft)['code'], 200)
        self.assertEqual(self.bob.fetch(self.draft['msg_id'])['mail']['from'],
                         'alice@a.test')

    def test_empty_content(self):
        """Expected: empty strings are valid subject/body."""
        self.draft.update(subject='', body='')
        self.assertEqual(self.alice.send(self.draft)['code'], 200)

    def test_ownership(self):
        """Expected: knowing another user's UUID grants no FETCH/DELETE access."""
        self.alice.send(self.draft)
        self.assertEqual(self.alice.list_messages()['messages'], [])
        self.assertEqual(self.alice.fetch(self.draft['msg_id'])['code'], 404)
        self.assertEqual(self.alice.delete(self.draft['msg_id'])['code'], 404)
        self.assertFalse(self.bob.list_messages()['messages'][0]['read'])
        self.assertEqual(self.bob.fetch(str(uuid.uuid4()))['code'], 404)

    def test_duplicate_identical_and_deleted(self):
        """Expected: same UUID/content=200, one copy, no resurrection after DELETE."""
        for _ in range(2):
            self.assertEqual(self.alice.send(self.draft)['code'], 200)
        self.assertEqual(len(self.bob.list_messages()['messages']), 1)
        self.bob.delete(self.draft['msg_id'])
        self.assertEqual(self.alice.send(self.draft)['code'], 200)
        self.assertEqual(self.bob.list_messages()['messages'], [])

    def test_duplicate_conflicts(self):
        """Expected: differences in subject/body/to/from=409, original unmodified."""
        self.alice.send(self.draft)
        for key, value in [('subject', 'changed'), ('body', 'changed'),
                           ('to', 'alice@a.test')]:
            with self.subTest(field=key):
                self.assertEqual(self.alice.send(dict(self.draft, **{key: value}))
                                 ['code'], 409)
        self.assertEqual(self.bob.send(self.draft)['code'], 409)
        self.assertEqual(self.bob.fetch(self.draft['msg_id'])['mail']['body'],
                         self.draft['body'])

    def test_missing_recipient(self):
        """Expected: local missing recipient=550, nothing inserted."""
        self.draft['to'] = 'missing@a.test'
        self.assertEqual(self.alice.send(self.draft)['code'], 550)
        self.assertEqual(self.bob.list_messages()['messages'], [])

    def test_external_not_implemented(self):
        """Expected: external destination=451 with explicit reason, never 550/200."""
        self.draft['to'] = 'bob@b.test'
        response = self.alice.send(self.draft)
        self.assertEqual(response['code'], 451)
        self.assertIn('not implemented', response['message'])

    def test_attachments_not_implemented(self):
        """Expected: valid metadata gets explicit 451, no 202 or stored mail."""
        self.draft['attachments'] = [{'name': 'a.txt', 'size': 0,
                                     'sha256': '0' * 64}]
        self.assertEqual(self.alice.send(self.draft)['code'], 451)
        self.assertEqual(self.bob.list_messages()['messages'], [])

    def test_temporary_storage_failure(self):
        """Expected: sqlite failure=451; retry same draft succeeds once."""
        with patch.object(self.server.storage, 'deliver',
                          side_effect=sqlite3.OperationalError('private-value')):
            self.assertEqual(self.alice.send(self.draft)['code'], 451)
        self.assertEqual(self.bob.list_messages()['messages'], [])
        self.assertEqual(self.alice.retry(self.draft['msg_id'])['code'], 200)
        self.assertEqual(len(self.bob.list_messages()['messages']), 1)

    def test_rollback_after_history_insert(self):
        """Expected: failed inbox insert rolls history back too; later retry works."""
        with self.server.storage.connection() as db:
            db.execute("CREATE TRIGGER fail_insert BEFORE INSERT ON messages "
                       "BEGIN SELECT RAISE(ABORT, 'test failure'); END")
        self.assertEqual(self.alice.send(self.draft)['code'], 451)
        with self.server.storage.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM delivery_history')
                             .fetchone()[0], 0)
            db.execute('DROP TRIGGER fail_insert')
        self.assertEqual(self.alice.retry(self.draft['msg_id'])['code'], 200)

    def test_maximum_frame_rejected_if_fetch_would_overflow(self):
        """Expected: legal SEND frame that cannot fit FETCH is rejected before store."""
        self.draft.update(subject='', body='')
        overhead = len(encode_message(self.draft)) - 4
        self.draft['body'] = 'x' * (MAX_PAYLOAD - overhead)
        self.assertEqual(len(encode_message(self.draft)), MAX_PAYLOAD + 4)
        self.assertEqual(self.alice.send(self.draft)['code'], 400)
        self.assertEqual(self.bob.list_messages()['messages'], [])


def invalid_mail_case(field, value, remove=False):
    def test(self):
        draft = dict(self.draft)
        if remove:
            del draft[field]
        else:
            draft[field] = value
        self.assertEqual(self.alice.send(draft)['code'], 400)
        self.assertEqual(self.bob.list_messages()['messages'], [])
    test.__doc__ = 'Expected: invalid SEND field=400; recipient inbox unchanged.'
    return test


for name, field, value in [
    ('uuid', 'msg_id', 'bad'), ('uuid_type', 'msg_id', 4),
    ('to', 'to', 'bob'), ('empty_to', 'to', '@a.test'),
    ('subject', 'subject', 3), ('body', 'body', None),
    ('attachments', 'attachments', {}),
    ('attachment_item', 'attachments', [3]),
    ('attachment_size', 'attachments', [{'name': 'a', 'size': True,
                                        'sha256': '0' * 64}]),
]:
    setattr(MailTests, 'test_invalid_' + name, invalid_mail_case(field, value))
for field in ('to', 'subject', 'body', 'attachments'):
    setattr(MailTests, 'test_missing_' + field,
            invalid_mail_case(field, None, remove=True))
