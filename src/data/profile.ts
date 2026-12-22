import type { ImageMetadata } from 'astro';

export interface NavItem {
  label: string;
  href: string;
}

export interface SocialLink {
  label: string;
  href: string;
  icon: 'github' | 'linkedin' | 'mail';
}

export interface Highlight {
  label: string;
  text: string;
}

export interface Service {
  title: string;
  description: string;
  /** Work already on this page that backs the service; `href` is the id of its entry. */
  example: { label: string; href: string };
}

export interface ExperienceEntry {
  /** Anchor for links from the Services section. */
  id?: string;
  role: string;
  organization: string;
  location: string;
  start: { iso: string; label: string };
  end?: { iso: string; label: string };
  highlights: Highlight[];
  tags: string[];
}

export interface ProjectLink {
  label: string;
  href: string;
  kind: 'code' | 'paper';
}

export interface Project {
  /** Anchor for links from the Services section. */
  id?: string;
  title: string;
  kicker: string;
  description: string;
  tags: string[];
  links: ProjectLink[];
  glyph: 'graph' | 'cube' | 'chat' | 'wave';
}

export interface Pin {
  number: number;
  name: string;
  description: string;
}

export interface EducationEntry {
  degree: string;
  field: string;
  institution: string;
  location: string;
  start: { iso: string; label: string };
  end: { iso: string; label: string };
  thesis: string;
  courses: string[];
}

export interface SkillGroup {
  title: string;
  items: string[];
}

export interface ContactTopic {
  value: 'project' | 'job' | 'other';
  label: string;
}

export interface PolicySection {
  heading: string;
  paragraphs: string[];
  link?: { label: string; href: string };
}

export interface Partner {
  name: string;
  role: string;
  location: string;
  project: string;
  projectDescription: string;
  image?: ImageMetadata;
  imageAlt?: string;
  link: { label: string; href: string };
}

export const profile = {
  name: 'Riccardo Zuliani',
  role: 'Software Development and AI Solutions',
  email: 'info@riccardozuliani.com',
  activity: 'Software development & AI solutions',
  description:
    'Portfolio of Riccardo Zuliani: software development and AI solutions, from deep learning, time-series anomaly detection and computer vision to LLM-based agents and deployed web and mobile apps.',
  tagline:
    'I take data-driven solutions from prototype to production: data pipelines, model training, LLM-based agents and RAG assistants, and deployed web and mobile applications.',
  summary: [
    'Machine Learning Engineer and software developer with an MSc in Computer Science and nearly two years of industry experience building AI for industrial settings, from anomaly detection on high-frequency Formula 1 engine telemetry to an Ignition SCADA system feeding ML pipelines. Proficient in Python and PyTorch, with hands-on experience building RAG systems and LLM agents and a research background in active learning and computer vision.',
    'Now a freelancer delivering custom software and AI solutions end to end.',
  ],
  facts: [
    { label: 'Focus', value: 'Deep learning, time-series anomaly detection, computer vision, LLM agents' },
    { label: 'Current role', value: 'Freelance Software & AI Engineer, The Italian Elixir & Training Hub' },
    { label: 'Education', value: 'MSc Computer Science, Ca’ Foscari University of Venice' },
  ],
  portraitAlt: 'Portrait of Riccardo Zuliani in a blue suit and a navy patterned tie',
} as const;

// The hero's pin diagram, numbered like a DIP package: 1-5 down the left side, 6-10 up the right.
export const pinout: { inputs: Pin[]; outputs: Pin[] } = {
  inputs: [
    { number: 1, name: 'DATA', description: 'Sensor streams, time series and datasets' },
    { number: 2, name: 'DOCS', description: 'Manuals, technical sheets and recipes' },
    { number: 3, name: 'RULES', description: 'Business workflows and requirements' },
    { number: 4, name: 'IMAGES', description: 'Photos and video for computer vision' },
    { number: 5, name: 'GND', description: 'Based in Italy' },
  ],
  outputs: [
    { number: 10, name: 'VCC', description: 'Runs on espresso' },
    { number: 9, name: 'MODELS', description: 'Anomaly detection and vision models' },
    { number: 8, name: 'AGENTS', description: 'LLM agents and RAG assistants' },
    { number: 7, name: 'APPS', description: 'Web, PWA and iOS/Android apps' },
    { number: 6, name: 'DASH', description: 'Dashboards for data and SCADA' },
  ],
};

