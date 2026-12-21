# BotShield — GitHub Actions and GHCR

## 1. How it works

GitHub Actions builds BotShield's Docker images and publishes them to GitHub Container Registry (GHCR). Ansible uses those images to deploy the services to the servers.

```mermaid
flowchart LR
    A[Change in the repository] --> B[GitHub Actions]
    B --> C[Docker Buildx]
    C --> D[GHCR]
    D --> E[Deployment with Ansible]
```

## 2. Workflows

| File | Image | Build context |
|---|---|---|
| [build-api-image.yml](build-api-image.yml) | BotShield API | Repository root |
| [build-web-login-image.yml](build-web-login-image.yml) | Login site | `web_login/` |
| [build-console-image.yml](build-console-image.yml) | Console | `apps/console/` |

The API workflow uses the repository root as its context because the image includes the feature extraction package and the trained model artifacts. It also runs when those files change.

## 3. Build and publish

All the workflows follow the same steps:

1. Check out the repository.
2. Set up Docker Buildx.
3. Log in to GHCR with the GitHub Actions token.
4. Generate the image tags and metadata.
5. Build the image and, depending on the event, publish it.

The `latest` tag and the `sha-` tag followed by the commit id identify the published versions.

Pull requests to `main` check that the image builds. Pushes to `main` publish the images when the changes match the path filters. They can also be run by hand from GitHub Actions.

## 4. Deployment

Publishing to GHCR makes the images available to the Docker Compose stacks. Deployment is done with the Ansible playbooks, which log the server into GHCR, pull the images and apply the configuration.

See the [infrastructure](../../infra/README.md) and [Ansible](../../infra/ansible/README.md) docs for the deployment process.
