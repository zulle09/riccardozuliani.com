# Static site + Caddy in one image. Build context is the repository root.
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Public key. Without it the site is built without the contact form (astro.config.mjs).
ARG PUBLIC_TURNSTILE_SITE_KEY
RUN npm run build

FROM caddy:2-alpine
COPY deploy/caddy /etc/caddy
COPY --from=build /app/dist /srv
RUN caddy validate --config /etc/caddy/Caddyfile
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --start-interval=1s \
  CMD wget -q --spider http://localhost/ || exit 1
