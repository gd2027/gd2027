"""Private storage for submission IDs, access codes, and review status."""

import base64
from contextlib import closing, contextmanager
import csv
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
from tempfile import NamedTemporaryFile
from typing import Optional


STATUS_LABELS = {
    'received': 'Received',
    'under-review': 'Under review',
    'accepted': 'Accepted',
    'not-accepted': 'Not accepted',
}
_CSV_STATUS_ALIASES = {'recived': 'received', 'accept': 'accepted', 'rejected': 'not-accepted'}

_REPOSITORY = Path(__file__).resolve().parents[1]
_KEY_BYTES = 32
_CODE_LENGTH = 43
_MAX_ID_LENGTH = 128


def _response_id(value: str) -> str:
    value = value.strip()
    if not value or len(value) > _MAX_ID_LENGTH or not value.isprintable():
        raise ValueError('Enter a valid response ID.')
    return value


def _column_name(value: str) -> str:
    return ''.join(value.split()).casefold()


@contextmanager
def _response_csv(path, id_column):
    column_name = id_column or 'Response ID'
    try:
        with Path(path).open(encoding='utf-8-sig', newline='') as export:
            rows = csv.reader(export, strict=True)
            header = next(rows, [])
            matches = [index for index, name in enumerate(header) if _column_name(name) == _column_name(column_name)]
            if len(matches) != 1:
                raise ValueError('Choose a single response ID column in the CSV export.')
            id_index = matches[0]

            def responses():
                for row in rows:
                    if not any(value.strip() for value in row):
                        continue
                    try:
                        response_id = _response_id(row[id_index])
                    except (IndexError, ValueError):
                        raise ValueError(f'Invalid or missing response ID on CSV line {rows.line_num}.') from None
                    yield response_id, row, rows.line_num

            yield header, id_index, responses()
    except (csv.Error, UnicodeError):
        raise ValueError('Provide a valid UTF-8 CSV export.') from None


def read_submission_updates(path: Path, id_column: Optional[str] = None) -> dict[str, Optional[str]]:
    updates: dict[str, Optional[str]] = {}
    with _response_csv(path, id_column) as (header, id_index, responses):
        status_columns = [
            index for index, name in enumerate(header)
            if index != id_index and _column_name(name) == 'status'
        ]
        if len(status_columns) > 1:
            raise ValueError('Include only one Status column in the CSV export.')
        status_index = status_columns[0] if status_columns else None

        for response_id, row, line in responses:
            field = row[status_index] if status_index is not None and status_index < len(row) else ''
            status = '-'.join(field.casefold().replace('-', ' ').split())
            status = _CSV_STATUS_ALIASES.get(status, status)
            if field.strip() and status not in STATUS_LABELS:
                choices = ', '.join(STATUS_LABELS.values())
                raise ValueError(f'Invalid Status on CSV line {line}. Use {choices}, or leave it blank.')
            previous = updates.get(response_id)
            if previous and status and previous != status:
                raise ValueError(f'Conflicting statuses for the same response ID on CSV line {line}.')
            updates[response_id] = status or previous
    return updates


def read_submission_contacts(path: Path, id_column: Optional[str] = None,
                             email_column: Optional[str] = None) -> dict[str, str]:
    email_headings = {
        'email', 'emailaddress', 'pleaseprovideyouremailaddress', 'correspondingauthoremail',
        'correspondingauthorsemail', 'correspondingauthoremailaddress', 'correspondingauthorsemailaddress',
    }
    if email_column:
        email_headings = {_column_name(email_column)}

    contacts = {}
    with _response_csv(path, id_column) as (header, id_index, responses):
        matches = []
        for index, name in enumerate(header):
            if index == id_index:
                continue
            if not email_column:
                number, dot, question = name.partition('.')
                if dot and number.strip().isdigit():
                    name = question
                name = name.replace("'", "").replace("’", "")
            if _column_name(name) in email_headings:
                matches.append(index)
        if len(matches) > 1 or (email_column and not matches):
            raise ValueError('Choose a single author email column with --email-column.')
        email_index = matches[0] if matches else None
        for response_id, row, line in responses:
            email = row[email_index].strip() if email_index is not None and email_index < len(row) else ''
            if email and not email.isprintable():
                raise ValueError(f'Invalid author email on CSV line {line}.')
            previous = contacts.get(response_id, '')
            if previous and email and previous != email:
                raise ValueError(f'Conflicting author emails for the same response ID on CSV line {line}.')
            contacts[response_id] = email or previous
    return contacts


def _access_code(secret: bytes, response_id: str) -> str:
    digest = hmac.digest(secret, response_id.encode('utf-8'), 'sha256')
    return base64.urlsafe_b64encode(digest).decode('ascii').rstrip('=')


def _authorized_response_id(secret: bytes, response_id: str, access_code: str) -> Optional[str]:
    try:
        response_id = _response_id(response_id)
    except ValueError:
        return None
    access_code = access_code.strip()
    if len(access_code) != _CODE_LENGTH or not access_code.isascii():
        return None
    if not hmac.compare_digest(_access_code(secret, response_id), access_code):
        return None
    return response_id


