"""Organiser commands for the Cloudflare-hosted abstract tracker."""

import argparse
import base64
import binascii
import csv
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from tempfile import NamedTemporaryFile

from .store import STATUS_LABELS, _access_code, _response_id, read_submission_contacts, read_submission_updates


_ROOT = Path(__file__).resolve().parents[1]
_PROJECT = _ROOT / 'cloudflare'
_KEY_BYTES = 32
_D1_BATCH_SIZE = 80


def _encode_key(key):
    return base64.urlsafe_b64encode(key).rstrip(b'=')


def _private_key_path(path):
    path = path.expanduser()
    if path.is_symlink() or path.resolve().is_relative_to(_ROOT):
        raise ValueError('Use a private key file outside the website checkout.')
    return path


def _create_key(path):
    path = _private_key_path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=path.parent) as pending:
        pending.write(_encode_key(secrets.token_bytes(_KEY_BYTES)) + b'\n')
        pending.flush()
        os.fsync(pending.fileno())
        try:
            os.link(pending.name, path)
        except FileExistsError:
            raise ValueError('The key file already exists. Use the original key.') from None


def _read_key(path):
    path = _private_key_path(path)
    if not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError('Use a private key file with permissions 0600.')
    encoded = path.read_bytes().strip()
    try:
        key = base64.b64decode(encoded + b'=', altchars=b'-_', validate=True)
    except binascii.Error:
        raise ValueError('The tracker access key is invalid.') from None
    if len(key) != _KEY_BYTES or _encode_key(key) != encoded:
        raise ValueError('The tracker access key is invalid.')
    return key


def _d1(args, *operation):
    wrangler = _PROJECT / 'node_modules/.bin/wrangler'
    if not wrangler.is_file():
        wrangler = shutil.which('wrangler')
        if not wrangler:
            raise ValueError('Install Wrangler with npm ci in the cloudflare directory.')
    target = ['--remote'] if args.remote else ['--local']
    if args.persist_to:
        target.extend(['--persist-to', str(args.persist_to.expanduser().resolve())])
    result = subprocess.run(
        [str(wrangler), 'd1', 'execute', 'DB', *target, *operation, '--config', 'wrangler.jsonc', '--json'],
        cwd=_PROJECT, capture_output=True, text=True,
    )
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or 'Check the Wrangler configuration.'
        raise ValueError(f'Wrangler could not complete the database operation. {detail}')
    return result.stdout


def _sql_text(value):
    # Encode the literal so quote and separator characters cannot change the SQL.
    return f"CAST(X'{value.encode('utf-8').hex()}' AS TEXT)"


def _query(args, sql):
    output = _d1(args, '--command', sql)
    try:
        [result] = json.loads(output)
        if result['success'] is True and isinstance(result['results'], list):
            return result['results']
    except (KeyError, TypeError, ValueError):
        pass
    raise ValueError('Wrangler returned an unexpected database response.')


def _import_ids(args):
    submissions = list(read_submission_updates(args.file, args.id_column).items())
    if submissions:
        with NamedTemporaryFile(suffix='.sql', mode='w', encoding='utf-8') as statements:
            for start in range(0, len(submissions), _D1_BATCH_SIZE):
                batch = submissions[start : start + _D1_BATCH_SIZE]
                ids = ', '.join(f'({_sql_text(response_id)})' for response_id, _ in batch)
                statements.write(
                    f'INSERT INTO submissions (response_id) VALUES {ids} '
                    'ON CONFLICT(response_id) DO NOTHING;\n'
                )
                statuses = ', '.join(
                    f'({_sql_text(response_id)}, {_sql_text(status)})'
                    for response_id, status in batch if status is not None
                )
                if statuses:
                    statements.write(
                        f'INSERT INTO submissions (response_id, status) VALUES {statuses} '
                        'ON CONFLICT(response_id) DO UPDATE SET status = excluded.status '
                        'WHERE submissions.status <> excluded.status;\n'
                    )
            statements.flush()
            _d1(args, '--file', statements.name, '--yes')
    count = sum(status is not None for _, status in submissions)
    print(f'Processed {len(submissions)} response ID(s). Status supplied for {count}.')