export const applications: string[] = [
  'Motorsport engine telemetry',
  'Industrial SCADA and PLC data',
  'Hospitality operations',
  'Coaching and fitness SaaS',
  'Food e-commerce',
];

export const services: { intro: string; items: Service[]; option: Service & { note: string } } = {
  intro: 'What I can build for you. Each service points to work I have already done.',
  items: [
    {
      title: 'Web and mobile apps',
      description:
        'Custom web apps that also run as iOS and Android apps, with subscriptions, secure sign-in and offline use where the work needs them.',
      example: { label: 'Training Hub', href: '#freelance' },
    },
    {
      title: 'Automation and internal tools',
      description:
        'Quotes, bookings and daily operations in tools your staff can use, connected to the systems you already have.',
      example: { label: 'The Italian Elixir', href: '#freelance' },
    },
    {
      title: 'Industrial data and anomaly detection',
      description:
        'Data collection from machines and sensors, models that flag unusual behaviour, and dashboards that make the results readable.',
      example: { label: 'NAIS Engineering', href: '#nais' },
    },
  ],
  option: {
    note: 'Optional, at additional cost',
    title: 'AI assistant for your documents',
    description:
      'An assistant that answers from your manuals, technical sheets and catalogues. It can be added to any of the services above.',
    example: { label: 'Molino Bertolo', href: '#molino-bertolo' },
  },
};

export const navItems: NavItem[] = [
  { label: 'Services', href: '#services' },
  { label: 'About', href: '#about' },
  { label: 'Experience', href: '#experience' },
  { label: 'Projects', href: '#projects' },
  { label: 'Education', href: '#education' },
  { label: 'Skills', href: '#skills' },
  { label: 'Partners', href: '#partners' },
  { label: 'Contact', href: '#contact' },
  { label: 'Blog', href: '/blog/' },
];

export function sectionNumber(id: string): number {
  const position = navItems.findIndex((item) => item.href === `#${id}`);
  if (position === -1) throw new Error(`No navItems entry for section #${id}`);
  return position + 1;
}

export const socials: SocialLink[] = [
  { label: 'GitHub', href: 'https://github.com/zulle09', icon: 'github' },
  { label: 'LinkedIn', href: 'https://www.linkedin.com/in/riccardo-zuliani/', icon: 'linkedin' },
  { label: 'Email', href: `mailto:${profile.email}`, icon: 'mail' },
];

export const cv = {
  label: 'Download CV',
  href: '/Riccardo_Zuliani_CV.pdf',
} as const;

export const presentation = {
  label: 'View presentation',
  href: '/Riccardo_Zuliani_Presentation.pdf',
} as const;

// Field names, topics and limits are the contract with deploy/contact-intake/server.mjs, which
// answers /webhook/contact; change them only together with it.
const contactTopics: ContactTopic[] = [
  { value: 'project', label: 'New project' },
  { value: 'job', label: 'Job opportunity' },
  { value: 'other', label: 'Other' },
];

export const contactForm = {
  heading: 'Request form',
  action: '/webhook/contact',
  topics: contactTopics,
  limits: { name: 200, company: 200, message: 5000 },
  fields: {
    name: 'Name',
    email: 'Email',
    company: 'Company',
    optional: 'Optional',
    topic: 'Topic',
    message: 'Message',
    honeypot: 'Leave this field empty',
  },
  submitLabel: 'Send request',
  privacyNote: 'Your details are used only to answer this request.',
  privacyLink: 'Privacy notice',
  privacyHref: '/privacy/',
  sending: 'Sending your request…',
  sent: 'Request sent. I will reply by email.',
  verify: 'Please complete the check above, then send your request again.',
  error: 'The request could not be sent. Please email me instead at',
} as const;

