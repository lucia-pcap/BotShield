# BotShield — Adminer

## 1. What it is

Adminer is the web UI to query and manage PostgreSQL on `pti3`. It lets you browse tables, look at records and run SQL queries.

## 2. How it works

[compose.yaml](compose.yaml) defines the Adminer 6.3.0 container and its connections to the `admin_proxy` and `bs_data` networks. The PostgreSQL server comes preselected in the login form.

The UI is reached through the private Traefik, under the `/adminer/` path. Ansible generates the route configuration and the HTTP authentication from a template and the Vault secret. Accessing the data also requires the PostgreSQL credentials.

## 3. Deployment

Once the [private Traefik](../traefik-private/README.md) and [PostgreSQL](../db/README.md) are deployed, from `infra/ansible/`:

```bash
just adminer
```

The playbook starts the container and sets up the route on the private proxy.
