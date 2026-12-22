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
  app_title: 'Article editor',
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
    image_creation: { methods: ['screenshot'] },
  },
  slug: { encoding: 'ascii', clean_accents: true },
  // An empty optional date or link would fail the Astro build, so leave the property out.
  output: { omit_empty_optional_fields: true },
  editor: { assistant: false },
  collections: [
    {
      name: 'blog',
      label: 'Articles',
      label_singular: 'Article',
      icon: 'article',
      folder: 'src/content/blog',
      slug: { template: '{{title}}', editable: ['create'], hint: 'The last part of the address: /blog/…/' },
      preview_path: 'blog/{{slug}}/',
      summary: "{{title}}{{draft | ternary(' (draft)', '')}}",
      sortable_fields: { fields: ['pubDate', 'title'], default: { field: 'pubDate', direction: 'descending' } },
      view_filters: [
        { label: 'Drafts', field: 'draft', pattern: true },
        { label: 'Published', field: 'draft', pattern: false },
      ],
      fields: [
        { name: 'title', label: 'Title', widget: 'string' },
        {
          name: 'description',
          label: 'Description',
          widget: 'text',
          maxlength: 200,
          hint: 'One or two sentences, shown in the list, on Google and in the LinkedIn preview.',
        },
        {
          name: 'draft',
          label: 'Draft',
          widget: 'boolean',
          default: true,
          preview: false,
          hint: 'While this is on, the article is not on the site, but anyone can read it on GitHub, because the repository is public. Turn it off and save to publish.',
        },
        {
          name: 'body',
          label: 'Text',
          widget: 'markdown',
          hint: 'The invitation to contact you is added at the end automatically.',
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
        { name: 'tags', label: 'Tags', widget: 'list', required: false, preview: false },
        {
          name: 'lang',
          label: 'Language',
          widget: 'select',
          options: [
            { label: 'English', value: 'en' },
            { label: 'Italian', value: 'it' },
          ],
          default: 'en',
          preview: false,
        },
        { name: 'pubDate', label: 'Date', widget: 'datetime', ...date, default: '{{now}}' },
        { name: 'updatedDate', label: 'Updated on', widget: 'datetime', ...date, required: false },
        {
          name: 'linkedinUrl',
          label: 'LinkedIn post',
          widget: 'string',
          type: 'url',
          required: false,
          preview: false,
          hint: 'If set, the article ends with a “Discuss on LinkedIn” link.',
        },
      ],
    },
  ],
};
