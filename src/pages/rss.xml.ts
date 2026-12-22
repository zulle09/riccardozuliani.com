import rss from '@astrojs/rss';
import type { APIContext } from 'astro';
import { getPosts } from '../data/blog';
import { profile } from '../data/profile';

export async function GET(context: APIContext) {
  const posts = await getPosts();
  return rss({
    title: `${profile.name} — Blog`,
    description: 'Notes on AI, LLM agents and software by Riccardo Zuliani.',
    site: context.site!,
    items: posts.map((post) => ({
      title: post.data.title,
      description: post.data.description,
      pubDate: post.data.pubDate,
      link: `/blog/${post.id}/`,
      categories: post.data.tags,
    })),
    customData: '<language>en</language>',
  });
}
