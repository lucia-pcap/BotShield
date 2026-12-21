# BotShield — Private Traefik

## 1. What it is

The reverse proxy that centralises access to the admin interfaces on `pti3`. Tailscale Serve receives the HTTPS requests from the private network and forwards them to Traefik through the server's local interface.

## 2. How it works

Traefik uses the file provider to read the dynamic configuration. The Ansible playbooks install the routes when they deploy each service.

| Path | Service |
|---|---|
| `/portainer/` | Central Portainer |
| `/adminer/` | Adminer |
| `/console/` | Decision console |
| `/api/v1/console/` | Console requests to its API |

The middlewares normalise the paths and apply Adminer's HTTP authentication. Portainer and the console have their own authentication.

## 3. Structure and deployment

- `compose.yaml`: Traefik v3.6 image, `admin_proxy` network and mount for the dynamic configuration.
- `dynamic/portainer.yml`: Portainer route and middlewares.
- [Ansible templates](../ansible/templates/): configuration for the other interfaces.

From `infra/ansible/`:

```bash
just traefik-private
just tailscale-serve
```

This stack must exist before the private interfaces are deployed. Traefik watches the dynamic configuration files and applies the changes when routes are added.
