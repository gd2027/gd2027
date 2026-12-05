"""Preview and send GD2027 acknowledgements from a Jisc CSV."""

import argparse
from contextlib import closing
from email.headerregistry import Address
from email.message import EmailMessage
from getpass import getpass
import os
from pathlib import Path
import smtplib
import sqlite3
import ssl
import sys

from .store import read_submission_contacts


SENDER = 'gd2027liv@gmail.com'
DEFAULT_TEXT = (
    'Thank you for submitting your abstract to GD2027. We have received your submission '
    'and will contact you once the review is complete.'
)
DEFAULT_LOG = Path.home() / '.gd2027-tracking' / 'email-receipts.sqlite3'
ROOT = Path(__file__).resolve().parents[1]


def gemini_receipt_text():
    key = os.environ.get('GEMINI_API_KEY')
    if not key:
        raise ValueError('Set GEMINI_API_KEY before using --gemini.')
    try:
        from google import genai
    except ImportError:
        raise ValueError('Install the Gemini SDK with python3 -m pip install -U google-genai.') from None
    prompt = (
        'Rewrite the following GD2027 abstract receipt as one short paragraph in plain English. '
        'Confirm receipt and say the author will be contacted after review. '
        'Do not include a greeting, subject, signature, Markdown, deadlines or new details.\n\n'
        + DEFAULT_TEXT
    )
    try:
        with genai.Client(api_key=key) as client:
            response = client.models.generate_content(
                model=os.environ.get('GD2027_GEMINI_MODEL', 'gemini-3.1-flash-lite'),
                contents=prompt,
            )
        text = (response.text or '').strip()
    except Exception:
        raise ValueError('Gemini could not generate the draft. Check the API key and model, or omit --gemini.') from None
    if not text or len(text) > 700:
        raise ValueError('Gemini returned an empty or unexpectedly long draft. Try again or omit --gemini.')
    return text


def build_message(response_id, recipient, text):
    try:
        address = Address(addr_spec=recipient)
        if not address.domain or address.addr_spec != recipient:
            raise ValueError
    except (ValueError, IndexError):
        raise ValueError(f'Check the corresponding author email for Response ID {response_id}.') from None
    message = EmailMessage()
    message['From'] = Address('GD2027 Organising Committee', addr_spec=SENDER)
    message['To'] = address
    message['Subject'] = f'GD2027 abstract submission received [{response_id}]'
    message.set_content(f'{text}\n\nResponse ID: {response_id}\n\nKind regards,\nGD2027 Organising Committee')
    return message


def send_batch(db, batch, password):
    with smtplib.SMTP_SSL('smtp.gmail.com', 465, context=ssl.create_default_context(), timeout=30) as smtp:
        smtp.login(SENDER, password)
        count = 0
        for response_id, message in batch:
            # Record the attempt first so a lost SMTP connection cannot cause an automatic resend.
            with db:
                claim = db.execute(
                    "INSERT OR IGNORE INTO receipts (response_id, state) VALUES (?, 'check')", (response_id,)
                )
            if claim.rowcount == 0:
                continue
            try:
                smtp.send_message(message)
            except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused):
                with db:
                    db.execute('DELETE FROM receipts WHERE response_id = ?', (response_id,))
                raise ValueError(f'Gmail rejected Response ID {response_id}. Correct the issue and retry.') from None
            except OSError:
                raise ValueError(f'Check Gmail Sent for Response ID {response_id} before retrying. Delivery is uncertain.') from None
            with db:
                db.execute("UPDATE receipts SET state = 'sent' WHERE response_id = ?", (response_id,))
            print(f'Gmail accepted Response ID {response_id}.')
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path, help='Jisc Uncoded CSV including Response ID and author email.')
    parser.add_argument('--email-column', help='Exact column heading if the author email cannot be detected.')
    parser.add_argument('--gemini', action='store_true', help='Ask Gemini to polish the generic receipt.')
    parser.add_argument('--send', action='store_true', help='Send after a terminal confirmation. Default is preview only.')
    parser.add_argument('--log', type=Path, default=DEFAULT_LOG, help='Private SQLite log outside the website checkout.')
    args = parser.parse_args()
    try:
        log = args.log.expanduser().resolve()
        if log.is_relative_to(ROOT):
            raise ValueError('Keep the receipt log outside the website checkout.')
        contacts = read_submission_contacts(args.csv.expanduser(), email_column=args.email_column)
        if log.exists():
            with closing(sqlite3.connect(log.as_uri() + '?mode=ro', uri=True)) as db:
                previous = dict(db.execute('SELECT response_id, state FROM receipts'))
        else:
            previous = {}
        for response_id in contacts.keys() & previous.keys():
            if previous[response_id] == 'check':
                print(f'Response ID {response_id} skipped. Check Gmail Sent for this earlier attempt.')
        pending = [(response_id, email) for response_id, email in contacts.items() if response_id not in previous]
        if not pending:
            print('No new receipts to send.')
            return 0

        batch = [(response_id, build_message(response_id, email, DEFAULT_TEXT)) for response_id, email in pending]
        if args.gemini:
            text = gemini_receipt_text()
            batch = [(response_id, build_message(response_id, email, text)) for response_id, email in pending]
        print(f'{len(batch)} new receipt(s) from {SENDER}')
        for response_id, message in batch:
            print(f'{response_id} → {message["To"]}')
        print('\nSample subject:', batch[0][1]['Subject'])
        print(batch[0][1].get_content())
        if not args.send or input('Type SEND to confirm this batch: ') != 'SEND':
            return 0
        password = getpass('Gmail app password: ').replace(' ', '')
        if not password:
            raise ValueError('A Gmail app password is required to send.')
        log.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        log.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(log)) as db:
            with db:
                db.execute('CREATE TABLE IF NOT EXISTS receipts (response_id TEXT PRIMARY KEY, state TEXT NOT NULL)')
            count = send_batch(db, batch, password)
        print(f'Gmail accepted {count} receipt(s) from this batch.')
        return 0
    except (ValueError, OSError, sqlite3.Error, EOFError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
