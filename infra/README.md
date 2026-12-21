# BotShield — Infrastructure and deployment

## Contents

1. [Architecture](#1-architecture)
2. [Technologies](#2-technologies)
3. [Structure](#3-structure)
4. [Networks and communication](#4-networks-and-communication)
5. [Deployment](#5-deployment)
6. [Maintenance](#6-maintenance)

## 1. Architecture

BotShield's infrastructure spreads the services over three Ubuntu servers connected through Tailscale. The services run in Docker containers and Ansible automates the configuration and deployment.

| Server | Role | Services |
|---|---|---|
| `pti1` | Frontend and API | Traefik, login site, API and Portainer agent |
| `pti2` | Second API instance | API and Portainer agent |
| `pti3` | Data and administration | PostgreSQL, private Traefik, central Portainer, Adminer and console |

In the deployed architecture, Traefik spreads the API requests between `pti1` and `pti2`. Both instances talk to PostgreSQL on `pti3` through Tailscale. The decision console has its own API instance on the private server, which reads the same database.

```mermaid
flowchart TD
    U[Browser and SDK] --> S[Tailscale Serve]
    L[BotLab] --> S
    S --> P[Traefik — pti1]
    P --> W[Login site]
    P -->|API| A[BotShield API — pti1]
    P -->|API| A2[BotShield API — pti2]
    W --> A
    W --> CF[Cloudflare Turnstile]
    A -->|Tailscale| DB[(PostgreSQL — pti3)]
    A2 -->|Tailscale| DB
    O[Administrators] -->|Tailscale Serve| T[Private Traefik — pti3]
    T --> C[Console]
    C --> B[Console API]
    B --> DB
    T --> AD[Adminer]
    AD --> DB
    T --> PC[Central Portainer]
    PC -->|Tailscale| AG1[Agent — pti1]
    PC -->|Tailscale| AG2[Agent — pti2]
```

## 2. Technologies

| Technology | Role |
|---|---|
| Docker Engine and Docker Compose | Run and manage the services |
| Ansible | Configure the servers and deploy the stacks |
| Ansible Vault | Encrypt the deployment credentials |
| Tailscale | Connect the servers and provide private access |
| Traefik | Route HTTP requests to the containers |
| PostgreSQL | Store the telemetry and the decisions |
| Portainer | Manage the Docker environments |
| Adminer | Query and manage PostgreSQL |
| GitHub Actions and GHCR | Build and publish the Docker images |

## 3. Structure

| Directory | Content |
|---|---|
| [ansible/](ansible/README.md) | Inventory, playbooks, roles and templates |
| [traefik/](traefik/README.md) | Proxy for the web services |
| [traefik-private/](traefik-private/README.md) | Private admin proxy |
| [db/](db/README.md) | PostgreSQL |
| [portainer/](portainer/README.md) | Portainer configuration on pti1 |
| [portainer-private/](portainer-private/README.md) | Central Portainer |
| [portainer-agent/](portainer-agent/README.md) | Agents on the remote servers |
| [adminer/](adminer/README.md) | PostgreSQL web UI |
| [console/](console/README.md) | Private deployment of the console |

The Compose files for the [API](../api/README.md) and the [login site](../web_login/README.md) live in those components' own folders.

## 4. Networks and communication

| Docker network | Role |
|---|---|
| `traefik_net` | Connects Traefik, the API and the login site on pti1 |
| `admin_proxy` | Connects the private proxy with the admin interfaces |
| `bs_data` | Connects the data services with their clients on pti3 |
| `console_backend` | Internal traffic between the console and its API |

Local Docker networks connect containers on the same server. Tailscale connects the servers to each other. HTTPS access to the private interfaces goes through Tailscale Serve.

## 5. Deployment

Deployment is run from `infra/ansible/`. You first need SSH access to the servers, Docker installed and the servers joined to Tailscale. The [Ansible README](ansible/README.md) describes the requirements and the available recipes.

The deployment order must respect these dependencies:

1. Prepare the servers with Docker and Tailscale.
2. Deploy both proxies, which create the shared networks.
3. Deploy PostgreSQL and create the tables.
4. Deploy the API and the login site.
5. Deploy the private services and the Portainer agents.
6. Set up the private HTTPS access and check the services.

The repository playbooks deploy the public API on `pti1`. The second instance and the load balancing described in the architecture belong to the deployed configuration.

The project's own images are published to GHCR through [GitHub Actions](../.github/workflows/README.md).

## 6. Maintenance

Ansible copies the configurations to each server's stacks directory and applies the changes with Docker Compose. PostgreSQL data and the configuration of the interfaces that have volumes are kept when the containers are recreated.

Portainer shows the state of the Docker environments and the service logs. Traefik's logs help check the request routing, and the data stack healthcheck checks that PostgreSQL is available.
