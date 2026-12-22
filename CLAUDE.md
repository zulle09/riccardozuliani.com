# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Riccardo Zuliani's personal portfolio: a static Astro 7 site (no UI framework, zero framework JS), one main page plus a blog under `/blog/` and, when the contact form is on, `/privacy/`, `/contact/sent/` and `/contact/error/`, served by GitHub Pages on the custom domain `https://riccardozuliani.com` (`zulle09.github.io` redirects there). Node >= 22.12.

## Commands

```bash
npm run dev      # dev server on :4321
npm run build    # static build into dist/
npm run preview  # serve the built dist/
npm test         # build, then node:test assertions on dist/ HTML (tests/)
```

- There is no lint or typecheck script. `npm test` builds and then runs `tests/build-output.test.mjs` with the built-in `node:test` (no test dependency); it checks the built HTML with regexes, so attribute order in markup matters to those tests. The build does not typecheck `.astro` frontmatter.
- Dependencies are deliberately minimal: `astro`, `@astrojs/rss`, `@astrojs/sitemap` and two `@fontsource-variable/*` font packages. No Tailwind, GSAP or icon packages; icons are inline SVG and motion is CSS plus one IntersectionObserver. Flag before adding anything.
- `.claude/launch.json` (config `portfolio-dev`, port 4321) is only the desktop app's preview launcher. It is untracked.

## Content: one source, mirrored from the CV

- All copy lives in `src/data/profile.ts` (profile, nav, socials, CV link, experience, projects, education, skills). Components only render it, so content changes go there.
- The CV's source of truth is outside this repo: `~/Github Project/New_CV_Zuliani_Riccardo/riccardo_zuliani_resume.tex`. Keep `profile.ts` in sync with it (wording is near-verbatim; project descriptions are trimmed to noun phrases).
- `public/Riccardo_Zuliani_CV.pdf` is published exactly as Riccardo supplies it, phone number included. That is his decision (2026-12-04); earlier versions were built from the `.tex` with the Mobile line stripped, so don't strip it again. The current file (2026-12-11) is a separate export, not built from the `.tex`. On 2026-12-11 `profile.ts` took its summary, job title and "LLM & agents" skills group, but the site deliberately says more than the PDF: four detailed freelance highlights, the thesis and Space Carving projects, the Molino Bertolo name (the PDF says "a flour mill"), and LangChain, LangGraph, FastAPI and AWS, which the PDF dropped. The `.tex` was not updated and now lags both. To publish a new build of the `.tex` instead:

  ```bash
  cd ~/"Github Project/New_CV_Zuliani_Riccardo" && tmp=$(mktemp -d) && cp riccardo_zuliani_resume.tex "$tmp/resume.tex" && (cd "$tmp" && pdflatex -interaction=nonstopmode resume.tex >/dev/null) && cp "$tmp/resume.pdf" ~/"Github Project/zulle09.github.io/public/Riccardo_Zuliani_CV.pdf" && rm -r "$tmp"
  ```
