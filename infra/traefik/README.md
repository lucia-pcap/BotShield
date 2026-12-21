# BotShield — Traefik

## 1. What it is

Traefik is the reverse proxy for BotShield's services on `pti1`. It receives the HTTP requests and routes them to the login site or the API depending on the request path.

## 2. How it works

Traefik uses the Docker provider to discover the services through the labels in their Compose files. Each service defines its routing rule, its middlewares and the internal target port.

| Path | Target |
|---|---|
| `/web/` | Login site |
| `/api/` | BotShield API |

For the API, a middleware strips the `/api` prefix before handing the request to FastAPI. The site keeps its prefix. The Compose file also configures the access logs and how forwarded headers are handled.

## 3. Configuration and deployment

[`compose.yaml`](compose.yaml) defines the Traefik v3.6 image and the `traefik_net` Docker network, shared with the services on `pti1`.

From `infra/ansible/`:

```bash
just traefik-public
```

The proxy must be deployed before the API and the site, since they depend on the network it creates. HTTPS termination for the web services is handled outside it, by Tailscale Serve.

See also the [infrastructure overview](../README.md) and the [private proxy](../traefik-private/README.md).
