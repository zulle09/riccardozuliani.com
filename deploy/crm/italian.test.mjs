import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import { createContext, runInContext } from 'node:vm';

const read = (name) => readFile(new URL(name, import.meta.url), 'utf8');
const dictionary = JSON.parse(await read('italian.json'));

const load = async (texts) => {
  const context = createContext({});
  runInContext((await read('italian.js')).replace('{{dictionary}}', () => JSON.stringify(texts)), context);
  return { crmItalian: context.crmItalian, intl: runInContext('Intl', context) };
};

test('every Italian text uses only parts that its English text has', () => {
  const names = (text) => [...text.matchAll(/\{(\w+)\}/g)].map(([, name]) => name);
  for (const [scope, texts] of Object.entries(dictionary)) {
    for (const [english, italian] of Object.entries(texts)) {
      assert.equal(typeof italian, 'string', `${scope}: ${english}`);
      for (const name of names(italian)) assert(names(english).includes(name), `${scope}: ${english}`);
    }
  }
});

test('no general pattern can match a whole name', () => {
  // "Due Torri" and "Fase due" are names: "due" is Italian for two.
  const general = Object.keys(dictionary['*']).filter((text) => /\{(?!n\d*\}|us\d*\}|t\d*\})\w+\}/.test(text));
  assert.deepEqual(general.filter((text) => /^(due \{\w+\}|\{\w+\} due|\{\w+\})$/i.test(text)), []);
});

test('texts, amounts and dates become Italian', async () => {
  const { crmItalian, intl } = await load(dictionary);
  assert.equal(crmItalian('Settings', '/settings'), 'Impostazioni');
  assert.equal(crmItalian('  Convert lead\n', '/leads/1'), '  Converti lead\n');
  assert.equal(crmItalian('Home · BottleCRM', '/').includes('BottleCRM'), false);
  assert.equal(crmItalian('Something nobody has translated'), 'Something nobody has translated');
  const amount = new intl.NumberFormat('en-US', { style: 'currency', currency: 'EUR' });
  assert.equal(amount.format(1234.5).replace(/\s/g, ' '), '1.234,50 €');
  const day = new intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
  assert.equal(day.format(new Date('2026-12-23')), '23 dic');
});

test('the most specific place wins, and names that people typed stay as they are', async () => {
  const { crmItalian } = await load({
    '*': { Support: 'Assistenza', Sent: 'Inviato', '{n} days late': '{n} giorni di ritardo', 'Edit {t}': 'Modifica {t}' },
    '/invoices': { Sent: 'Inviata' },
    '/invoices .v2-pill': { Sent: 'Emessa' },
    '.v2-record-title': { 'New project': 'Nuovo progetto' },
  });
  const pill = (selector) => selector === '.v2-pill';
  const title = (selector) => selector.includes('.v2-record-title');
  assert.equal(crmItalian('Sent', '/leads'), 'Inviato');
  assert.equal(crmItalian('Sent', '/invoices/1'), 'Inviata');
  assert.equal(crmItalian('Sent', '/invoices/1', pill), 'Emessa');
  assert.equal(crmItalian('Sent · 3 days late', '/leads'), 'Inviato · 3 giorni di ritardo');
  assert.equal(crmItalian('Edit Support', '/leads'), 'Modifica Assistenza');
  assert.equal(crmItalian('Support', '/projects/1', title), 'Support');
  assert.equal(crmItalian('New project', '/projects/new', title), 'Nuovo progetto');
});
