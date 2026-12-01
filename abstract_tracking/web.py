"""Author lookup only. Organisers manage status through the local CLI."""

from html import escape
import os
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs

from .store import STATUS_LABELS, StatusStore


def page(result=''):
    return f'''<!doctype html>
<html lang="en-GB">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Check submission status | GD2027</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: #faf9f5; color: #17313e; font: 17px/1.6 system-ui, sans-serif; }}
    main {{ max-width: 580px; margin: 0 auto; padding: 48px 20px; }}
    h1 {{ font: 2.15rem/1.1 Georgia, serif; margin: 8px 0 16px; }}
    label {{ display: block; font-weight: 600; margin-top: 16px; }}
    input {{ display: block; width: 100%; padding: 10px; border: 1px solid #596c73; color: inherit; background: white; font: inherit; }}
    button {{ margin-top: 20px; padding: 10px 18px; border: 0; background: #9e302d; color: white; font: inherit; font-weight: 600; cursor: pointer; }}
    :focus-visible {{ outline: 3px solid #9e302d; outline-offset: 3px; }}
    .result {{ margin-top: 24px; padding: 12px 16px; border-left: 3px solid #17313e; background: #eaf0ed; }}
  </style>
</head>
<body>
<main>
  <strong>GD2027</strong>
  <h1>Check submission status</h1>
  <p>Enter your Jisc Response ID and the private access code from the organising team.</p>
  <form method="post">
    <label for="response-id">Response ID</label>
    <input id="response-id" name="response_id" required maxlength="128" autocapitalize="none" spellcheck="false">
    <label for="access-code">Access code</label>
    <input id="access-code" name="access_code" type="password" required maxlength="160" autocomplete="off">
    <button type="submit">Check status</button>
  </form>
  {result}
</main>
</body>
</html>'''


def read_lookup_fields(environ):
    content_type = environ.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower()
    length = int(environ.get('CONTENT_LENGTH') or '0')
    if content_type != 'application/x-www-form-urlencoded' or not 0 < length <= 4096:
        raise ValueError('Invalid form request.')
    fields = parse_qs(
        environ['wsgi.input'].read(length).decode('utf-8'),
        keep_blank_values=True,
        strict_parsing=True,
        max_num_fields=2,
        errors='strict',
    )
    if set(fields) != {'response_id', 'access_code'}:
        raise ValueError('Both lookup fields are required.')
    return fields['response_id'][0], fields['access_code'][0]


def lookup_result(store, environ):
    try:
        response_id, access_code = read_lookup_fields(environ)
    except ValueError:
        return '400 Bad Request', '<p class="result" role="alert">Enter both fields to check your status.</p>'

    try:
        current = store.lookup(response_id, access_code)
    except (OSError, ValueError, sqlite3.Error):
        return '503 Service Unavailable', '<p class="result" role="alert">The status service is temporarily unavailable. Please try again later.</p>'

    if current is None:
        return '200 OK', '<p class="result" role="alert">Those details did not match a submission. Check your Response ID and access code.</p>'
    status = escape(STATUS_LABELS[current])
    return '200 OK', f'<p class="result" role="status"><strong>Current status</strong><br>{status}</p>'


def create_app(data_dir=None):
    """Build an HTTPS-hostable WSGI app using a configured private store."""
    if data_dir is None:
        data_dir = os.environ.get('GD2027_TRACKING_DIR')
    if not data_dir:
        raise ValueError('Set GD2027_TRACKING_DIR to the private tracker directory.')
    store = StatusStore(Path(data_dir))

    def application(environ, start_response):
        status = '200 OK'
        result = ''
        headers = [
            ('Content-Type', 'text/html; charset=utf-8'),
            ('Cache-Control', 'no-store'),
            ('Referrer-Policy', 'no-referrer'),
            ('X-Content-Type-Options', 'nosniff'),
            ('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"),
        ]
        method = environ.get('REQUEST_METHOD', '')
        if environ.get('PATH_INFO', '') not in ('', '/'):
            status = '404 Not Found'
        elif method == 'POST':
            status, result = lookup_result(store, environ)
        elif method != 'GET':
            status = '405 Method Not Allowed'
            headers.append(('Allow', 'GET, POST'))

        body = page(result).encode('utf-8')
        headers.append(('Content-Length', str(len(body))))
        start_response(status, headers)
        return [body]

    return application
