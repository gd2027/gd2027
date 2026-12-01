"""Organiser commands and a loopback-only preview server."""

import argparse
from pathlib import Path
import sqlite3
from wsgiref.simple_server import make_server

from .store import STATUS_LABELS, StatusStore
from .web import create_app


def main():
    parser = argparse.ArgumentParser(description='Manage GD2027 abstract tracking.')
    parser.add_argument('--data-dir', required=True, type=Path, help='Private directory outside the website checkout.')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('init', help='Create the private database and access-code key.')
    import_csv = commands.add_parser('import-csv', help='Register response IDs and apply any Status values from a Jisc CSV.')
    import_csv.add_argument('file', type=Path)
    import_csv.add_argument('--id-column', help='Name of the CSV response ID column if it differs from Response ID.')
    set_status = commands.add_parser('set-status', help='Update one submission.')
    set_status.add_argument('response_id')
    set_status.add_argument('status', choices=STATUS_LABELS)
    code = commands.add_parser('access-code', help='Show the private code to send to the corresponding author.')
    code.add_argument('response_id')
    serve = commands.add_parser('serve', help='Run the local preview at 127.0.0.1.')
    serve.add_argument('--port', type=int, default=8081)
    args = parser.parse_args()

    try:
        store = StatusStore(args.data_dir)
        if args.command == 'init':
            store.initialize()
            print('Private tracker initialised.')
        elif args.command == 'import-csv':
            count = store.import_csv(args.file, args.id_column)
            print(f'Added {count} response(s).')
        elif args.command == 'set-status':
            store.set_status(args.response_id, args.status)
            print(f'Status updated to {STATUS_LABELS[args.status]}.')
        elif args.command == 'access-code':
            print(store.issue_code(args.response_id))
        else:
            app = create_app(args.data_dir)
            with make_server('127.0.0.1', args.port, app) as server:
                print(f'Local preview at http://127.0.0.1:{server.server_port}/', flush=True)
                server.serve_forever()
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
