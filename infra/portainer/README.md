# BotShield — Portainer

## 1. What it is

This directory holds the configuration of a Portainer Community Edition instance on `pti1`. It lets you inspect and manage the containers, images, networks and volumes of the local Docker.

The current architecture also has a [private central Portainer](../portainer-private/README.md) on `pti3`, which manages the other servers through agents.

## 2. Configuration

[compose.yaml](compose.yaml) attaches Portainer to `traefik_net` and keeps its configuration in the `portainer_data` volume. The initial admin password is provided as a hash read from Ansible Vault.

This stack's Traefik labels define the `/portainer/` route and HTTP and HTTPS routers. Using this configuration requires the proxy to have the matching entrypoints. The current Traefik Compose file only defines the HTTP entrypoint, because HTTPS termination happens outside it.

The matching playbook is [create-portainer-stack.yml](../ansible/playbooks/create-portainer-stack.yml). For centralised administration, see the private Portainer deployment.
