"""Author lookup only. Organisers manage status through the local CLI."""

from datetime import datetime
from html import escape
import os
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

from .store import STATUS_LABELS, StatusStore


_PAGE_TEMPLATE = Path(__file__).with_name('status_page.html').read_text(encoding='utf-8')
_LOOKUP_FORM = Path(__file__).with_name('lookup_form.html').read_text(encoding='utf-8')


def page(result='', *, show_form=True):
    heading = 'Check submission status' if show_form else 'Your abstract status'
    return (_PAGE_TEMPLATE
            .replace('@heading@', heading)
            .replace('@form@', _LOOKUP_FORM if show_form else '')
            .replace('@result@', result))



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


def recorded_time(timestamp):
    if timestamp is None:
        return '<span>Date unavailable</span>'
    moment = datetime.fromisoformat(timestamp.replace('Z', '+00:00')).astimezone(ZoneInfo('Europe/London'))
    label = f'{moment.day} {moment:%b %Y, %H:%M %Z}'
    return f'<time datetime="{escape(timestamp)}">{label}</time>'


def render_progress(history):
    current, updated = history[-1]
    recorded = {status for status, _ in history}
    stages = [
        ('Submission received', ('received',)),
        ('Under review', ('under-review',)),
        ('Decision', ('accepted', 'not-accepted')),
    ]
    active = next(index for index, (_, statuses) in enumerate(stages) if current in statuses)
    steps = []
    for index, (label, statuses) in enumerate(stages):
        if index == active:
            if label == 'Decision':
                label = STATUS_LABELS[current]
            state, icon, note = 'current', '●', 'Current status'
        elif index < active:
            if index != 0 and recorded.isdisjoint(statuses):
                continue
            state, icon, note = 'complete', '✓', 'Completed'
        else:
            state, icon, note = 'upcoming', '○', 'Upcoming'
        current_step = ' aria-current="step"' if index == active else ''
        steps.append(
            f'<li class="{state}"{current_step}><span class="step-icon" aria-hidden="true">{icon}</span>'
            f'<div><strong>{escape(label)}</strong><span class="step-state">{note}</span></div></li>'
        )

    events = ''.join(
        f'<li>{escape(STATUS_LABELS[status])}{recorded_time(timestamp)}</li>'
        for status, timestamp in reversed(history)
    )
    last_update = f'<p class="recorded">Last recorded {recorded_time(updated)}</p>' if updated else ''
    return f'''<section class="progress" aria-labelledby="progress-heading">
    <h2 id="progress-heading">Submission progress</h2>
    {last_update}
    <ol class="steps" role="list">{''.join(steps)}</ol>
    <details class="history">
      <summary>Show status history</summary>
      <ol>{events}</ol>
    </details>
  </section>
  <a href="">Check another abstract</a>'''


def lookup_result(store, environ):
    try:
        response_id, access_code = read_lookup_fields(environ)
    except ValueError:
        return '400 Bad Request', '<p class="result" role="alert">Enter both fields to check your status.</p>', True

    try:
        history = store.lookup_history(response_id, access_code)
    except (OSError, ValueError, sqlite3.Error):
        return '503 Service Unavailable', '<p class="result" role="alert">The status service is temporarily unavailable. Please try again later.</p>', True

    if history is None:
        return '200 OK', '<p class="result" role="alert">Those details did not match a submission. Check your Response ID and access code.</p>', True
    return '200 OK', render_progress(history), False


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
        show_form = True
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
            status, result, show_form = lookup_result(store, environ)
        elif method != 'GET':
            status = '405 Method Not Allowed'
            headers.append(('Allow', 'GET, POST'))

        body = page(result, show_form=show_form).encode('utf-8')
        headers.append(('Content-Length', str(len(body))))
        start_response(status, headers)
        return [body]

    return application