- The contact form (`ContactForm.astro`, copy in `contactForm` in `profile.ts`) is a plain `POST` to `/webhook/contact`, handled by an n8n workflow on the home server (not in this repo). Field names (`name`, `email`, `company`, `topic` = `project`/`job`/`other`, `message`, honeypot `website`), the limits (200/200/5000) and the `/webhook/contact` path are the contract with that workflow: change them only together with it. The `mailto:` link stays next to the form.
- With JS, `ContactForm.astro`'s script sends the form with `fetch` (`Accept: application/json`, success only on a JSON `{"ok":true}`), shows the pre-rendered `data-status` messages, and renders Cloudflare Turnstile. Turnstile is the site's only third-party script: it is injected only when the form comes within 400px of the viewport, renders with `appearance: 'interaction-only'`, and a submit waits at most 5 s for its token before sending without one (n8n then stores the request as unverified), except while Turnstile shows an unfinished interactive challenge, when it asks the visitor to finish it instead. Every request that went out resets the widget, because a token is single-use. Its public site key comes from the required `astro:env` variable `PUBLIC_TURNSTILE_SITE_KEY`: locally from the gitignored `.env` (Cloudflare's always-pass test key `1x00000000000000000000AA`), in CI from the repo variable `vars.PUBLIC_TURNSTILE_SITE_KEY`. The build fails without it, and a running dev server only picks up `.env` changes after a restart.
- Only link to public repos. `github.com/zulle09/{TrainingHub,AI-Bakery-Assistant,StrudelAssistant}` were private (404) on 2026-10-11, so those entries intentionally have no link; check with `curl -IL` first. The GitHub username is `zulle09` (renamed from `zuliani99`, whose profile URL now 404s).

## Design concept: an engineering datasheet

Since 2026-12-05 the page is styled as an engineering datasheet: a light "paper" default, black table rules, square corners, mono labels. The hero is the datasheet's front page and its signature is `Pinout.astro`, a DIP pin diagram with inputs on the left and outputs on the right. Each other section is wrapped in `Sheet.astro`, whose `label` prop is the datasheet term (Description, Revision history, Application examples, Qualification, Specifications, Field deployments, Support resources) while the `h2` stays the plain `navItems` label. Keep new UI inside this vocabulary rather than adding cards, pills or terminal effects. There is deliberately no made-up part number: an `RZ-09` part number (on a hero docline, the header, the chip, the figure caption, the footer and the og-image) was removed on 2026-12-05 because visitors could not tell what it meant. Don't reintroduce one.

## Edits that span several files

- `projects[].glyph` (union type in `profile.ts`) maps to an inline SVG branch in `Projects.astro`; a new glyph needs both.
- New section: add a `navItems` entry in `profile.ts` and wrap the component in `<Sheet id=... label=...>` with `id` equal to the entry's `href`. Section numbers (header nav, `Sheet` heading, the `3.1`-style project refs) all come from the `navItems` order via `sectionNumber()`, which throws at build time if the id has no entry.
- New standalone page (not a section): wrap it in `<DocPage label=... title=...>` (`DocPage.astro`: datasheet label, `h1`, and prose styles for the slotted content; it is not numbered and needs no `navItems` entry). Pass `noindex` to `Base` for pages search engines should skip (the contact result pages). Copy goes in `profile.ts` (`privacyPolicy`, `contactResult`). The privacy text was drafted by Claude on 2026-12-11 and is not legal advice; it names Riccardo with `info@` only (his choice: no VAT number or address) and its retention periods (30 days / 24 months) must match the n8n retention workflow. Its IP sentence (not stored with the request; error logs deleted after 7 days) depends on n8n settings on the server: the intake workflow saves no successful executions, `EXECUTIONS_DATA_MAX_AGE=168`, and the `n8n` database backups exclude execution data.
- New icon: add it to the name union and the shape map in `Icon.astro` (UI icons are Lucide paths, GitHub/LinkedIn are Simple Icons paths).
- `experience[].end` is optional; omitting it renders "Present" and a green "Active" lamp. Revision letters (Rev. C, B, A) are computed from the array order, newest first.
- `pinout` in `profile.ts` is numbered like a real DIP: inputs 1–5 top to bottom on the left (5 is GND), outputs 10–6 top to bottom on the right (10 is VCC). Keep that numbering if pins change; keep names short (they are mono caps) and descriptions short enough for ~115px columns on a 375px phone.

## Theming and progressive enhancement

- Design tokens are in `src/styles/global.css`: light (the default) on `:root`, dark under `:root[data-theme='dark']`. Components use `var(--token)` only, no raw colours. Text pairs were verified at >= 4.5:1 in both themes on 2026-12-05 (lowest: light `--accent` on `--bg` 4.85, light `--accent-strong` on `--accent-soft` 6.05); recheck if you change tokens. Light `--accent` text on `--accent-soft` is only 4.3:1, so hovered rows use `--accent-strong`.
- `--accent` is the RZ logo's green for text and links: `#3ddc97` dark (the logo's own value), `#0b7a5e` light. The logo's light green `#0F8B6E` is only ~4.1:1 on `--bg`, so the light theme uses this darker shade of the same hue (5.3:1 for white `--on-accent` text). `--accent-soft` (0.12 alpha dark, 0.09 light) and `--accent-line` (0.45) use the same RGB. `--brand` is always the logo's `#3ddc97` and is only for non-text marks (header stripe, pin leads, bullets, status lamp, the anomaly dot), never for text on the light theme. `--border-strong` is the black "ink" rule (light grey in dark). The logo ("Logo 09 Linea") lives outside the repo in `~/Desktop/Logo 09 Linea/`: `public/favicon.svg`, `public/favicon.ico` (16/32, linked with `sizes="32x32"` so browsers that support SVG still choose the SVG) and `public/apple-touch-icon.png` are copied unchanged from its `Favicon/` folder, and the header mark in `Header.astro` is its `SVG/rz-linea-marchio-*` shape inlined with a `currentColor` stroke plus a `--accent` cursor. If the accent changes, also redo `og-image.png` (below); the favicon and touch icon keep the logo's `#3DDC97`.
- `Base.astro` runs an inline head script before paint: it swaps `html.no-js` for `html.js` and sets `data-theme` from `localStorage` (guarded), defaulting to `light`. `ThemeToggle.astro` flips and persists it. The `theme-color` hex values (`#f4f5f3` light, `#0d1012` dark) are duplicated in both files and must match `--bg`.
- `.no-js` / `.js` gate JS-only UI (theme toggle, menu button) and the header's no-JS layout in `Header.astro`.
- Scroll reveal: elements with `data-reveal` (optional `--reveal-delay`) are hidden only while `html.reveal-on` is set, which an end-of-body inline script in `Base.astro` adds (skipped for reduced motion or no IntersectionObserver); it then adds `.is-visible` on intersect. Put `data-reveal` on wrapper elements, not on elements with their own hover `transform`.
- `Header.astro` also holds the scrollspy (`aria-current="location"`) and mobile menu scripts; they rely on `[data-nav-link]` hashes matching section ids. On pages other than `/`, `Header` prefixes the section links and the brand's `#top` with `/` (so they lead back to the home page) and the scrollspy finds no sections; `Footer` links the privacy notice and points "Back to top" at `#main` there. The desktop nav starts at 64rem (CSS and the script's `matchMedia` must agree).
- `Pinout.astro` lays out the chip with CSS grid and `grid-template-rows: subgrid`, so the left and right pins share row heights. Its load animation is CSS-only: each lead's green fill scales in after a per-pin `--delay` computed in the frontmatter (power pins, then inputs, then outputs), and the chip's logo cursor switches on in between. With reduced motion the leads render already filled.
- `SignalLine.astro` is "Figure 2", a framed plot under the hero. It builds its SVG path at build time from a seeded PRNG (deterministic); the draw animation is CSS-only and renders its final state under reduced motion. On narrow screens the SVG keeps a 48rem width and is clipped, centred, so the anomaly stays in view.
- The footer year is a build-time date. There is no "Revised <date>" line: a build-time revision date changed on every deploy without meaning anything, so it was removed.

