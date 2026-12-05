const RECEIPT_SENDER = 'gd2027liv@gmail.com';
const RECEIPT_BCC = ''; // Optional: enter the address that should receive a blind copy.
const RECEIPT_LOG = 'GD2027 receipt log';
const RECEIPT_TRACKER = 'https://gd2027-abstract-tracker.gd2027liv.workers.dev/';

function onOpen() {
  SpreadsheetApp.getUi().createMenu('GD2027')
    .addItem('Preview and send receipts', 'sendGd2027Receipts')
    .addToUi();
}

function sendGd2027Receipts() {
  const ui = SpreadsheetApp.getUi();
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const source = book.getActiveSheet();
  try {
    if (Session.getEffectiveUser().getEmail().toLowerCase() !== RECEIPT_SENDER) {
      throw new Error('Open this spreadsheet as ' + RECEIPT_SENDER + ' to send receipts.');
    }
    if (RECEIPT_BCC && !isReceiptEmail_(RECEIPT_BCC)) {
      throw new Error('Enter one valid Bcc address in the script settings.');
    }
    const ready = readGd2027Receipts_(book, source);
    if (!ready.length) {
      ui.alert('No new receipts to send. Check the receipt log for any rows marked Check Gmail.');
      return;
    }
    const preview = ready.slice(0, 10).map(({ id, email }) => id + ' → ' + email).join('\n');
    const rest = ready.length > 10 ? '\n… and ' + (ready.length - 10) + ' more. Review all recipients in the source tab.' : '';
    const bcc = RECEIPT_BCC ? '\nBcc: ' + RECEIPT_BCC : '';
    const confirm = ui.alert('Send ' + ready.length + ' GD2027 receipt(s)?',
      'From: ' + RECEIPT_SENDER + bcc + '\n\n' + preview + rest, ui.ButtonSet.YES_NO);
    if (confirm !== ui.Button.YES) return;

    const lock = LockService.getDocumentLock();
    lock.waitLock(5000);
    try {
      if (JSON.stringify(readGd2027Receipts_(book, source)) !== JSON.stringify(ready)) {
        throw new Error('The batch changed since the preview. Open the menu again to review it.');
      }
      writeGd2027Receipts_(book, ready);
    } finally {
      lock.releaseLock();
    }
    ui.alert('Sent ' + ready.length + ' GD2027 receipt(s).');
  } catch (error) {
    ui.alert(error.message);
  }
}

function readGd2027Receipts_(book, source) {
  if (source.getName() === RECEIPT_LOG) {
    throw new Error('Select the tab containing the Jisc export and try again.');
  }
  const [headers, ...rows] = source.getDataRange().getDisplayValues();
  const columns = headers.map(header => header.toLowerCase()
    .replace(/^\s*\d+\.\s*/, '').replace(/[^a-z0-9]/g, ''));
  const idColumn = columns.indexOf('responseid');
  const emailHeaders = ['email', 'emailaddress', 'pleaseprovideyouremailaddress',
    'correspondingauthoremail', 'correspondingauthorsemail', 'correspondingauthoremailaddress',
    'correspondingauthorsemailaddress'];
  const emailColumns = columns.map((header, index) => emailHeaders.includes(header) ? index : -1)
    .filter(index => index !== -1);
  if (idColumn === -1 || columns.lastIndexOf('responseid') !== idColumn || emailColumns.length !== 1) {
    throw new Error('Use one Response ID column and one Corresponding author email column. Remove or rename any other email column.');
  }
  const codeColumn = columns.indexOf('accesscode');
  const log = book.getSheetByName(RECEIPT_LOG);
  const logged = new Set(log ? log.getDataRange().getDisplayValues().slice(1).map(row => row[0]) : []);
  const ready = new Map();
  rows.forEach((row, index) => {
    if (row.every(cell => !cell.trim())) return;
    const id = row[idColumn].trim();
    const key = 'ID ' + id;
    if (logged.has(key)) return;
    const email = row[emailColumns[0]].trim();
    const code = codeColumn === -1 ? '' : row[codeColumn].trim();
    if (!id || id.length > 128 || /[\x00-\x1f\x7f]/.test(id) || !isReceiptEmail_(email)
        || (code && !/^[A-Za-z0-9_-]{43}$/.test(code))) {
      throw new Error('Check the response ID, author email and access code in row ' + (index + 2) + '.');
    }
    const previous = ready.get(key);
    if (previous && (previous.email !== email || previous.code !== code)) {
      throw new Error('Conflicting details for Response ID ' + id + '. Check the source tab.');
    }
    ready.set(key, { id, email, code });
  });
  return [...ready.values()];
}

function isReceiptEmail_(email) {
  return /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$/.test(email);
}

function writeGd2027Receipts_(book, batch) {
  const recipients = batch.length * (RECEIPT_BCC ? 2 : 1);
  if (recipients > MailApp.getRemainingDailyQuota()) {
    throw new Error('This batch exceeds the remaining Gmail daily quota. Select a smaller batch.');
  }
  let log = book.getSheetByName(RECEIPT_LOG);
  if (!log) {
    log = book.insertSheet(RECEIPT_LOG);
    log.appendRow(['Response ID', 'Author email', 'Status', 'Updated']);
    log.setFrozenRows(1);
  }
  for (const { id, email, code } of batch) {
    const row = log.getLastRow() + 1;
    // Keep an ambiguous outcome out of retries until the organiser checks Sent mail.
    log.getRange(row, 1, 1, 4).setValues([['ID ' + id, "'" + email, 'Check Gmail', new Date()]]);
    SpreadsheetApp.flush();
    const tracking = code ? '\n\nAccess code: ' + code + '\nCheck your submission status: ' + RECEIPT_TRACKER : '';
    const message = {
      to: email,
      subject: 'GD2027 abstract submission received [' + id + ']',
      body: 'Thank you for submitting your abstract to GD2027. We have received your submission and will contact you once the review is complete.\n\nResponse ID: '
        + id + tracking + '\n\nKind regards,\nGD2027 Organising Committee',
      name: 'GD2027 Organising Committee',
    };
    if (RECEIPT_BCC) message.bcc = RECEIPT_BCC;
    try {
      MailApp.sendEmail(message);
      log.getRange(row, 3, 1, 2).setValues([['Sent', new Date()]]);
      SpreadsheetApp.flush();
    } catch (error) {
      throw new Error('Stopped at Response ID ' + id + '. Check Gmail Sent before retrying this receipt.');
    }
  }
}
