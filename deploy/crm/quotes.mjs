// Puts Riccardo's quote pages in BottleCRM's web app, at /preventivi, in place of its Estimates,
// and next to its invoices, at /fatture, the electronic ones.
//
// crm-backend makes the pages (documents/), and only the web app can be reached from outside. So
// this passes the requests on, as BottleCRM's own server does for its pages: the session stays in
// a cookie that no script can read, and the backend gets it as a bearer token.
import { request as send } from 'node:http';

const backend = process.env.PUBLIC_DJANGO_API_URL;
const ours = /^\/(preventivi|fatture)(\/[a-z0-9-]+)*$/;
const session = /^(jwt_access|jwt_refresh|org)=/;

const cookie = (all, name) =>
  all?.split('; ').find((one) => one.startsWith(`${name}=`))?.slice(name.length + 1);

/** The visitor's token, and the cookies that go with it if it had expired and was renewed. */
async function signIn(request, port) {
  // Every page of BottleCRM renews the session first. This one then only redirects, or it shows
  // the sign-in form to a visitor without a session.
  const answer = await fetch(`http://127.0.0.1:${port}/login`, {
    headers: {
      cookie: request.headers.cookie ?? '',
      'x-forwarded-for': request.headers['x-forwarded-for'] ?? '127.0.0.1',
    },
    redirect: 'manual',
  });
  await answer.body?.cancel();
  if (answer.status === 200) return {};
  const renewed = answer.headers.getSetCookie().filter((one) => session.test(one));
  const token = cookie(renewed.map((one) => one.split(';')[0]).join('; '), 'jwt_access');
  return { token: token || cookie(request.headers.cookie, 'jwt_access'), renewed };
}

async function pass(request, response, path, port, head) {
  if (!['GET', 'HEAD', 'POST'].includes(request.method)) return response.writeHead(405).end();
  // Read whole, so that crm-backend always gets its exact length and can't take a part of it for
  // another request.
  const form = [];
  let size = 0;
  if (request.method === 'POST') {
    for await (const chunk of request) {
      size += chunk.length;
      if (size > 1e6) return response.writeHead(413, { connection: 'close' }).end();
      form.push(chunk);
    }
  }

  const { token, renewed } = await signIn(request, port);
  if (!token) return response.writeHead(303, { location: '/login' }).end();

  const headers = { authorization: `Bearer ${token}`, 'content-length': size };
  // Django checks that a form comes from the CRM's own pages.
  const csrf = cookie(request.headers.cookie, 'csrftoken');
  if (csrf) headers.cookie = `csrftoken=${csrf}`;
  for (const name of ['origin', 'referer', 'content-type']) {
    if (request.headers[name]) headers[name] = request.headers[name];
  }
  const answer = await new Promise((resolve, reject) => {
    // agent: false gives each request its own connection, so that answers can't mix.
    send(backend + path, { method: request.method, headers, agent: false }, resolve)
      .on('error', reject)
      .end(Buffer.concat(form));
  });
  const chunks = [];
  for await (const chunk of answer) chunks.push(chunk);
  let body = Buffer.concat(chunks);
  const type = answer.headers['content-type'] ?? '';
  if (type.startsWith('text/html')) {
    body = Buffer.from(body.toString().replace('<!-- head -->', () => head));
  }

  response.statusCode = answer.statusCode;
  response.setHeader('cache-control', 'no-store');
  response.setHeader('x-content-type-options', 'nosniff');
  response.setHeader('set-cookie', [...renewed, ...(answer.headers['set-cookie'] ?? [])]);
  for (const name of ['content-type', 'content-disposition', 'location']) {
    if (answer.headers[name]) response.setHeader(name, answer.headers[name]);
  }
  response.end(body);
}

/** `head` is what theme.mjs adds to every page: the look, and amounts typed the Italian way. */
export function addQuotes(server, head) {
  const [app] = server.listeners('request');
  server.off('request', app);
  server.on('request', (request, response) => {
    const path = request.url.split('?')[0];
    if (ours.test(path)) {
      pass(request, response, path, server.address().port, head).catch((error) => {
        console.error('quotes:', error.message);
        if (!response.headersSent) response.writeHead(502);
        response.end();
      });
    } else if (/^\/invoices\/estimates(\/new)?\/__data\.json$/.test(path)) {
      // What BottleCRM's pages ask for before they show another one.
      response.setHeader('content-type', 'application/json');
      response.end(JSON.stringify({ type: 'redirect', location: '/preventivi' }));
    } else if (/^\/invoices\/estimates(\/|$)/.test(path)) {
      response.writeHead(303, { location: '/preventivi' }).end();
    } else {
      app(request, response);
    }
  });
}
