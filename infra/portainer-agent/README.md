# BotShield — Portainer Agent

## 1. What it is

The Portainer agents let the central instance on `pti3` manage the Docker environments of `pti1` and `pti2`.

## 2. How it works

The same [compose.yaml](compose.yaml) is deployed on both servers. Each agent has access to the local Docker and talks to Portainer through Tailscale. Ansible gets each server's Tailscale address and sets the secret shared with the central Portainer from Vault.

## 3. Deployment

Docker and Tailscale must be running on the remote servers. From `infra/ansible/` you can deploy both agents:

```bash
just agents
```

Or deploy them one at a time:

```bash
just agent-s1
just agent-s2
```

The remote environments are then set up from the [private Portainer](../portainer-private/README.md) UI.