export const contactResult = {
  sent: {
    label: 'Request status',
    title: 'Request sent',
    body: 'Thank you. Your request has arrived, and I will reply by email.',
  },
  error: {
    label: 'Request status',
    title: 'Request not sent',
    body: 'Something went wrong and your request did not arrive. Please email me instead at',
  },
  back: 'Back to the contact section',
  backHref: '/#contact',
} as const;

export const notFound = {
  label: 'Error 404',
  title: 'Page not found',
  body: 'The address may be wrong, or the page may have moved.',
  links: [
    { label: 'Go to the home page', href: '/' },
    { label: 'Read the blog', href: '/blog/' },
  ],
} as const;

const privacySections: PolicySection[] = [
  {
    heading: 'Who is responsible',
    paragraphs: [
      `The data controller is ${profile.name} (“I” below), reachable at ${profile.email}.`,
    ],
  },
  {
    heading: 'What is collected',
    paragraphs: [
      'The contact form collects your name, your email address, the company you optionally give, the topic you choose and your message. Everything except the company is needed to answer you: without it the form cannot be sent.',
      'Your IP address is not stored, neither with your request nor in the server’s logs. It is held in memory for a short time to limit repeated requests. The site sets no cookies of its own, and your choice of light or dark theme is kept only in your own browser’s local storage.',
    ],
  },
  {
    heading: 'Why, and on what basis',
    paragraphs: [
      'Your details are used only to read and answer your request, never for marketing. For a project or a job the legal basis is Article 6(1)(b) GDPR: steps taken at your request before a possible contract. For any other message it is Article 6(1)(f): my legitimate interest in answering the people who write to me.',
      'The form is also protected from spam and abuse, with Turnstile and a limit on repeated requests. The legal basis is Article 6(1)(f): my legitimate interest in keeping the form usable.',
    ],
  },
  {
    heading: 'Where it is kept',
    paragraphs: ['Requests are stored in a CRM (BottleCRM) on a server I run myself, in Italy.'],
  },
  {
    heading: 'Who else handles it',
    paragraphs: [
      'Cloudflare carries all traffic to this site and runs Turnstile, the check that the form was sent by a person; it processes your data, including your IP address, in transit to do so. Cloudflare is a US company: for data that leaves the European Economic Area it relies on the EU–US Data Privacy Framework and on the European Commission’s standard contractual clauses.',
      'Cloudflare also uses what Turnstile reads from your browser (your IP address, technical details of the connection and the browser’s name and version) to get better at telling people from bots. For that purpose it is a data controller of its own.',
      'Hostinger provides the email service that tells me about your request and that I use to reply to you.',
      'Backups are encrypted before they leave my server and are stored with Cloudflare in the European Union. Cloudflare does not have the key to read them.',
    ],
    link: {
      label: 'Cloudflare’s Turnstile privacy addendum',
      href: 'https://www.cloudflare.com/turnstile-privacy-policy/',
    },
  },
  {
    heading: 'How long it is kept',
    paragraphs: [
      'Requests that could not be verified as sent by a person are deleted after 30 days, unless I have started working on them or they came from an address that had already written to me: those are kept with that address’s other requests. All other requests are deleted 24 months after they were last updated. Encrypted backups can hold a deleted request for up to 90 more days.',
      'If a request leads to a working relationship, your contact details are kept for as long as it lasts and as the law then requires.',
    ],
  },
  {
    heading: 'Your rights',
    paragraphs: [
      `You can ask to access, correct or erase your data, to restrict or object to its processing, or to receive it in a portable format, by writing to ${profile.email}.`,
      'You can also lodge a complaint with the Italian data protection authority, the Garante per la protezione dei dati personali (garanteprivacy.it).',
    ],
  },
];

export const privacyPolicy = {
  label: 'Legal information',
  title: 'Privacy notice',
  description: `How ${profile.name} handles the details sent through the contact form on this site.`,
  intro: 'This notice explains what happens to the details you send through the contact form on this site.',
  updated: { iso: '2026-12-22', label: '22 December 2026' },
  updatedLabel: 'Last updated',
  sections: privacySections,
} as const;

