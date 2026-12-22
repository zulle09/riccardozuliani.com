import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { config } from '../deploy/editor/config.js';

const schemaSource = readFileSync(new URL('../src/content.config.ts', import.meta.url), 'utf8');
const schemaObject = schemaSource.match(/schema: z\.object\(\{([\s\S]*?)\n {2}\}\)/)[1];
const schema = new Map([...schemaObject.matchAll(/^ {4}(\w+): (.+),$/gm)].map(([, name, type]) => [name, type]));
const [blog] = config.collections;
const fields = new Map(blog.fields.map((field) => [field.name, field]));

test('the editor has one field for each property of the blog schema', () => {
  const names = [...fields.keys()].filter((name) => name !== 'body');
  assert.deepEqual(names.sort(), [...schema.keys()].sort());
});

test('a field that can be empty in the editor can be missing in the schema', () => {
  assert.equal(config.output.omit_empty_optional_fields, true);
  for (const [name, field] of fields) {
    if (field.required === false) assert.match(schema.get(name), /\.(optional|default)\(/, name);
  }
});

test('limits and choices match the schema', () => {
  assert.ok(schema.get('description').includes(`.max(${fields.get('description').maxlength})`));
  const languages = fields.get('lang').options.map(({ value }) => `'${value}'`).join(', ');
  assert.ok(schema.get('lang').includes(`z.enum([${languages}])`));
});

test('a new article starts as a draft', () => {
  assert.equal(fields.get('draft').default, true);
});
