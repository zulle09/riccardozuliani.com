# Article editor

`redazione.riccardozuliani.com` is a page for writing the blog's articles in the browser ([Sveltia CMS](https://sveltiacms.app/en/docs)). It is a static page inside the site's image. When you save, your browser makes a commit on `main` through GitHub, and the site updates as after any other push.

## Set it up

You need the home server running and the domain on Cloudflare (steps 1 to 4 of [the server guide](../README.md)). The order matters: Access has to be in place before the address exists.

1. **Protect `main`.** In [the repository's rulesets](https://github.com/zulle09/riccardozuliani.com/settings/rules), choose **New ruleset → New branch ruleset**. Name it `main`, set **Enforcement status** to **Active**, and add **Include default branch** as the target. Keep the two rules already selected, **Restrict deletions** and **Block force pushes**, leave the bypass list empty, and create it. Every change then stays in the history and can be undone.
2. **Cloudflare Access.** In **Zero Trust → Access controls → Applications → Create new application → Self-hosted and private**, add the public hostname `redazione.riccardozuliani.com` and an **Allow** policy with only the email address of your Cloudflare account. New Zero Trust organizations [sign you in with the Cloudflare account itself](https://developers.cloudflare.com/changelog/post/2026-06-18-cloudflare-idp-default/); older ones send a code to that address.
3. **Tunnel.** Add the route `redazione.riccardozuliani.com` to `http://caddy:80`. In its additional settings, turn on **Protect with Access** and choose the application from step 2.
4. **GitHub token.** Open [this form, already filled in](https://github.com/settings/personal-access-tokens/new?name=Redazione+riccardozuliani.com&target_name=zulle09&expires_in=90&contents=write). Under **Repository access** choose **Only select repositories**, then only `riccardozuliani.com`. The only permission to give is **Contents: Read and write**.
5. **Sign in.** Open `https://redazione.riccardozuliani.com`, sign in through Cloudflare, choose **Sign In Using Access Token** and paste the token. The browser remembers it.

The token expires after 90 days. Create another one the same way.

The buttons follow your browser's language, so their names can differ from the ones here.

## Write

- **Create New Entry** opens an empty article with **Draft** on. To publish, turn **Draft** off and save.
- A draft is not on the site, but the repository is public, so anyone can read it on GitHub. It stays in the history even if you delete it later. Until an article can be public, keep it somewhere else.
- Images become WebP files in `public/images/blog/`. Always fill in the alternative text.

## Security

| Risk | Protection |
|---|---|
| Someone finds the address | Cloudflare Access lets in only your email address. Without a token the editor cannot save anything either |
| A script on the public site tries to read the token | The editor has its own subdomain, and browsers keep the data of two addresses apart |
| The editor's code is tampered with | One fixed version, verified by `package-lock.json` and served from your image, not from an outside service |
| The page sends data elsewhere | Its Content-Security-Policy allows connections to GitHub only |
| The token is stolen | It works on this repository only, cannot change the GitHub workflows, and expires |

What remains:

- **Whoever has the token can change any other file in the repository**, the site and `deploy/` included. Changes to the site go online by themselves. Access does not stop this, because the token works directly on GitHub. Use the editor only on your own computer, with few browser extensions, and sign out from the account menu when you stop using it.
- **Those changes can also reach the home PC itself**, but only when you run `git pull` and `install.sh` there, because `install.sh` runs as root. Before you do, read what changed in `deploy/` and stop if you don't recognise something. The commands are in [Everyday use](../README.md#everyday-use).
- **Whoever controls your Cloudflare account or the home PC** could serve a modified editor and read the token. Two-factor authentication on Cloudflare and GitHub is the defence.

If you think the token is out:

1. Revoke it in [Personal access tokens](https://github.com/settings/personal-access-tokens).
2. Look at the latest [commits on `main`](https://github.com/zulle09/riccardozuliani.com/commits/main) and revert the ones you don't recognise. Until that is done, don't run `git pull` or `install.sh` on the home PC.

## Update the editor

```bash
cd deploy/editor
npm install --save-exact @sveltia/cms@latest
npm run dev    # try it on http://localhost:5173
```
