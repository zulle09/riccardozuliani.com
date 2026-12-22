// @ts-check
import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';

export default defineConfig({
  site: 'https://riccardozuliani.com',
  integrations: [sitemap()],
  markdown: {
    // Both palettes are emitted as CSS variables; the blog's prose styles pick one from data-theme.
    shikiConfig: {
      themes: { light: 'github-light-default', dark: 'github-dark-default' },
      defaultColor: false,
    },
  },
});
