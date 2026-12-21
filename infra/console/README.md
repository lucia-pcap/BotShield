# BotShield — Console deployment

## 1. What it is

This stack deploys BotShield's private decision console on `pti3`. The React and TypeScript UI is documented in the [console README](../../apps/console/README.md).

## 2. How it works

[compose.yaml](compose.yaml) uses two images published on GHCR.

| Service | Purpose |
|---|---|
| `bs-console` | Serves the web UI through Nginx |
| `api` | Queries the decisions in PostgreSQL |

The console receives Traefik's requests through `admin_proxy`, and Nginx forwards the queries to the API over the internal `console_backend` network. The API reaches PostgreSQL through `bs_data`.

Ansible reads the PostgreSQL and GHCR credentials and the console access key from Ansible Vault.

## 3. Deployment

The [private Traefik](../traefik-private/README.md) and the [data stack](../db/README.md) must be deployed, and the tables created.

From `infra/ansible/`:

```bash
just console
```

The playbook pulls the images and sets up the console routes on the private proxy. The UI is then available under `/console/` through the Tailscale HTTPS access.
