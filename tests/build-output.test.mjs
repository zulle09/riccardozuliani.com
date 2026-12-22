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

test('sitemap lists the blog and privacy pages, not the noindex ones, and is linked from robots.txt', () => {
  const sitemap = readDist('sitemap-0.xml');
  assertHas(sitemap, /<loc>https:\/\/riccardozuliani\.com\/blog\/<\/loc>/);
  assertHas(sitemap, /<loc>https:\/\/riccardozuliani\.com\/privacy\/<\/loc>/);
  assertLacks(sitemap, /contact\/(sent|error)/);
  assertHas(readDist('robots.txt'), /Sitemap: https:\/\/riccardozuliani\.com\/sitemap-index\.xml/);
});

test('contact form posts to the intake service without JS', () => {
  const html = readDist('index.html');
  assertHas(html, /<form[^>]*data-contact-form[^>]*method="post"[^>]*action="\/webhook\/contact"/);
});

test('contact form fields match what the intake service expects', () => {
  const html = readDist('index.html');
  assertHas(html, /<input[^>]*name="name"[^>]*maxlength="200"[^>]*required/);
  assertHas(html, /<input[^>]*type="email"[^>]*name="email"[^>]*required/);
  assertHas(html, /<input[^>]*name="company"[^>]*maxlength="200"/);
  assertLacks(html, /<input[^>]*name="company"[^>]*required/);
  for (const value of ['project', 'job', 'other']) {
    assertHas(html, new RegExp(`<option[^>]*value="${value}"`));
  }
  assertHas(html, /<textarea[^>]*name="message"[^>]*maxlength="5000"[^>]*required/);
  assertHas(html, /<input[^>]*name="website"[^>]*tabindex="-1"[^>]*autocomplete="off"/);
});

test('contact section keeps the mailto link and links the privacy page', () => {
  const html = readDist('index.html');
  assertHas(html, /href="mailto:info@riccardozuliani.com"/);
  assertHas(html, /<form[\s\S]*href="\/privacy\/"[\s\S]*<\/form>/);
});

test('turnstile container carries the site key from the environment', () => {
  const html = readDist('index.html');
  assertHas(html, /data-turnstile[^>]*data-sitekey="1x00000000000000000000AA"/);
});

test('turnstile script is not loaded eagerly', () => {
  const html = readDist('index.html');
  assertLacks(html, /<script[^>]*src="https:\/\/challenges\.cloudflare\.com/);
});

test('privacy page states controller, processors, retention and rights', () => {
  const html = readDist('privacy/index.html');
  const required = [
    'Riccardo Zuliani',
    'info@riccardozuliani.com',
    'Cloudflare',
    'BottleCRM',
    'Hostinger',
    '30 days',
    '24 months',
    '90 more days',
    'Article 6(1)(b)',
    'Article 6(1)(f)',
    'https://www.cloudflare.com/turnstile-privacy-policy/',
    'Garante',
  ];
  for (const text of required) assert.ok(html.includes(text), `missing: ${text}`);
  assertLacks(html, /name="robots"/);
});

test('privacy page does not overclaim about IP addresses', () => {
  const html = readDist('privacy/index.html');
  assertHas(html, /IP address is not stored[^<]*held in memory/);
  assertHas(html, /processes your data, including your IP address/);
});

test('result pages are noindex and lead back to the contact section', () => {
  for (const page of ['contact/sent/index.html', 'contact/error/index.html']) {
    const html = readDist(page);
    assertHas(html, /<meta name="robots" content="noindex"/, `noindex on ${page}`);
    assertHas(html, /href="\/#contact"/, `link to /#contact on ${page}`);
  }
  assertHas(readDist('contact/error/index.html'), /href="mailto:info@riccardozuliani.com"/);
});

test('privacy page links back to the home page sections and is linked from the footer', () => {
  assertHas(readDist('privacy/index.html'), /href="\/#about"/);
  assertHas(readDist('index.html'), /<footer[\s\S]*href="\/privacy\/"/);
});
