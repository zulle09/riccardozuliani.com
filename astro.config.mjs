// @ts-check
import { defineConfig, envField } from 'astro/config';
import sitemap from '@astrojs/sitemap';
import { loadEnv } from 'vite';

// The contact form needs the intake service in deploy/contact-intake, which only runs on the
// home server. A build without a Turnstile site key leaves out the form and its three pages.
const { PUBLIC_TURNSTILE_SITE_KEY } = loadEnv(process.env.NODE_ENV ?? '', process.cwd(), 'PUBLIC_');

// Pages rendered with Base's `noindex` prop; keep them out of the sitemap too.
const noindexPaths = ['/contact/sent/', '/contact/error/'];

/** @type {import('astro').AstroIntegration} */
const contactFormPages = {
  name: 'contact-form-pages',
  hooks: {
    'astro:config:setup': ({ injectRoute }) => {
      if (!PUBLIC_TURNSTILE_SITE_KEY) return;
      injectRoute({ pattern: '/privacy', entrypoint: './src/contact-pages/privacy.astro' });
      injectRoute({ pattern: '/contact/sent', entrypoint: './src/contact-pages/sent.astro' });
      injectRoute({ pattern: '/contact/error', entrypoint: './src/contact-pages/error.astro' });
    },
  },
};

export default defineConfig({
  site: 'https://riccardozuliani.com',
  integrations: [
    contactFormPages,
    sitemap({ filter: (page) => !noindexPaths.some((path) => page.endsWith(path)) }),
  ],
  env: {
    schema: {
      PUBLIC_TURNSTILE_SITE_KEY: envField.string({ context: 'client', access: 'public', optional: true }),
    },
  },
  markdown: {
    // Both palettes are emitted as CSS variables; the blog's prose styles pick one from data-theme.
    shikiConfig: {
      themes: { light: 'github-light-default', dark: 'github-dark-default' },
      defaultColor: false,
    },
  },
});
