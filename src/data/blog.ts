import { getCollection, type CollectionEntry } from 'astro:content';

export type Post = CollectionEntry<'blog'>;

/** Published posts, newest first. Drafts show in `npm run dev` only. */
export async function getPosts(): Promise<Post[]> {
  const posts = await getCollection('blog', ({ data }) => import.meta.env.DEV || !data.draft);
  return posts.sort((a, b) => b.data.pubDate.valueOf() - a.data.pubDate.valueOf());
}

export function formatDate(date: Date, lang: 'it' | 'en'): string {
  return date.toLocaleDateString(lang === 'it' ? 'it-IT' : 'en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'Europe/Rome',
  });
}

/** Strings for the call to action at the end of each post, in the post's language. */
export const ctaCopy = {
  it: {
    label: 'Contatti',
    title: 'Vuoi portare qualcosa di simile nella tua azienda?',
    text: 'Sviluppo software e soluzioni AI su misura, dal prototipo alla produzione. Raccontami il tuo caso e ti rispondo personalmente.',
    mail: 'Scrivimi una mail',
    subject: 'Richiesta dopo l’articolo',
    contact: 'Usa il modulo di contatto',
    back: 'Tutti gli articoli',
    published: 'Pubblicato',
    updated: 'Aggiornato',
    linkedin: 'Discuti su LinkedIn',
  },
  en: {
    label: 'Contact',
    title: 'Want something like this in your company?',
    text: 'Custom software and AI solutions, from prototype to production. Tell me about your case and I will reply personally.',
    mail: 'Send me an email',
    subject: 'Enquiry after the article',
    contact: 'Use the contact form',
    back: 'All articles',
    published: 'Published',
    updated: 'Updated',
    linkedin: 'Discuss on LinkedIn',
  },
} as const;
