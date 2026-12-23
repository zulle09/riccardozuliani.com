// Receives the site's contact form and hands each request to BottleCRM's lead webhook.
//
// A valid request is written to the outbox before the visitor gets an answer and leaves it only
// once the CRM has it, so a CRM that is down or updating loses nothing. The request's id is the
// webhook's `external_id`, which makes a repeated delivery harmless.
//
// The field names, limits and path are a contract with src/components/ContactForm.astro.
import { randomUUID } from 'node:crypto';
import { mkdir, readdir, readFile, rename, rm, stat, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { isIPv6 } from 'node:net';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

export const FORM_PATH = '/webhook/contact';
const SITEVERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify';
// deploy/crm/summary.py looks for these titles, and retention.py too for the prefix.
const TOPICS = { project: 'Nuovo progetto', job: 'Offerta di lavoro', other: 'Altro' };
const UNVERIFIED_PREFIX = '[Non verificata] ';

const MAX_BODY_BYTES = 64 * 1024;
const VERIFY_TIMEOUT_MS = 5_000;
const CRM_TIMEOUT_MS = 8_000;
const RETRY_EVERY_MS = 60_000;
const STUCK_AFTER_MS = 15 * 60_000;
const MAX_PER_VISITOR = { count: 5, windowMs: 10 * 60_000 };
// Separate, so a flood of requests that skip Turnstile cannot use up the room of real visitors.
const MAX_VERIFIED = { count: 100, windowMs: 60 * 60_000 };
const MAX_UNVERIFIED = { count: 10, windowMs: 60 * 60_000 };
// How long a request may wait for the CRM. The same periods as deploy/crm/retention.py.
const DAY_MS = 24 * 60 * 60_000;
const KEEP_VERIFIED_MS = 730 * DAY_MS;
const KEEP_UNVERIFIED_MS = 30 * DAY_MS;

const log = (message, details = {}) => console.log(JSON.stringify({ message, ...details }));

class Refusal extends Error {
  constructor(status, reason) {
    super(reason);
    this.status = status;
  }
}

/** Counts hits per key in memory only, so no visitor address is ever written down. */
function rateLimit({ count, windowMs }) {
  const hits = new Map(); // The key with the oldest last hit comes first.
  return (key) => {
    const now = Date.now();
    for (const [other, times] of hits) {
      if (now - times.at(-1) < windowMs) break;
      hits.delete(other);
    }
    const recent = (hits.get(key) ?? []).filter((time) => now - time < windowMs);
    if (recent.length >= count) return false;
    hits.delete(key);
    hits.set(key, [...recent, now]);
    return true;
  };
}

/** What counts as one visitor: an IPv4 address, or a whole IPv6 /64, which one connection owns. */
export function visitorOf(ip) {
  if (!isIPv6(ip)) return ip;
  const mapped = /^::ffff:([\d.]+)$/i.exec(ip);
  if (mapped) return mapped[1];
  const [start, end] = ip.split('::').map((side) => side.split(':').filter(Boolean));
  const zeros = end ? Array(Math.max(0, 8 - start.length - end.length)).fill('0') : [];
  const groups = [...start, ...zeros, ...(end ?? [])].slice(0, 4);
  return groups.map((group) => parseInt(group, 16).toString(16)).join(':');
}

async function readBody(request) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size > MAX_BODY_BYTES) throw new Refusal(413, 'body too large');
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString('utf8');
}

/** The form's fields, trimmed and checked again: the browser's own checks can be skipped. */
export function readForm(body) {
  const form = new URLSearchParams(body);
  const text = (name) => (form.get(name) ?? '').replaceAll('\r\n', '\n').trim();
  const fields = {
    name: text('name'),
    email: text('email'),
    company: text('company'),
    topic: text('topic'),
    message: text('message'),
  };
  const invalid = [
    (!fields.name || fields.name.length > 200) && 'name',
    // The length first: the pattern gets slow on very long text.
    (fields.email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(fields.email)) && 'email',
    fields.company.length > 200 && 'company',
    !Object.hasOwn(TOPICS, fields.topic) && 'topic',
    (!fields.message || fields.message.length > 5000) && 'message',
  ].filter(Boolean);
  return {
    fields,
    invalid,
    isBot: text('website') !== '',
    token: text('cf-turnstile-response'),
  };
}

