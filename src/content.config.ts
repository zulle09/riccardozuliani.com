import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

// Blog posts: one Markdown file per post in src/content/blog/. The file name is the URL slug.
// Files starting with "_" (like _template.md) are ignored.
const blog = defineCollection({
  loader: glob({ base: './src/content/blog', pattern: '**/[^_]*.{md,mdx}' }),
  schema: z.object({
    title: z.string(),
    description: z.string().max(200),
    pubDate: z.coerce.date(),
    updatedDate: z.coerce.date().optional(),
    lang: z.enum(['en', 'it']).default('en'),
    tags: z.array(z.string()).default([]),
    draft: z.boolean().default(false),
    linkedinUrl: z.url().optional(),
  }),
});

export const collections = { blog };
