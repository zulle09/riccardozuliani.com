// Sveltia CMS configuration (https://sveltiacms.app/en/docs). The fields mirror the `blog`
// schema in src/content.config.ts: tests/editor-config.test.mjs fails if they drift apart.
const date = { type: 'date', format: 'YYYY-MM-DD', preview: false };

export const config = {
  load_config_file: false,
  backend: {
    name: 'github',
    repo: 'zulle09/riccardozuliani.com',
    branch: 'main',
    auth_methods: ['token'],
    commit_messages: {
      create: 'content: add article {{slug}}',
      update: 'content: update article {{slug}}',
      delete: 'content: delete article {{slug}}',
      uploadMedia: 'content: add image {{path}}',
      deleteMedia: 'content: delete image {{path}}',
    },
  },
  app_title: 'Redazione',
  site_url: 'https://riccardozuliani.com',
  media_folder: 'public/images/blog',
  public_folder: '/images/blog',
  media_libraries: {
    default: {
      config: {
        slugify_filename: true,
        transformations: { raster_image: { format: 'webp', quality: 85, width: 1600 } },
      },
    },
    // Outside services, blocked by the page's Content-Security-Policy anyway.
    stock_assets: { providers: [] },
    image_creation: { methods: ['camera', 'screenshot'] },
  },
  slug: { encoding: 'ascii', clean_accents: true },
  // An empty optional date or link would fail the Astro build, so leave the property out.
  output: { omit_empty_optional_fields: true },
  editor: { assistant: false },
  collections: [
    {
      name: 'blog',
      label: 'Articoli',
      label_singular: 'Articolo',
      icon: 'article',
      folder: 'src/content/blog',
      slug: { template: '{{title}}', editable: ['create'], hint: 'La parte finale dell’indirizzo: /blog/…/' },
      preview_path: 'blog/{{slug}}/',
      summary: "{{title}}{{draft | ternary(' (bozza)', '')}}",
      sortable_fields: { fields: ['pubDate', 'title'], default: { field: 'pubDate', direction: 'descending' } },
      view_filters: [
        { label: 'Bozze', field: 'draft', pattern: true },
        { label: 'Pubblicati', field: 'draft', pattern: false },
      ],
      fields: [
        { name: 'title', label: 'Titolo', widget: 'string' },
        {
          name: 'description',
          label: 'Descrizione',
          widget: 'text',
          maxlength: 200,
          hint: 'Una o due frasi: si vedono nell’elenco, su Google e nell’anteprima di LinkedIn.',
        },
        {
          name: 'draft',
          label: 'Bozza',
          widget: 'boolean',
          default: true,
          preview: false,
          hint: 'Attiva: l’articolo non esce sul sito, ma il testo è leggibile su GitHub, perché il repository è pubblico. Spegnila e salva per pubblicare.',
        },
        {
          name: 'body',
          label: 'Testo',
          widget: 'markdown',
          hint: 'L’invito a contattarti viene aggiunto da solo in fondo.',
          buttons: [
            'bold',
            'italic',
            'strikethrough',
            'code',
            'link',
            'heading-two',
            'heading-three',
            'quote',
            'bulleted-list',
            'numbered-list',
          ],
          editor_components: ['image', 'code-block', 'table'],
          linked_images: false,
          captioned_images: false,
        },
        { name: 'tags', label: 'Tag', widget: 'list', required: false, preview: false },
        {
          name: 'lang',
          label: 'Lingua',
          widget: 'select',
          options: [
            { label: 'Inglese', value: 'en' },
            { label: 'Italiano', value: 'it' },
          ],
          default: 'en',
          preview: false,
        },
        { name: 'pubDate', label: 'Data', widget: 'datetime', ...date, default: '{{now}}' },
        { name: 'updatedDate', label: 'Data di aggiornamento', widget: 'datetime', ...date, required: false },
        {
          name: 'linkedinUrl',
          label: 'Post LinkedIn',
          widget: 'string',
          type: 'url',
          required: false,
          preview: false,
          hint: 'Se c’è, in fondo all’articolo compare “Discuti su LinkedIn”.',
        },
      ],
    },
  ],
};
