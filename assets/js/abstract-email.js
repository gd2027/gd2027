(() => {
  'use strict';
  const form = document.getElementById('abstract-email-form');
  if (!form) return;

  const title = document.getElementById('abstract-email-title');
  const authors = document.getElementById('abstract-email-authors');
  const abstract = document.getElementById('abstract-email-text');
  const draft = document.getElementById('abstract-email-draft');
  const body = document.getElementById('abstract-email-body');
  const copy = document.getElementById('abstract-email-copy');
  const open = document.getElementById('abstract-email-open');
  const status = document.getElementById('abstract-email-status');
  const mailto = `mailto:${form.dataset.email}?subject=${encodeURIComponent(form.dataset.subject)}`;

  form.addEventListener('submit', event => {
    event.preventDefault();
    title.setCustomValidity(title.value.trim() ? '' : 'Enter the abstract title.');
    authors.setCustomValidity(authors.value.trim() ? '' : 'Enter the author name or names.');
    if (!form.reportValidity()) return;

    const lines = [`Abstract title: ${title.value.trim()}`, `Author(s): ${authors.value.trim()}`];
    const abstractText = abstract.value.trim();
    if (abstractText) lines.push('', 'Abstract:', abstractText);

    body.value = lines.join('\n');
    const draftUrl = `${mailto}&body=${encodeURIComponent(body.value.replace(/\n/g, '\r\n'))}`;
    // Long URLs can be truncated by the browser or mail app.
    const includeBody = draftUrl.length <= 1800;
    open.href = includeBody ? draftUrl : mailto;
    status.textContent = includeBody ? '' : 'Copy the text into your email draft before sending.';
    draft.hidden = false;
    body.focus();
  });

  for (const field of [title, authors, abstract]) {
    field.addEventListener('input', () => {
      field.setCustomValidity('');
      draft.hidden = true;
      body.value = '';
      open.removeAttribute('href');
      status.textContent = '';
    });
  }

  copy.addEventListener('click', async () => {
    const message = body.value;
    try {
      await navigator.clipboard.writeText(message);
      if (body.value === message) status.textContent = 'Email text copied.';
    } catch {
      if (body.value !== message) return;
      body.focus();
      body.select();
      status.textContent = 'Use your device’s Copy command to copy the selected text.';
    }
  });

  form.hidden = false;
})();
