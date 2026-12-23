import assert from 'node:assert/strict';
import { mkdtemp, readdir, readFile, utimes, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, beforeEach, test } from 'node:test';
import { createIntake, FORM_PATH, readForm, toLead, visitorOf } from './server.mjs';

const VALID = {
  name: 'Ada Lovelace King',
  email: 'ada@example.com',
  company: 'Analytical Engines',
  topic: 'project',
  message: 'Hello\r\nworld',
  website: '',
  'cf-turnstile-response': 'good-token',
};

let crm;
let turnstile;
let outboxDir;
let intake;
let base;

/** A local HTTP server that records what it receives and answers `reply`. */
async function fakeServer(reply) {
  const fake = { requests: [], reply };
  fake.server = createServer(async (request, response) => {
    let body = '';
    for await (const chunk of request) body += chunk;
    fake.requests.push({ url: request.url, headers: request.headers, body: JSON.parse(body) });
    const { status, json } = fake.reply(fake.requests.at(-1));
    response.writeHead(status, { 'Content-Type': 'application/json' }).end(JSON.stringify(json));
  });
  fake.url = await listen(fake.server);
  return fake;
}

async function listen(server) {
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  return `http://127.0.0.1:${server.address().port}`;
}

const close = (server) =>
  new Promise((resolve) => {
    server.close(resolve);
    server.closeAllConnections();
  });

const send = (fields = {}, headers = { Accept: 'application/json' }) =>
  fetch(base + FORM_PATH, {
    method: 'POST',
    headers,
    body: new URLSearchParams({ ...VALID, ...fields }),
    redirect: 'manual',
  });

beforeEach(async () => {
  crm = await fakeServer(() => ({ status: 201, json: { result: 'created', lead: 'lead-1' } }));
  turnstile = await fakeServer(({ body }) => ({ status: 200, json: { success: body.response === 'good-token' } }));
  outboxDir = await mkdtemp(join(tmpdir(), 'outbox-'));
  intake = createIntake({
    crmUrl: crm.url,
    webhookId: 'hook-1',
    webhookKey: 'secret-key',
    turnstileSecret: 'turnstile-secret',
    siteverifyUrl: turnstile.url,
    outboxDir,
  });
  base = await listen(intake.server);
});

afterEach(() => Promise.all([intake.server, crm.server, turnstile.server].map(close)));

test('a request becomes a lead in the CRM and leaves the outbox', async () => {
  const response = await send();
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true });

  const [{ url, headers, body }] = crm.requests;
  assert.equal(url, '/api/public/leads/hook-1/');
  assert.equal(headers.authorization, 'Bearer secret-key');
  assert.equal(body.first_name, 'Ada');
  assert.equal(body.last_name, 'Lovelace King');
  assert.equal(body.email, 'ada@example.com');
  assert.equal(body.company_name, 'Analytical Engines');
  assert.equal(body.title, 'Nuovo progetto');
  assert.equal(body.description, 'Hello\nworld');
  assert.equal(body.Verificata, 'sì');
  assert.deepEqual(Object.keys(body).slice(-2), ['Verificata', 'Ricevuta']);
  assert.match(body.external_id, /^[0-9a-f-]{36}$/);
  assert.deepEqual(await readdir(outboxDir), []);
});

test('without JavaScript the visitor lands on the result pages', async () => {
  const sent = await send({}, { Accept: 'text/html' });
  assert.equal(sent.status, 303);
  assert.equal(sent.headers.get('location'), '/contact/sent/');
  const refused = await send({ email: 'nope' }, { Accept: 'text/html' });
  assert.equal(refused.headers.get('location'), '/contact/error/');
});

test('a request without a valid Turnstile token is kept, marked as unverified', async () => {
  await send({ 'cf-turnstile-response': '' });
  await send({ 'cf-turnstile-response': 'bad-token' });
  assert.deepEqual(crm.requests.map(({ body }) => body.title), ['[Non verificata] Nuovo progetto', '[Non verificata] Nuovo progetto']);
  assert.equal(turnstile.requests.length, 1);
});

test('the honeypot is answered like a real request but goes nowhere', async () => {
  const response = await send({ website: 'https://spam.example' });
  assert.deepEqual(await response.json(), { ok: true });
  assert.equal(crm.requests.length, 0);
  assert.deepEqual(await readdir(outboxDir), []);
});

test('invalid fields are refused before anything is stored', async () => {
  const cases = [{ name: ' ' }, { email: 'a@b' }, { topic: 'toString' }, { message: '' }, { message: 'x'.repeat(5001) }, { company: 'x'.repeat(201) }];
  for (const fields of cases) {
    assert.ok(readForm(new URLSearchParams({ ...VALID, ...fields })).invalid.length === 1, JSON.stringify(fields).slice(0, 40));
  }
  assert.equal((await send({ email: 'a@b' })).status, 400);
  assert.equal(crm.requests.length, 0);
});

test('while the CRM is down the request waits and is delivered later with the same id', async () => {
  crm.reply = () => ({ status: 502, json: {} });
  assert.deepEqual(await (await send()).json(), { ok: true });
  assert.equal((await readdir(outboxDir)).length, 1);

  crm.reply = () => ({ status: 201, json: { result: 'created' } });
  await intake.retryPending();
  assert.deepEqual(await readdir(outboxDir), []);
  assert.equal(crm.requests[0].body.external_id, crm.requests[1].body.external_id);
});

