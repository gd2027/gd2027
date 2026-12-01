import pageTemplate from "../abstract_tracking/status_page.html";
import lookupForm from "../abstract_tracking/lookup_form.html";

const headers = {
  "Content-Type": "text/html; charset=utf-8",
  "Cache-Control": "no-store",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
};
const statusLabels = {
  received: "Received",
  "under-review": "Under review",
  accepted: "Accepted",
  "not-accepted": "Not accepted",
};
const stages = [
  { label: "Submission received", statuses: ["received"] },
  { label: "Under review", statuses: ["under-review"] },
  { label: "Decision", statuses: ["accepted", "not-accepted"] },
];
const londonTime = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/London", year: "numeric", month: "short", day: "numeric",
  hour: "2-digit", minute: "2-digit", timeZoneName: "short",
});

function page(result = "", { status = 200, showForm = true, allow = false } = {}) {
  const heading = showForm ? "Check submission status" : "Your abstract status";
  const html = pageTemplate
    .replaceAll("@heading@", heading)
    .replace("@form@", () => showForm ? lookupForm : "")
    .replace("@result@", () => result);
  return new Response(html, {
    status,
    headers: allow ? { ...headers, Allow: "GET, POST" } : headers,
  });
}

function message(text, status = 200) {
  return page(`<p class="result" role="alert">${text}</p>`, { status });
}

async function readFields(request) {
  const contentType = request.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase();
  if (contentType !== "application/x-www-form-urlencoded" || !request.body) return null;
  const maxBytes = 4096;
  if (Number(request.headers.get("Content-Length")) > maxBytes) return null;

  const body = new Uint8Array(maxBytes);
  const reader = request.body.getReader();
  let length = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      if (length + value.length > maxBytes) {
        await reader.cancel();
        return null;
      }
      body.set(value, length);
      length += value.length;
    }
    const fields = new URLSearchParams(new TextDecoder("utf-8", { fatal: true }).decode(body.subarray(0, length)));
    if (fields.size !== 2 || !fields.has("response_id") || !fields.has("access_code")) return null;
    return {
      responseId: fields.get("response_id").trim(),
      accessCode: fields.get("access_code").trim(),
    };
  } catch {
    return null;
  } finally {
    reader.releaseLock();
  }
}

function decodeKey(value) {
  // A 32-byte unpadded base64url key has 43 characters and two zero padding bits.
  if (typeof value !== "string" || !/^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$/.test(value)) {
    return null;
  }
  return Uint8Array.from(atob(value.replaceAll("-", "+").replaceAll("_", "/") + "="), (character) => character.charCodeAt(0));
}

async function authorized(responseId, accessCode, key) {
  if (!responseId || [...responseId].length > 128 || /[\p{C}\p{Z}]/u.test(responseId.replaceAll(" ", ""))) {
    return false;
  }
  const signature = decodeKey(accessCode);
  if (!signature) return false;
  const signingKey = await crypto.subtle.importKey("raw", key, { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  return crypto.subtle.verify("HMAC", signingKey, signature, new TextEncoder().encode(responseId));
}

function recordedTime(timestamp) {
  if (timestamp === null) return "<span>Date unavailable</span>";
  const time = new Date(timestamp);
  return `<time datetime="${time.toISOString()}">${londonTime.format(time)}</time>`;
}

function renderProgress(history) {
  const { status: current, changed_at: updated } = history.at(-1);
  const recorded = new Set(history.map(({ status }) => status));
  const active = stages.findIndex(({ statuses }) => statuses.includes(current));
  const steps = stages.map(({ label, statuses }, index) => {
    let state = "upcoming", icon = "○", note = "Upcoming";
    if (index === active) {
      if (label === "Decision") label = statusLabels[current];
      [state, icon, note] = ["current", "●", "Current status"];
    } else if (index < active) {
      if (index !== 0 && !statuses.some((status) => recorded.has(status))) return "";
      [state, icon, note] = ["complete", "✓", "Completed"];
    }
    const currentStep = index === active ? ' aria-current="step"' : "";
    return `<li class="${state}"${currentStep}><span class="step-icon" aria-hidden="true">${icon}</span><div><strong>${label}</strong><span class="step-state">${note}</span></div></li>`;
  }).join("");
  const events = history.toReversed().map(({ status, changed_at: timestamp }) =>
    `<li>${statusLabels[status]}${recordedTime(timestamp)}</li>`
  ).join("");
  const lastUpdate = updated ? `<p class="recorded">Last recorded ${recordedTime(updated)}</p>` : "";
  return `<section class="progress" aria-labelledby="progress-heading">
    <h2 id="progress-heading">Submission progress</h2>
    ${lastUpdate}
    <ol class="steps" role="list">${steps}</ol>
    <details class="history">
      <summary>Show status history</summary>
      <ol>${events}</ol>
    </details>
  </section>
  <a href="">Check another abstract</a>`;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url, 303);
    }
    if (url.pathname !== "/") return page("", { status: 404 });
    if (request.method === "GET") return page();
    if (request.method !== "POST") return page("", { status: 405, allow: true });

    const fields = await readFields(request);
    if (!fields?.responseId || !fields.accessCode) return message("Enter both fields to check your status.", 400);
    const { responseId, accessCode } = fields;
    const mismatch = "Those details did not match a submission. Check your Response ID and access code.";
    try {
      const key = decodeKey(env.TRACKING_ACCESS_KEY);
      if (!key) throw new Error("Invalid tracker configuration");
      if (!await authorized(responseId, accessCode, key)) return message(mismatch);
      const { results: history } = await env.DB.prepare(
        "SELECT status, changed_at FROM submission_history WHERE response_id = ? ORDER BY sequence"
      ).bind(responseId).all();
      if (!history.length) return message(mismatch);
      return page(renderProgress(history), { showForm: false });
    } catch {
      return message("The status service is temporarily unavailable. Please try again later.", 503);
    }
  },
};
