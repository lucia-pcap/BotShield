# BotShield — PostgreSQL

## 1. What it is

The data stack is deployed on `pti3`. PostgreSQL stores BotShield's telemetry and decisions.

## 2. Services

| Service | Image | Persistence |
|---|---|---|
| `bs-postgre` | `postgres:18` | `bs-pgdata` volume |

PostgreSQL keeps its data when the container is recreated.

The service is attached to the `bs_data` Docker network and has a healthcheck that checks it answers. The remote API talks to PostgreSQL through Tailscale.

## 3. PostgreSQL tables

The `botshield` database has two main tables.

| Table | Purpose |
|---|---|
| `ai_training_telemetry_events` | Stores the telemetry to prepare training |
| `ai_decision_events` | Stores the evaluated telemetry, the score, the decision and the explanation |

The Ansible role [create-db-table](../ansible/roles/create-db-table/) creates the tables from the SQL files. The [Ansible README](../ansible/README.md) describes their schema and the checks.

## 4. Deployment

Docker and Tailscale must be running on `pti3`. From `infra/ansible/`:

```bash
just db
just db-tables
```

The PostgreSQL password is read from Ansible Vault during deployment. The PostgreSQL volume is also kept when the stack delete playbook runs.

To manage PostgreSQL from the private network, use [Adminer](../adminer/README.md).