## Assets and deploy

- Fonts are self-hosted via `@fontsource-variable/*` imports in `Base.astro` (families `'Archivo Variable'`, `'JetBrains Mono Variable'`). Archivo is imported from `@fontsource-variable/archivo/wdth.css`, the file that carries the width axis (`font-stretch` 62–125%); the package's default import has weight only. The widths are tokens in `global.css`: `--stretch-display` (125%, the hero name), `--stretch-heading` (112%, section `h2`s and the contact email) and `--stretch-label` (75%, the condensed caps `.label`). Mono stays for pin names, pin numbers, tags and the footer meta. Expanded type is wide: the hero name exactly fills its column at 1024px, and section `h2`s are fixed at 2.125rem from 64rem so "Experience" fits the 16rem margin column. Check for overflow if you change sizes, widths or nav labels.
- The portrait `src/assets/riccardo.jpg` is pre-cropped to 4:5 (1200x1500) and rendered with `<Picture>` from `astro:assets` in `About.astro`.
- Deploy: `.github/workflows/deploy.yml` (`withastro/action`) on push to `main`. The repo's Pages source must be set to "GitHub Actions". `astro.config.mjs` sets `site` to the custom domain and no `base` because this is a user-site repo.
- Custom domain: DNS is managed at Hostinger (apex A records to GitHub Pages' 185.199.108–111.153, `www` CNAME). The domain is set in the repo's Settings → Pages; with an Actions deploy a `public/CNAME` file is not used. The contact address `info@riccardozuliani.com` depends on the domain's MX records at Hostinger.
- The `gh` CLI on this machine is logged in as a different account (`theitalianelixirdev`) than the repo owner (`zulle09`); confirm before any `gh` write.
- `public/og-image.png` (1200x630) is a static link-preview image referenced by the `og:image`/`twitter:image` tags in `Base.astro`. There is no generator script. It was last redrawn on 2026-12-05 for the datasheet design and the new role: light `--bg` paper, green top stripe, name in Archivo 800 expanded, role in Archivo 300, and a simplified pinout (pin names only, Logo 09 mark alone inside the chip) on the right, with no part number or docline. It was drawn with `fillText` (set `ctx.fontStretch` to `'expanded'`/`'condensed'` after `ctx.font`) on a 1200x630 canvas in the dev-server page (so the self-hosted variable fonts are loaded), POSTed as a data URL to a one-shot Python receiver on 127.0.0.1, and palette-compressed with the `sharp` that Astro bundles (`png({ palette: true, compressionLevel: 9, effort: 10 })`). Converting text to paths with Astro's `fontkitten` does not work, as it cannot instance the variable woff2 fonts at other weights. Redo it by hand if the name, role or accent colour changes; social platforms cache previews, so a changed image may take a while to show.
- `public/email/banner.png` (720x180) is not used by the site: it is the email-signature banner linked externally at `https://riccardozuliani.com/email/banner.png`, copied unchanged from `~/Desktop/Logo 09 Linea/Banner e firma/firma-email-720x180.png`. Keep the path stable.
- `@astrojs/sitemap` writes `sitemap-index.xml` (linked from `robots.txt` and `Base.astro`).

## Blog

- Posts are Markdown files in `src/content/blog/` (collection in `src/content.config.ts`, helpers and CTA strings in `src/data/blog.ts`). The file name is the slug (`/blog/<file-name>/`). Files starting with `_` are ignored; `_template.md` documents the frontmatter (`title`, `description` ≤ 200 chars, `pubDate`, optional `updatedDate`, `lang` `en`/`it` (default `en`), `tags`, `draft`, optional `linkedinUrl`).
- `draft: true` posts render only in `npm run dev` (marked "Draft" in the list); builds skip them.
- Every post ends with `PostCta.astro` (mailto with the post title as subject, plus `/#contact`), in the post's language. Don't add a CTA by hand in the Markdown.
- `/blog/` index is the "Application notes" sheet; `/rss.xml` comes from `src/pages/rss.xml.ts` (`@astrojs/rss`). Posts get `og:type=article`, `article:*` meta, `<html lang>` from the post and a `BlogPosting` JSON-LD via the `article`/`lang` props of `Base.astro`. They reuse the site-wide `og-image.png`.
- Code blocks are highlighted by Shiki with two palettes (`shikiConfig.themes` in `astro.config.mjs`, `defaultColor: false`), emitted as `--shiki-light`/`--shiki-dark`; the `.prose` styles in `blog/[...slug].astro` pick one from `data-theme` and use `--surface` as the background. Wide code blocks and tables scroll inside the column.
- `navItems` ends with `{ label: 'Blog', href: '/blog/' }`. Header section links are bare hashes on `/` and `/#id` elsewhere; the scrollspy only watches same-page hash links. Between 64rem and 80rem the nav uses tighter padding so eight items fit with the brand name on one line.

## Gotchas

- In the desktop app's browser pane the tab reports `document.visibilityState === 'hidden'`, so reveal transitions lag and screenshots can catch content mid-fade. Wait and re-screenshot before assuming a bug.
- Astro 7 is recent; check docs.astro.build for config and API details instead of relying on memory.
