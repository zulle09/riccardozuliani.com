Apps under a path of riccardozuliani.com. One `*.caddy` file per app:

```caddyfile
handle /api/contact {
	import app_proxy contact-api:3000
}
```
