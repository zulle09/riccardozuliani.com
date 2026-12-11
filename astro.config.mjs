// @ts-check
import { defineConfig, envField } from 'astro/config';

export default defineConfig({
  site: 'https://riccardozuliani.com',
  env: {
    schema: {
      PUBLIC_TURNSTILE_SITE_KEY: envField.string({ context: 'client', access: 'public' }),
    },
  },
});
