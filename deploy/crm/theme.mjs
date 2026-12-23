// Starts BottleCRM's web app with the website's look and in Italian. theme.html, with the logo in
// it, and the address of the Italian script are added to the head of every page. BottleCRM serves
// only the files it was built with, so the head goes into its page template, which is a string in
// one of its server files, and the script is answered here, before BottleCRM sees the request.
// If an update moves the template, the CRM starts with its own look and in English. quotes.mjs then
// adds the quote pages, with the same look.
import { createHash } from 'node:crypto';
import { readdir, readFile, writeFile } from 'node:fs/promises';
import { Server } from 'node:http';
import { runInThisContext } from 'node:vm';
import { gzipSync } from 'node:zlib';
import { addQuotes } from './quotes.mjs';

const build = '/app/build';
const start = '<!-- theme.html -->';
const end = '<!-- /theme.html -->';
// The end of the head in the page template. The same file can hold other templates.
const head = /<\/head>(?=.{0,99}data-sveltekit-preload-data)/s;
let added = ''; // To the head of every page.

async function addToHead(html) {
  // Written so that it is the same text in any kind of JavaScript string.
  const escaped = (start + html + end).replace(
    /["'`$\\\n\r]/g,
    (c) => `\\x${c.charCodeAt(0).toString(16).padStart(2, '0')}`,
  );
  let found = false;
  for (const name of await readdir(`${build}/server`, { recursive: true })) {
    if (!name.endsWith('.js')) continue;
    const file = `${build}/server/${name}`;
    const code = await readFile(file, 'utf8');
    if (!head.test(code)) continue;
    found = true;
    // After a restart of the container the previous copy is still there.
    const clean = code.replace(new RegExp(`${start}.*?${end}`, 'g'), '');
    await writeFile(file, clean.replace(head, () => `${escaped}</head>`));
  }
  if (!found) throw new Error('page template not found');
}

/** The tag that loads the Italian script. */
async function serveItalian() {
  const dictionary = JSON.stringify(JSON.parse(await readFile('/italian.json', 'utf8')));
  const script = (await readFile('/italian.js', 'utf8')).replace('{{dictionary}}', () => dictionary);
  runInThisContext(script); // For the dates and amounts in the pages the server prepares.
  const address = `/italian-${createHash('sha256').update(script).digest('hex').slice(0, 16)}.js`;
  const body = gzipSync(script);
  const { emit } = Server.prototype;
  Server.prototype.emit = function (event, request, response) {
    if (event !== 'request' || request.url !== address) return emit.apply(this, arguments);
    response.writeHead(200, {
      'Content-Type': 'text/javascript; charset=utf-8',
      'Content-Encoding': 'gzip',
      'Content-Length': body.length,
      'Cache-Control': 'private, max-age=31536000, immutable', // Another text, another address.
    });
    response.end(request.method === 'HEAD' ? undefined : body);
    return true;
  };
  return `<script src="${address}"></script>`;
}

try {
  const logo = `data:image/svg+xml;base64,${await readFile('/logo.svg', 'base64')}`;
  const theme = (await readFile('/theme.html', 'utf8')).replaceAll('{{logo}}', logo);
  const italian = await serveItalian().catch((error) => {
    console.error('italian: not added:', error.message);
    return '';
  });
  added = italian + theme;
  await addToHead(added);
} catch (error) {
  console.error('theme: not added:', error.message);
}

const { server } = await import(`${build}/index.js`);
addQuotes(server, added);