def _export_access_codes(args):
    source = args.file.expanduser()
    output = (args.output or source.with_name(f'{source.stem}-access-codes.csv')).expanduser().absolute()
    if output.resolve().is_relative_to(_ROOT):
        raise ValueError('Save the access codes outside the website checkout.')
    if output.exists() or output.is_symlink():
        raise ValueError('The output file already exists. Choose another path with --output.')

    contacts = read_submission_contacts(source, args.id_column, args.email_column)
    if not contacts:
        raise ValueError('No response IDs were found in the CSV.')
    key = _read_key(args.key_file)
    ids = list(contacts)
    registered = set()
    for start in range(0, len(ids), _D1_BATCH_SIZE):
        batch = ', '.join(_sql_text(response_id) for response_id in ids[start : start + _D1_BATCH_SIZE])
        rows = _query(args, f'SELECT response_id FROM submissions WHERE response_id IN ({batch})')
        registered.update(row['response_id'] for row in rows)
    missing = len(contacts.keys() - registered)
    if missing:
        raise ValueError(f'Import the CSV first. {missing} response ID(s) are missing from the tracker.')

    config = json.loads((_ROOT / 'content/conference.json').read_text(encoding='utf-8'))
    status_page = config.get('abstract_status_url') or ''
    with NamedTemporaryFile(mode='w', dir=output.parent, encoding='utf-8-sig', newline='') as pending:
        writer = csv.writer(pending, quoting=csv.QUOTE_ALL)
        writer.writerow(('Response ID', 'Corresponding author email', 'Access code', 'Status page'))
        for response_id, email in contacts.items():
            values = (response_id, email, _access_code(key, response_id), status_page)
            # Keep leading formula characters as text when Excel opens the CSV.
            writer.writerow('\t' + value if value.startswith(tuple('=+-@＝＋－＠')) else value for value in values)
        pending.flush()
        os.fsync(pending.fileno())
        try:
            os.link(pending.name, output)
        except FileExistsError:
            raise ValueError('The output file already exists. Choose another path with --output.') from None

    print(f'Saved {len(contacts)} private access code(s) to {output}')
    missing_email = sum(not email for email in contacts.values())
    if missing_email:
        print(f'{missing_email} row(s) have no author email in the source CSV.')


def main():
    parser = argparse.ArgumentParser(description='Manage the Cloudflare GD2027 abstract tracker.')
    parser.add_argument('--remote', action='store_true', help='Use the live D1 database instead of local D1.')
    parser.add_argument('--persist-to', type=Path, help='Use the same local data directory as wrangler dev.')
    commands = parser.add_subparsers(dest='command', required=True)
    init_key = commands.add_parser('init-key', help='Create a new private access key outside the checkout.')
    init_key.add_argument('path', type=Path)
    import_csv = commands.add_parser('import-csv', help='Import response IDs and optional statuses from a Jisc CSV export.')
    import_csv.add_argument('file', type=Path)
    import_csv.add_argument('--id-column', help='Name of the CSV ID column if it differs from Response ID.')
    set_status = commands.add_parser('set-status', help='Update the status of one submission.')
    set_status.add_argument('response_id')
    set_status.add_argument('status', choices=STATUS_LABELS)
    access_code = commands.add_parser('access-code', help='Show the private code for an imported response ID.')
    access_code.add_argument('response_id')
    access_code.add_argument('--key-file', type=Path, required=True, help='File matching the Worker secret.')
    access_codes = commands.add_parser('access-codes', help='Export private codes for all imported IDs in a Jisc CSV.')
    access_codes.add_argument('file', type=Path)
    access_codes.add_argument('--output', type=Path, help='Private CSV path. Defaults to a new file beside the input.')
    access_codes.add_argument('--key-file', type=Path, default=Path.home() / '.gd2027-tracking/access.key',
                              help='File matching the Worker secret. Defaults to the conference key.')
    access_codes.add_argument('--id-column', help='Name of the CSV ID column if it differs from Response ID.')
    access_codes.add_argument('--email-column', help='Name of the author email column if it cannot be detected.')
    args = parser.parse_args()

    if args.remote and args.persist_to:
        parser.error('--persist-to applies only to the local database.')
    try:
        if args.command == 'init-key':
            _create_key(args.path)
            print('Private tracker key created.')
        elif args.command == 'import-csv':
            _import_ids(args)
        elif args.command == 'access-codes':
            _export_access_codes(args)
        else:
            response_id = _response_id(args.response_id)
            reference = _sql_text(response_id)
            if args.command == 'set-status':
                status = _sql_text(args.status)
                records = _query(args, f'UPDATE submissions SET status = {status} WHERE response_id = {reference} RETURNING response_id')
                if not records:
                    raise ValueError('Import this response ID before updating its status.')
                print(f'Status updated to {STATUS_LABELS[args.status]}.')
            else:
                key = _read_key(args.key_file)
                if not _query(args, f'SELECT 1 FROM submissions WHERE response_id = {reference}'):
                    raise ValueError('Import this response ID before issuing an access code.')
                print(_access_code(key, response_id))
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
