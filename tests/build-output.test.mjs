import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const readDist = (path) => readFileSync(new URL(`../dist/${path}`, import.meta.url), 'utf8');

// Assertion messages name the pattern instead of dumping the whole page.
const assertHas = (html, pattern, label = String(pattern)) =>
  assert.ok(pattern.test(html), `expected to find ${label}`);
const assertLacks = (html, pattern, label = String(pattern)) =>
  assert.ok(!pattern.test(html), `expected not to find ${label}`);

test('nav links are home-relative on subpages only', () => {
  assertHas(readDist('blog/index.html'), /href="\/#about"/);
  assertHas(readDist('blog/index.html'), /class="brand" href="\/#top"/);
  assertHas(readDist('index.html'), /href="#about"/);
});

test('blog index, RSS feed and nav link exist', () => {
  assertHas(readDist('blog/index.html'), /<h1[^>]*>Blog<\/h1>/);
  assertHas(readDist('rss.xml'), /<rss version="2.0">/);
  assertHas(readDist('index.html'), /<a href="\/blog\/"[^>]*data-nav-link/);
  assertHas(readDist('blog/index.html'), /<a href="\/blog\/" aria-current="page"/);
  assertHas(readDist('index.html'), /rel="alternate" type="application\/rss\+xml"/);
});

test('blog template file is not published', () => {
  assertLacks(readDist('rss.xml'), /_template/);
  assertLacks(readDist('blog/index.html'), /_template/);
});

test('sitemap lists the blog and is linked from robots.txt', () => {
  const sitemap = readDist('sitemap-0.xml');
  assertHas(sitemap, /<loc>https:\/\/riccardozuliani\.com\/blog\/<\/loc>/);
  assertHas(readDist('robots.txt'), /Sitemap: https:\/\/riccardozuliani\.com\/sitemap-index\.xml/);
});