export const experience: ExperienceEntry[] = [
  {
    id: 'freelance',
    role: 'Freelance Software & AI Engineer',
    organization: 'The Italian Elixir (THIE) & Training Hub',
    location: 'Remote',
    start: { iso: '2026-09', label: 'Sep 2026' },
    highlights: [
      {
        label: 'THIE Business Engines',
        text: 'Designed and built a suite of independent, test-driven TypeScript services for a hospitality business: quoting, booking operations, ads management, reviews and property library.',
      },
      {
        label: 'THIE Architecture',
        text: 'Defined domain boundaries, idempotent commands and optimistic concurrency, with provider-neutral adapters over Google Sheets, Apps Script and Wix.',
      },
      {
        label: 'THIE Operator Console',
        text: 'Delivered an internal console for staff to calculate and revise quotes, developed locally and published only after visual approval.',
      },
      {
        label: 'Training Hub',
        text: 'Built a coaching SaaS for strength coaches and athletes with Flask, PostgreSQL and htmx, shipped as a PWA and Capacitor iOS/Android app with offline logging, Stripe subscriptions, two-factor authentication, GDPR consent and an opt-in AI assistant.',
      },
    ],
    tags: ['TypeScript', 'Flask', 'PostgreSQL', 'htmx', 'PWA', 'Capacitor', 'Stripe'],
  },
  {
    id: 'nais',
    role: 'Machine Learning Engineer & Researcher',
    organization: 'NAIS Engineering Srl',
    location: 'Bologna, Italy',
    start: { iso: '2024-10', label: 'Oct 2024' },
    end: { iso: '2026-06', label: 'Jun 2026' },
    highlights: [
      {
        label: 'Data Analysis',
        text: 'Developed multiple web applications with Dash Plotly to visualize project results and analyses.',
      },
      {
        label: 'Data Engineering',
        text: 'Built multiple aggregated datasets on Formula 1 engines at different levels of depth, with one record sampled every 0.005 seconds (200 Hz).',
      },
      {
        label: 'Neural Network Modeling',
        text: 'Developed and evaluated different anomaly detection models on time-series datasets.',
      },
      {
        label: 'SCADA Dashboard Development',
        text: 'Developed a SCADA dashboard from scratch using Ignition Perspective to automate PLC data collection, enabling downstream ML model development and anomaly detection pipelines.',
      },
    ],
    tags: ['Anomaly detection', 'Time-series', 'Dash Plotly', 'Ignition Perspective'],
  },
  {
    role: 'Probability and Statistics Tutor',
    organization: 'Ca’ Foscari University of Venice',
    location: 'Venice, Italy',
    start: { iso: '2023-11', label: 'Nov 2023' },
    end: { iso: '2024-01', label: 'Jan 2024' },
    highlights: [
      {
        label: 'Tutorials',
        text: 'Delivered 10 classes and assisted 30 students with probability and statistics problems, by hand and in R, including one-on-one support.',
      },
    ],
    tags: ['Probability', 'Statistics', 'R'],
  },
];