class StatusStore:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir).expanduser().resolve()
        if self.data_dir.is_relative_to(_REPOSITORY):
            raise ValueError('Store tracker data outside the website checkout.')
        self._database = self.data_dir / 'submissions.sqlite3'
        self._key_file = self.data_dir / 'access.key'

    def _check_directory(self) -> None:
        if not self.data_dir.is_dir():
            raise ValueError('Initialise the tracker first.')
        if self.data_dir.stat().st_mode & 0o077:
            raise ValueError('Use a private tracker directory with permissions 0700.')

    @staticmethod
    def _check_file(path: Path) -> None:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'The private tracker file {path.name} is missing or invalid.')
        if path.stat().st_mode & 0o077:
            raise ValueError(f'The private tracker file {path.name} must have permissions 0600.')

    @contextmanager
    def _connection(self):
        self._check_directory()
        self._check_file(self._database)
        self._check_file(self._key_file)
        key = self._key_file.read_bytes()
        if len(key) != _KEY_BYTES:
            raise ValueError('The tracker access key is invalid.')
        with closing(sqlite3.connect(f'{self._database.as_uri()}?mode=rw', uri=True)) as connection:
            connection.execute('PRAGMA foreign_keys = ON')
            with connection:
                yield connection, key

    def initialize(self) -> None:
        self.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._check_directory()
        if self._database.exists() and not self._key_file.exists():
            raise ValueError('Restore the original access key before opening the existing tracker.')

        if not self._key_file.exists():
            # Publish the key atomically so another process cannot read a partial key.
            with NamedTemporaryFile(dir=self.data_dir) as pending:
                pending.write(secrets.token_bytes(_KEY_BYTES))
                pending.flush()
                os.fsync(pending.fileno())
                try:
                    os.link(pending.name, self._key_file)
                except FileExistsError:
                    pass

        try:
            fd = os.open(self._database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)

        with self._connection() as (connection, _):
            connection.execute('BEGIN IMMEDIATE')
            connection.execute('''
                CREATE TABLE IF NOT EXISTS submissions (
                    response_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'received'
                        CHECK (status IN ('received', 'under-review', 'accepted', 'not-accepted'))
                )
            ''')
            connection.execute('''
                CREATE TABLE IF NOT EXISTS submission_history (
                    sequence INTEGER PRIMARY KEY,
                    response_id TEXT NOT NULL REFERENCES submissions (response_id),
                    status TEXT NOT NULL,
                    changed_at TEXT
                )
            ''')
            connection.execute('''
                CREATE INDEX IF NOT EXISTS submission_history_by_response
                ON submission_history (response_id, sequence)
            ''')
            # Existing submissions predate timestamp recording.
            connection.execute('''
                INSERT INTO submission_history (response_id, status)
                SELECT response_id, status FROM submissions
                WHERE NOT EXISTS (
                    SELECT 1 FROM submission_history
                    WHERE submission_history.response_id = submissions.response_id
                )
            ''')
            connection.execute('''
                CREATE TRIGGER IF NOT EXISTS record_submission_received
                AFTER INSERT ON submissions
                BEGIN
                    INSERT INTO submission_history (response_id, status, changed_at)
                    VALUES (NEW.response_id, NEW.status, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
                END
            ''')
            connection.execute('''
                CREATE TRIGGER IF NOT EXISTS record_submission_status_change
                AFTER UPDATE OF status ON submissions
                WHEN OLD.status <> NEW.status
                BEGIN
                    INSERT INTO submission_history (response_id, status, changed_at)
                    VALUES (NEW.response_id, NEW.status, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
                END
            ''')

    def import_csv(self, path: Path, id_column: Optional[str] = None) -> int:
        updates = read_submission_updates(path, id_column)
        with self._connection() as (connection, _):
            cursor = connection.executemany('''
                INSERT INTO submissions (response_id) VALUES (?)
                ON CONFLICT (response_id) DO NOTHING
            ''', ((response_id,) for response_id in updates))
            connection.executemany('''
                UPDATE submissions SET status = ? WHERE response_id = ? AND status <> ?
            ''', (
                (status, response_id, status)
                for response_id, status in updates.items() if status is not None
            ))
            return cursor.rowcount

    def set_status(self, response_id: str, status: str) -> None:
        response_id = _response_id(response_id)
        if status not in STATUS_LABELS:
            raise ValueError('Choose a valid submission status.')
        with self._connection() as (connection, _):
            cursor = connection.execute(
                'UPDATE submissions SET status = ? WHERE response_id = ?', (status, response_id),
            )
            if not cursor.rowcount:
                raise ValueError('Import this response ID before updating its status.')

    @staticmethod
    def _get_status(connection: sqlite3.Connection, response_id: str) -> Optional[str]:
        row = connection.execute('SELECT status FROM submissions WHERE response_id = ?', (response_id,)).fetchone()
        return row[0] if row else None

    def issue_code(self, response_id: str) -> str:
        response_id = _response_id(response_id)
        with self._connection() as (connection, key):
            if self._get_status(connection, response_id) is None:
                raise ValueError('Import this response ID before issuing an access code.')
            return _access_code(key, response_id)

    def lookup(self, response_id: str, access_code: str) -> Optional[str]:
        with self._connection() as (connection, key):
            match = _authorized_response_id(key, response_id, access_code)
            if match is None:
                return None
            return self._get_status(connection, match)

    def lookup_history(self, response_id: str, access_code: str) -> Optional[list[tuple[str, Optional[str]]]]:
        with self._connection() as (connection, key):
            match = _authorized_response_id(key, response_id, access_code)
            if match is None:
                return None
            rows = connection.execute('''
                SELECT status, changed_at FROM submission_history
                WHERE response_id = ? ORDER BY sequence
            ''', (match,)).fetchall()
            return rows or None
