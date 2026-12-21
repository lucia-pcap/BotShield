# BotShield — Ansible

## Contents

1. [What it does](#1-what-it-does)
2. [Structure](#2-structure)
3. [Requirements](#3-requirements)
4. [Server setup](#4-server-setup)
5. [Deploying the services](#5-deploying-the-services)
6. [Ansible Vault](#6-ansible-vault)
7. [Updates and maintenance](#7-updates-and-maintenance)
8. [Telemetry and AI tables](#8-telemetry-and-ai-tables)

## 1. What it does

Ansible automates the server configuration and the lifecycle of BotShield's
Docker Compose stacks. From a single control machine you can install the
dependencies, deploy the services and update the images.

The playbooks say which servers and roles to run. The roles group reusable
tasks, such as installing Docker, managing a stack or logging into the image
registry.

## 2. Structure

| File or directory | Role |
|---|---|
| `ansible.cfg` | Ansible configuration and privilege escalation |
| `inventory/hosts.yml` | Inventory of the three servers |
| `playbooks/` | Configuration and deployment operations |
| `roles/` | Reusable tasks |
| `templates/` | Jinja2 configuration and credential templates |
| `vault.example.yml` | Template of the Ansible Vault variables (the real `vault.yml` is not published) |
| `justfile` | Recipes to run the playbooks |

### Main roles

| Role | Purpose |
|---|---|
| `install-docker` / `uninstall-docker` | Manage the Docker installation |
| `install-tailscale` / `uninstall-tailscale` | Manage Tailscale connectivity |
| `create-compose-stack` | Copy the Compose file and deploy the services |
| `update-compose-stack` | Update the configuration and pull the images |
| `delete-compose-stack` | Stop and remove a stack |
| `check-vault-vars` | Validate the required variables |
| `ghcr-login` / `ghcr-logout` | Manage authentication to the image registry |
| `create-db-table` | Create and check the PostgreSQL tables |
| `install-portainer` | Install Portainer |

## 3. Requirements

The machine that controls the infrastructure needs Ansible, `just`, SSH access
to the servers and the `community.docker` collection.

```bash
ansible-galaxy collection install community.docker
cd infra/ansible
just --list
```

You also need sudo rights on the servers and the Ansible Vault password for
the playbooks that use secrets. The inventory reaches the servers through their
Tailscale addresses: replace the `<ptiN-tailscale-ip>` placeholders in
`inventory/hosts.yml`, and the one of `DB_HOST` in `api/compose.yaml`, with the
real IPs. SSH connectivity must be ready before running the playbooks. When starting
from fresh servers, set up an initial SSH access over a network that is
available.

## 4. Server setup

`inventory/hosts.yml` defines the three hosts.

| Host | Role |
|---|---|
| `pti1` | Login site and API |
| `pti2` | Remote Docker environment |
| `pti3` | Data and private services |

The install playbooks set up Docker Engine, the Docker Compose plugin and
Tailscale. The `justfile` provides the `docker-install host` and
`tailscale-install host` recipes, where `host` is the server name in the
inventory.

## 5. Deploying the services

The stack creation role copies each Compose file to
`/opt/stacks/<stack-name>/` on the matching server, writes the `.env` file
when the playbook needs one and starts the containers.

These recipes can be run from `infra/ansible/` once the servers are ready,
respecting the dependencies.

| Recipe | Purpose |
|---|---|
| `just traefik-public` | Create the proxy for the web services |
| `just traefik-private` | Create the private proxy |
| `just db` | Deploy PostgreSQL |
| `just db-tables` | Create the PostgreSQL tables |
| `just run-vault create-api-stack pti1` | Deploy the API |
| `just web-login` | Deploy the login site |
| `just portainer-private` | Deploy central Portainer |
| `just agents` | Deploy the remote agents |
| `just adminer` | Deploy Adminer |
| `just console` | Deploy the private console |
| `just tailscale-serve` | Set up the private HTTPS access |

The generic recipes `just run <action> <host>` and
`just run-vault <action> <host>` run the matching playbook limited to the
given server. The second one also asks for the Vault password.

## 6. Ansible Vault

The GHCR, PostgreSQL, Portainer and Tailscale credentials, and those of the
private interfaces, come from Ansible Vault. The playbooks check the required
variables and generate the files the containers need.

The encrypted `vault.yml` is not in the repository. Create your own from the
template and encrypt it before running the playbooks that use secrets:

```bash
cp vault.example.yml vault.yml
ansible-vault encrypt vault.yml
just vault-edit
```

The generated `.env` files have `0600` permissions. The PostgreSQL password
of the API on `pti1` is provided through a Compose secret mounted as a file.
The tasks that write these secrets use `no_log` to keep them out of the
Ansible output.

## 7. Updates and maintenance

The `update-*-stack.yml` playbooks copy the updated configuration, pull the
images and apply the stack changes. For example, to update the site and the
API:

```bash
just run-vault update-web-login-stack pti1
just run-vault update-api-stack pti1
```

The console can be redeployed with `just console`, which applies the Compose
file with the updated images.

The `delete-*-stack.yml` playbooks remove the stacks and their files from the
server. The delete role can remove the stack volumes by default. The database
delete playbook explicitly keeps the PostgreSQL volume.

## 8. Telemetry and AI tables

With the PostgreSQL stack deployed (`just db`), run from `infra/ansible`:

```bash
just db-tables
```

It asks for the sudo password of `pti3`. The playbooks run `psql` inside
`bs-postgre`, with user `bs` and database `botshield`. The stack's PostgreSQL
image accepts local socket connections without a password: there is no need
to decrypt Vault to create the tables.

To create each table on its own:

```bash
just run create-training-telemetry-table pti3
just run create-ai-decisions-table pti3
```

To check which tables are missing without creating them:

```bash
ansible-playbook playbooks/create-ai-tables.yml --check --ask-become-pass
```

The playbooks can be run again: they create the missing tables and check the
names and types of the existing columns. If a manually created table has a
different structure, they fail with a message so it can be reviewed. They do
not migrate existing tables or repair their indexes, defaults or constraints.

### Table structure

- `public.ai_training_telemetry_events`: `id`, `received_at`, `telemetry`.
  Stores the full SDK JSON to prepare training.
- `public.ai_decision_events`: `id`, `evaluated_at`, `telemetry`, `trust_score`,
  `decision`, `explanation`. Stores another copy of the evaluated JSON and its result.

The ids auto-increment and the dates are generated on insert.
`telemetry` is a `jsonb` column: it keeps the structure and the values, but not
the text formatting or the key order. `trust_score` accepts values from 0 to 1
(1 is the highest trust) or `NULL` when there was no score. `decision` accepts
`allow`, `verify`, `block` and `abstain`.

The SQL files are in `roles/create-db-table/files/`. The role lets you set
`db_container`, `db_name` and `db_user` through Ansible variables.

The API stores the training telemetry and the decisions computed with the model.
The trust score is the inverse of the bot probability; if the model returns no
score, `NULL` is stored. The browser and PostgreSQL test is in
[`browser_insert.py`](../../api/tests/browser_insert.py).