export const projects: Project[] = [
  {
    title: 'Active Learning with Dynamical System',
    kicker: 'Master’s thesis',
    description:
      'A novel Active Learning methodology that uses the Graph Transduction Algorithm to select the most difficult samples from a subset and add them to the known set.',
    tags: ['Active learning', 'Graph transduction', 'Dynamical systems'],
    links: [
      { label: 'Code', href: 'https://github.com/zulle09/ALGTG', kind: 'code' },
      {
        label: 'Graph Transduction',
        href: 'https://ieeexplore.ieee.org/abstract/document/6797349',
        kind: 'paper',
      },
    ],
    glyph: 'graph',
  },
  {
    id: 'molino-bertolo',
    title: 'Molino Bertolo: Website, Shop and AI Assistant',
    kicker: 'Full-stack · RAG agent',
    description:
      'A Next.js 16 and PostgreSQL storefront (235 static pages, admin dashboard, cart) with a ReAct RAG agent over 307 technical sheets and recipes (Pinecone, OpenAI) that recommends products and adds them to the cart.',
    tags: ['Next.js', 'PostgreSQL', 'RAG', 'ReAct agent', 'Pinecone', 'OpenAI'],
    links: [],
    glyph: 'chat',
  },
  {
    title: 'Strudel Assistant',
    kicker: 'LLM agent',
    description:
      'A documentation assistant for the Strudel live-coding language: hybrid BM25 and Pinecone retrieval, a ReAct agent that validates patterns in a Node sandbox, and melody transcription from humming with librosa.',
    tags: ['Hybrid retrieval', 'Pinecone', 'ReAct agent', 'librosa'],
    links: [],
    glyph: 'wave',
  },
  {
    title: 'Silhouette-Based Space Carving',
    kicker: 'Computer vision',
    description:
      'Reconstructs the 3D shape of an object by capturing it from multiple angles during rotation and progressively removing empty space based on its silhouettes.',
    tags: ['3D reconstruction', 'Computer vision'],
    links: [
      { label: 'Code', href: 'https://github.com/zulle09/Silhouette_Based_Space_Carving', kind: 'code' },
    ],
    glyph: 'cube',
  },
];

export const education: EducationEntry[] = [
  {
    degree: 'Master of Science in Computer Science',
    field: 'Data management and analysis',
    institution: 'Ca’ Foscari University of Venice',
    location: 'Italy',
    start: { iso: '2022-01', label: 'Jan 2022' },
    end: { iso: '2024-07', label: 'Jul 2024' },
    thesis: 'Active Learning with Dynamical System',
    courses: ['Artificial Intelligence', '3D Geometric Computer Vision', 'Statistical Inference'],
  },
  {
    degree: 'Bachelor of Science in Computer Science',
    field: 'Data Science',
    institution: 'Ca’ Foscari University of Venice',
    location: 'Italy',
    start: { iso: '2019-09', label: 'Sep 2019' },
    end: { iso: '2021-10', label: 'Oct 2021' },
    thesis: 'Dash AutoML Benchmark',
    courses: ['Algorithms and data structures', 'Databases', 'Data Analysis', 'Predictive Analytics'],
  },
];

export const skillGroups: SkillGroup[] = [
  { title: 'Programming languages', items: ['Python', 'TypeScript', 'SQL', 'C++', 'R'] },
  {
    title: 'LLM & agents',
    items: [
      'RAG',
      'ReAct agents',
      'Hybrid retrieval (BM25 + vector search)',
      'Pinecone',
      'OpenAI API',
      'LangChain',
      'LangGraph',
    ],
  },
  {
    title: 'Frameworks & libraries',
    items: [
      'PyTorch',
      'OpenCV',
      'Scikit-learn',
      'Hugging Face',
      'Pandas',
      'NumPy',
      'Matplotlib',
      'Seaborn',
      'Dash Plotly',
      'Flask',
      'FastAPI',
      'Next.js',
      'htmx',
    ],
  },
  {
    title: 'Technologies',
    items: [
      'Deep Learning',
      'Machine Learning',
      'Computer Vision',
      'PostgreSQL',
      'Git',
      'Linux',
      'Docker',
      'AWS',
      'Ignition',
    ],
  },
  {
    title: 'Spoken languages',
    items: ['Italian (native)', 'English (B2+, upper-intermediate)'],
  },
];

export const partners: Partner[] = [
  {
    name: 'Davide Cecchel',
    role: 'Natural bodybuilding coach & personal trainer',
    location: 'Treviso, Italy',
    project: 'Training Hub',
    projectDescription: 'Coaching SaaS for strength coaches and athletes.',
    link: { label: 'Instagram @dcshapemastery', href: 'https://www.instagram.com/dcshapemastery/' },
  },
  {
    name: 'Enton Qesari',
    role: 'Private chef & founder, The Italian Elixir',
    location: 'Treviso, Italy',
    project: 'THIE platform',
    projectDescription: 'Quoting, bookings and operations for a culinary hospitality business.',
    link: { label: 'theitalianelixir.com', href: 'https://www.theitalianelixir.com/' },
  },
];