test('a request the CRM refuses is reported to the visitor and not kept', async () => {
  crm.reply = () => ({ status: 400, json: { result: 'rejected', errors: { email: ['Enter a valid email address.'] } } });
  const response = await send();
  assert.equal(response.status, 400);
  assert.deepEqual(await response.json(), { ok: false });
  assert.deepEqual(await readdir(outboxDir), []);
});

test('requests wait in the outbox until the webhook is configured', async () => {
  const unset = createIntake({ outboxDir, siteverifyUrl: turnstile.url });
  const url = await listen(unset.server);
  const response = await fetch(url + FORM_PATH, { method: 'POST', body: new URLSearchParams(VALID), headers: { Accept: 'application/json' } });
  assert.equal(response.status, 200);
  const [file] = await readdir(outboxDir);
  assert.equal(JSON.parse(await readFile(join(outboxDir, file))).email, VALID.email);
  await close(unset.server);
});

test('health turns bad once a request has been stuck', async () => {
  assert.deepEqual(await (await fetch(`${base}/healthz`)).json(), { ok: true, pending: 0 });
  crm.reply = () => ({ status: 401, json: { detail: 'Wrong key.' } });
  await send();
  const [file] = await readdir(outboxDir);
  assert.equal((await fetch(`${base}/healthz`)).status, 200);
  const anHourAgo = new Date(Date.now() - 3_600_000);
  await utimes(join(outboxDir, file), anHourAgo, anHourAgo);
  assert.equal((await fetch(`${base}/healthz`)).status, 503);
});

test('one visitor can send five requests, then has to wait', async () => {
  const statuses = [];
  for (let i = 0; i < 6; i += 1) {
    statuses.push((await send({}, { Accept: 'application/json', 'X-Forwarded-For': '203.0.113.7' })).status);
  }
  assert.deepEqual(statuses, [200, 200, 200, 200, 200, 429]);
  assert.equal((await send({}, { Accept: 'application/json', 'X-Forwarded-For': '203.0.113.8' })).status, 200);
});

test('requests without Turnstile have their own limit and leave room for real visitors', async () => {
  const from = (i) => ({ Accept: 'application/json', 'X-Forwarded-For': `203.0.113.${i}` });
  const statuses = [];
  for (let i = 0; i < 12; i += 1) statuses.push((await send({ 'cf-turnstile-response': '' }, from(i))).status);
  assert.deepEqual(statuses, [...Array(10).fill(200), 429, 429]);
  assert.equal(crm.requests.length, 10);
  assert.equal((await send({}, from(100))).status, 200);
});

test('an IPv6 visitor is a whole /64, however the address is written', () => {
  assert.equal(visitorOf('203.0.113.7'), '203.0.113.7');
  assert.equal(visitorOf('::ffff:203.0.113.7'), '203.0.113.7');
  assert.equal(visitorOf('2001:db8:1:2:3:4:5:6'), '2001:db8:1:2');
  assert.equal(visitorOf('2001:0DB8:1:2::9'), '2001:db8:1:2');
  assert.equal(visitorOf('2001:db8::9'), '2001:db8:0:0');
  assert.equal(visitorOf('::1'), '0:0:0:0');
});

test('refused requests count towards the visitor limit too', async () => {
  const headers = { Accept: 'application/json', 'X-Forwarded-For': '2001:db8::1' };
  for (let i = 0; i < 5; i += 1) assert.equal((await send({ email: 'nope' }, headers)).status, 400);
  assert.equal((await send({}, { ...headers, 'X-Forwarded-For': '2001:db8::2' })).status, 429);
});

test('checking a form is fast whatever it contains', () => {
  const start = performance.now();
  for (const text of [`a@${'.'.repeat(64_000)}@`, `a@${'a.'.repeat(32_000)} `, ' '.repeat(64_000)]) {
    readForm(new URLSearchParams({ ...VALID, name: text, email: text, message: text }).toString());
  }
  assert.ok(performance.now() - start < 250);
});

test('a request that waited longer than its deletion period is dropped', async () => {
  crm.reply = () => ({ status: 502, json: {} });
  await send();
  const [verified] = await readdir(outboxDir);
  await send({ 'cf-turnstile-response': '' });
  const unverified = (await readdir(outboxDir)).find((name) => name !== verified);
  await writeFile(join(outboxDir, 'half.json.tmp'), '{');
  const age = async (days) => {
    const then = new Date(Date.now() - days * 86_400_000);
    for (const name of await readdir(outboxDir)) await utimes(join(outboxDir, name), then, then);
    await intake.dropExpired();
    return (await readdir(outboxDir)).sort();
  };
  assert.deepEqual(await age(29), [verified, unverified, 'half.json.tmp'].sort());
  assert.deepEqual(await age(31), [verified]);
  assert.deepEqual(await age(731), []);
});

test('oversized bodies, other methods and other paths are refused', async () => {
  assert.equal((await send({ message: 'x'.repeat(70_000) })).status, 413);
  assert.equal((await fetch(base + FORM_PATH)).status, 405);
  assert.equal((await fetch(`${base}/elsewhere`)).status, 404);
});

test('a single-word name has no last name', () => {
  const { fields } = readForm(new URLSearchParams({ ...VALID, name: 'Cher' }));
  const lead = toLead({ fields, verified: true, id: '1', receivedAt: '' });
  assert.equal(lead.first_name, 'Cher');
  assert.equal(lead.last_name, '');
});
