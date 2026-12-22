Apps on a subdomain. One `*.caddy` file per app. Use first-level subdomains
only: Cloudflare's free certificate does not cover `a.b.riccardozuliani.com`.

```caddyfile
http://crm.riccardozuliani.com {
	import app_proxy crm-frontend:3000
}
```
