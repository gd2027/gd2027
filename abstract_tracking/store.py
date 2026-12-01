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


def _access_code(secret: bytes, response_id: str) -> str:
    digest = hmac.digest(secret, response_id.encode('utf-8'), 'sha256')
    return base64.urlsafe_b64encode(digest).decode('ascii').rstrip('=')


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
            connection.execute('''
                CREATE TABLE IF NOT EXISTS submissions (
                    response_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'received'
                        CHECK (status IN ('received', 'under-review', 'accepted', 'not-accepted'))
                )
            ''')

    def import_csv(self, path: Path, id_column: Optional[str] = None) -> int:
        column_name = id_column or 'Response ID'
        ids = []
        try:
            with Path(path).open(encoding='utf-8-sig', newline='') as export:
                rows = csv.reader(export, strict=True)
                header = next(rows, [])
                matches = [index for index, name in enumerate(header) if _column_name(name) == _column_name(column_name)]
                if len(matches) != 1:
                    raise ValueError('Choose a single response ID column in the CSV export.')
                index = matches[0]

                for row in rows:
                    if not any(value.strip() for value in row):
                        continue
                    try:
                        ids.append((_response_id(row[index]),))
                    except (IndexError, ValueError):
                        raise ValueError(f'Invalid or missing response ID on CSV line {rows.line_num}.') from None
        except (csv.Error, UnicodeError):
            raise ValueError('Provide a valid UTF-8 CSV export.') from None

        with self._connection() as (connection, _):
            cursor = connection.executemany('''
                INSERT INTO submissions (response_id) VALUES (?)
                ON CONFLICT (response_id) DO NOTHING
            ''', ids)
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
            try:
                response_id = _response_id(response_id)
            except ValueError:
                return None
            access_code = access_code.strip()
            if len(access_code) != _CODE_LENGTH or not access_code.isascii():
                return None
            if not hmac.compare_digest(_access_code(key, response_id), access_code):
                return None
            return self._get_status(connection, response_id)