export function toLead({ fields, verified, id, receivedAt }) {
  const [firstName, ...rest] = fields.name.split(/\s+/);
  const topic = TOPICS[fields.topic];
  return {
    external_id: id,
    first_name: firstName,
    last_name: rest.join(' '),
    email: fields.email,
    company_name: fields.company,
    title: verified ? topic : UNVERIFIED_PREFIX + topic,
    description: fields.message,
    // Not lead fields: the CRM adds these to the notes and to the enquiry as "label: value" lines.
    // A repeat enquiry keeps the lead's first title, so the topic has to be here too.
    // retention.py and summary.py expect Verificata and Ricevuta to be the last two lines, in this
    // order.
    Argomento: topic,
    Verificata: verified ? 'sì' : 'no',
    Ricevuta: receivedAt,
  };
}

export function createIntake({ crmUrl, webhookId, webhookKey, turnstileSecret, outboxDir, siteverifyUrl = SITEVERIFY_URL }) {
  const visitorAllowed = rateLimit(MAX_PER_VISITOR);
  const verifiedAllowed = rateLimit(MAX_VERIFIED);
  const unverifiedAllowed = rateLimit(MAX_UNVERIFIED);
  const canDeliver = Boolean(crmUrl && webhookId && webhookKey);
  const fileOf = (id) => join(outboxDir, `${id}.json`);

  async function isHuman(token, ip) {
    if (!turnstileSecret || !token) return false;
    try {
      const response = await fetch(siteverifyUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ secret: turnstileSecret, response: token, remoteip: ip }),
        signal: AbortSignal.timeout(VERIFY_TIMEOUT_MS),
      });
      return (await response.json()).success === true;
    } catch (error) {
      log('Turnstile could not be reached; request kept as unverified', { error: error.message });
      return false;
    }
  }

  /** @returns {Promise<'delivered' | 'refused' | 'later' | 'unreachable'>} */
  async function deliver(id) {
    if (!canDeliver) return 'unreachable';
    const file = fileOf(id);
    const lead = await readFile(file, 'utf8').catch(() => null);
    if (lead === null) return 'delivered'; // The other of "just received" and "retry" got there first.
    let response;
    try {
      response = await fetch(new URL(`/api/public/leads/${webhookId}/`, crmUrl), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${webhookKey}` },
        body: lead,
        signal: AbortSignal.timeout(CRM_TIMEOUT_MS),
      });
    } catch (error) {
      log('CRM could not be reached; will retry', { id, error: error.cause?.code ?? error.name });
      return 'unreachable';
    }
    const answer = await response.json().catch(() => ({}));
    if (response.ok) {
      await rm(file, { force: true });
      log('Request delivered to the CRM', { id, result: answer.result, lead: answer.lead });
      return 'delivered';
    }
    // The answer's `errors` can quote the visitor's values, so only the field names are logged.
    log('CRM did not take the request', {
      id,
      status: response.status,
      detail: answer.detail,
      fields: Object.keys(answer.errors ?? {}),
    });
    if (response.status === 429) return 'unreachable';
    return response.status === 400 ? 'refused' : 'later';
  }

  async function pending() {
    const names = await readdir(outboxDir);
    return names.filter((name) => name.endsWith('.json')).map((name) => name.slice(0, -5));
  }

  // A request the CRM refuses here stays in the outbox: its visitor was already told it arrived.
  async function retryPending() {
    for (const id of await pending()) {
      if ((await deliver(id)) === 'unreachable') return;
    }
  }

  /** Deletes what has waited longer than the privacy notice allows a request to be kept. */
  async function dropExpired() {
    for (const name of await readdir(outboxDir)) {
      const file = join(outboxDir, name);
      const age = Date.now() - (await stat(file)).mtimeMs;
      if (age < KEEP_UNVERIFIED_MS) continue;
      // Anything but a .json is half a file, left by a crash while writing it.
      const verified = name.endsWith('.json') && JSON.parse(await readFile(file, 'utf8')).Verificata === 'sì';
      if (verified && age < KEEP_VERIFIED_MS) continue;
      await rm(file, { force: true });
      log('Request deleted: it waited for the CRM for too long', { file: name });
    }
  }

  async function accept(request) {
    const ip = request.headers['x-forwarded-for'] ?? request.socket.remoteAddress;
    if (!visitorAllowed(visitorOf(ip))) throw new Refusal(429, 'too many requests from one visitor');
    const { fields, invalid, isBot, token } = readForm(await readBody(request));
    if (isBot) {
      // Answered like a real request, so a bot cannot tell that it was caught.
      log('Request dropped: honeypot filled');
      return;
    }
    if (invalid.length > 0) throw new Refusal(400, `invalid fields: ${invalid.join(', ')}`);

    const verified = await isHuman(token, ip);
    const hasRoom = verified ? verifiedAllowed : unverifiedAllowed;
    if (!hasRoom('all')) throw new Refusal(429, `too many ${verified ? 'verified' : 'unverified'} requests`);

    const id = randomUUID();
    const lead = toLead({ fields, verified, id, receivedAt: new Date().toISOString() });
    // Written under another name first, so a retry never reads half a file.
    const file = fileOf(id);
    await writeFile(`${file}.tmp`, JSON.stringify(lead), { mode: 0o600 });
    await rename(`${file}.tmp`, file);
    log('Request received', { id, verified });

    if ((await deliver(id)) === 'refused') {
      // Trying again would change nothing, and the visitor is still here to be told.
      await rm(file, { force: true });
      throw new Refusal(400, 'refused by the CRM');
    }
  }

  /** Not ok once a request has waited too long, so `docker compose ps` shows the problem. */
  async function health() {
    const ids = await pending();
    const files = await Promise.all(ids.map((id) => stat(fileOf(id)).catch(() => null)));
    const stuck = files.some((file) => file && Date.now() - file.mtimeMs > STUCK_AFTER_MS);
    return { ok: !stuck, pending: ids.length };
  }

  const server = createServer(async (request, response) => {
    const [path] = request.url.split('?');
    const json = (status, body) => {
      response.writeHead(status, { 'Content-Type': 'application/json' }).end(JSON.stringify(body));
    };
    if (path === '/healthz') {
      const state = await health().catch(() => ({ ok: false }));
      return json(state.ok ? 200 : 503, state);
    }
    if (path !== FORM_PATH) return json(404, { ok: false });
    if (request.method !== 'POST') {
      response.setHeader('Allow', 'POST');
      return json(405, { ok: false });
    }

    let status = 200;
    try {
      await accept(request);
    } catch (error) {
      status = error instanceof Refusal ? error.status : 500;
      log('Request not accepted', { status, reason: error.message });
    }
    const ok = status === 200;
    if (request.headers.accept?.includes('application/json')) return json(status, { ok });
    // Without JavaScript the browser follows the form post to one of the site's result pages.
    response.writeHead(303, { Location: ok ? '/contact/sent/' : '/contact/error/' }).end();
  });

  return { server, retryPending, dropExpired };
}

async function main() {
  const { CRM_URL, LEAD_WEBHOOK_ID, LEAD_WEBHOOK_KEY, TURNSTILE_SECRET_KEY, OUTBOX_DIR = '/data', PORT = '8080' } = process.env;
  if (!LEAD_WEBHOOK_ID || !LEAD_WEBHOOK_KEY) log('LEAD_WEBHOOK_ID or LEAD_WEBHOOK_KEY is empty: requests wait in the outbox');
  if (!TURNSTILE_SECRET_KEY) log('TURNSTILE_SECRET_KEY is empty: every request is marked as unverified');
  await mkdir(OUTBOX_DIR, { recursive: true });

  const { server, retryPending, dropExpired } = createIntake({
    crmUrl: CRM_URL,
    webhookId: LEAD_WEBHOOK_ID,
    webhookKey: LEAD_WEBHOOK_KEY,
    turnstileSecret: TURNSTILE_SECRET_KEY,
    outboxDir: OUTBOX_DIR,
  });
  const retry = async () => {
    await retryPending().catch((error) => log('Retry failed', { error: error.message }));
    await dropExpired().catch((error) => log('Cleaning the outbox failed', { error: error.message }));
    setTimeout(retry, RETRY_EVERY_MS).unref();
  };
  server.listen(Number(PORT), () => log('Listening', { port: Number(PORT) }));
  await retry();
  process.on('SIGTERM', () => server.close(() => process.exit(0)));
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) await main();
