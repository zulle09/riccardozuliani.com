// @ts-check
import { defineConfig, envField } from 'astro/config';
import sitemap from '@astrojs/sitemap';

// Pages rendered with Base's `noindex` prop; keep them out of the sitemap too.
const noindexPaths = ['/contact/sent/', '/contact/error/'];

export default defineConfig({
  site: 'https://riccardozuliani.com',
  integrations: [sitemap({ filter: (page) => !noindexPaths.some((path) => page.endsWith(path)) })],
  env: {
    schema: {
      PUBLIC_TURNSTILE_SITE_KEY: envField.string({ context: 'client', access: 'public' }),
    },
  },
});
