# BotShield — Private Portainer

## 1. What it is

Portainer Community Edition runs on `pti3` as the central Docker administration point. It manages the local environment and can add the `pti1` and `pti2` agents as remote environments.

## 2. How it works

The container is attached to the `admin_proxy` network and keeps its configuration in the `portainer_private_data` volume. The private Traefik routes the `/portainer/` requests to Portainer.

Ansible reads from Vault the hash of the initial admin password and the secret shared with the agents. The initial password is applied when an empty configuration volume is initialised.

## 3. Deployment

After deploying the [private Traefik](../traefik-private/README.md), run from `infra/ansible/`:

```bash
just portainer-private
just agents
```

The agents are deployed to both remote servers. Their environments can then be added from the Portainer UI, over the private Tailscale connectivity.

See also [Portainer Agent](../portainer-agent/README.md).
