---
name: cloudflare-tunnel-static
description: MUST load before exposing a local folder or static site through a Cloudflare tunnel (cloudflared, trycloudflare, quick tunnel), before starting or replacing a tunnel server, or when a phone or browser keeps showing old JS, CSS or HTML after a change. Serves the folder with no-cache headers so browsers refetch files on every load. Triggers on cloudflared, trycloudflare, tunnel URL, public link, stale page, cache, "hot reload", flicker after an update.
---

# Cloudflare tunnel for a static folder (no-cache)

## What exists

- `/root/tools/static-nocache/serve.py`: serves a folder on 127.0.0.1 and sends
  `Cache-Control: no-cache, no-store, must-revalidate`. Without this header, phones
  keep old JS and CSS under the same URL, and a reload shows the previous version.
- `/root/tools/static-nocache/tunnel.sh`: starts `serve.py` and a `cloudflared` quick
  tunnel to it, checks the cache header locally and through the public URL, and prints
  the public URL.

## Commands

```bash
# start: directory, local port (must be free), name for logs and pid files
/root/tools/static-nocache/tunnel.sh /path/to/folder 8090 myname

# stop that server and tunnel
/root/tools/static-nocache/tunnel.sh stop myname
```

State lives in `/tmp/static-nocache/<name>.{serve,tunnel}.{pid,log}`.

## Rules

- Check before stopping anything: run `ss -ltnp` and `ps -eo pid,args | grep cloudflared`.
  Stop only processes you started. Other tunnels on this box are not yours.
- A quick tunnel gets a new random `*.trycloudflare.com` hostname each time it starts.
  Give the user the new URL every time.
- The new hostname can take 20 to 60 seconds to resolve. The script waits for it; do not
  report failure before that window ends.
- Restarting a server or tunnel that a user is actively using breaks their link for a moment.
  Get the user's go-ahead first.
- A stable hostname needs a named tunnel and a domain managed by Cloudflare. That setup is
  not done on this box.
- No `?v=` cache-busting is needed when the server sends no-cache headers.
- Verify before saying a change is live: check the `cache-control` line through the public
  URL, and load the page in a phone-sized browser when the change affects layout.

## Current state

- The live replay on port 8077 still runs from `/tmp/claude-0/.../scratchpad/no_cache_server.py`
  (same no-cache behavior, started by hand) with its own `cloudflared`. It is not yet
  managed by `tunnel.sh`. Moving it means restarting that link, so ask the user first.
