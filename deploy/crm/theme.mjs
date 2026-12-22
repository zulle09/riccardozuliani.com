// Starts BottleCRM's web app with theme.html, and the website's logo in it, added to the head
// of every page. BottleCRM serves only the files it was built with, so the theme goes into its
// page template, which is a string in one of its server files. If an update moves the template,
// the CRM starts with its own look.
import { readdir, readFile, writeFile } from 'node:fs/promises';

const build = '/app/build';
const start = '<!-- theme.html -->';
const end = '<!-- /theme.html -->';
// The end of the head in the page template. The same file can hold other templates.
const head = /<\/head>(?=.{0,99}data-sveltekit-preload-data)/s;

try {
  const logo = `data:image/svg+xml;base64,${await readFile('/logo.svg', 'base64')}`;
  const theme = await readFile('/theme.html', 'utf8');
  const html = start + theme.replaceAll('{{logo}}', logo) + end;
  // Written so that it is the same text in any kind of JavaScript string.
  const escaped = html.replace(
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
} catch (error) {
  console.error('theme: not added:', error.message);
}

await import(`${build}/index.js`);
