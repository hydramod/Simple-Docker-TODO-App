# Simple-Docker-TODO-App

A small, production-lean multi-container stack showcasing a Flask TODO web app backed by Postgres, a Redis visit counter, and NGINX as a lightweight reverse proxy/load balancer. Database schema is managed with Alembic migrations. The app is configured strictly via environment variables (fails fast if required values are missing).

- Flask app (runtime, routes): `webapp/app.py`
- Models and metadata (source of truth for schema): `webapp/models.py`
- Static assets: `static/` (including `app.js` polling for live status)
- Templates: `templates/`
- Alembic configuration: `alembic.ini` and `alembic/env.py`
- Container orchestration: `deploy/docker-compose.yaml`
- NGINX configuration: `nginx/nginx.conf`
- Root `Dockerfile` builds the web image

---

## Features

- TODO CRUD persisted in Postgres via SQLAlchemy 2.x.
- Redis-backed visit counter.
- NGINX fronts the app and can load balance multiple replicas of the Flask service.
- Dynamic UI status panel shows App health, DB health, and TODO counts, updated every few seconds by `static/app.js`.
- Migrations-first workflow using Alembic; no schema creation during app import.
- Configuration is environment-only; the app does not rely on hardcoded defaults in code.

---

## Repository Layout

```
Simple-Docker-TODO-App/
├─ alembic/
│  ├─ env.py
│  └─ versions/              # auto-generated migration scripts live here
├─ deploy/
│  ├─ .env                   # runtime env for docker compose
│  └─ docker-compose.yaml    # services: postgres, redis, webapp, nginx (optional: migrate)
├─ nginx/
│  └─ nginx.conf
├─ static/
│  ├─ style.css
│  └─ app.js                 # polls health/todos for live UI updates
├─ templates/
│  └─ index.html
├─ webapp/
│  ├─ app.py                 # Flask app; imports models from webapp/models.py
│  ├─ models.py              # SQLAlchemy models + target_metadata
│  └─ requirements.txt
├─ alembic.ini               # Alembic config (script_location = alembic)
├─ Dockerfile                # root Dockerfile for the webapp image
└─ README.md
```

---

## Prerequisites

- Docker and Docker Compose v2
- Optional: Python 3.12 virtual environment if you want to run Alembic locally instead of inside the container

---

## Configuration

All runtime environment variables live in `deploy/.env`. Typical values:

```dotenv
# Postgres
POSTGRES_DB=appdb
POSTGRES_USER=appuser
POSTGRES_PASSWORD=apppass

# Redis
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_DB=0
REDIS_KEY=visits
REDIS_PASSWORD=apppass

# SQLAlchemy + psycopg v3 URL
DATABASE_URL=postgresql+psycopg://appuser:apppass@postgres:5432/appdb
```

The Flask app reads these at startup. Because configuration is environment-only, missing or invalid values will raise clear startup errors.

---

## Build and Run

The Compose file resides in `deploy/`, so pass `-f deploy/docker-compose.yaml` in all commands.

1) Build the web image:

```bash
docker compose -f deploy/docker-compose.yaml build webapp
```

2) Generate the initial migration and apply it (one-time). Running this inside the container is recommended so it can resolve `postgres` over the Docker network:

```bash
# ensure the versions directory exists
mkdir -p alembic/versions

# autogenerate and upgrade (Alembic imports metadata from webapp/models.py)
docker compose -f deploy/docker-compose.yaml run --rm webapp   sh -lc "alembic -c alembic.ini revision --autogenerate -m 'init todos' && alembic -c alembic.ini upgrade head"
```

3) Start the full stack:

```bash
docker compose -f deploy/docker-compose.yaml up -d --build
```

4) Open the app:

- UI: http://localhost:5000
- Health: `/healthz` and `/db/health`
- JSON: `/todos.json`

---

## Scaling

Run multiple app replicas; NGINX will round-robin requests:

```bash
docker compose -f deploy/docker-compose.yaml up -d --scale webapp=3
```

---

## Useful Commands

```bash
# Follow logs
docker compose -f deploy/docker-compose.yaml logs -f webapp nginx postgres redis

# Stop services (keep volumes)
docker compose -f deploy/docker-compose.yaml down

# Stop and remove containers, networks, and volumes (wipes DB and Redis data)
docker compose -f deploy/docker-compose.yaml down -v
```

---

## Migrations

- `alembic.ini` is at the repo root with `script_location = alembic`.
- `alembic/env.py` loads `DATABASE_URL` from the environment and imports `target_metadata` from `webapp/models.py` (not from the Flask app). This avoids pulling in runtime dependencies like Redis during migration operations.
- The web image copies `alembic.ini` and the `alembic/` directory so a one-shot migrate service or ad-hoc migration commands can run within the container.

Common tasks inside the container image:

```bash
# Create a new migration after editing models in webapp/models.py
docker compose -f deploy/docker-compose.yaml run --rm webapp   sh -lc "alembic -c alembic.ini revision --autogenerate -m 'add something'"

# Apply latest migrations
docker compose -f deploy/docker-compose.yaml run --rm webapp   sh -lc "alembic -c alembic.ini upgrade head"
```

Optional one-shot migrate service pattern in `deploy/docker-compose.yaml`:

```yaml
migrate:
  build:
    context: ..
    dockerfile: ./Dockerfile
  environment:
    DATABASE_URL: ${DATABASE_URL}
  depends_on:
    postgres:
      condition: service_healthy
  command: sh -lc "alembic -c alembic.ini upgrade head"
  restart: "no"

webapp:
  # ...
  depends_on:
    migrate:
      condition: service_completed_successfully
    redis:
      condition: service_healthy
```

---

## NGINX

`nginx/nginx.conf` proxies port 5000 on the host to the `webapp` service on the Compose network and can balance across multiple replicas via Docker DNS:

```nginx
events {}
http {
  resolver 127.0.0.11 ipv6=off;
  upstream flask_backend {
    zone flask_backend 64k;
    server webapp:5000 resolve;
  }
  server {
    listen 5000;
    location / {
      proxy_set_header Host $host;
      proxy_set_header X-Real-IP $remote_addr;
      proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
      proxy_set_header X-Forwarded-Proto $scheme;
      proxy_pass http://flask_backend;
    }
  }
}
```

---

## Redis Security

Redis is configured to require a password and is not exposed to the host (no `ports:`). The compose service sets `--requirepass`

```yaml
redis:
  image: redis:7-alpine
  command: ["redis-server", "--appendonly", "yes", "--requirepass", "${REDIS_PASSWORD}"]
  volumes:
    - redis-data:/data
  healthcheck:
    test: ["CMD", "redis-cli", "ping"]
    interval: 5s
    timeout: 3s
    retries: 10
```

The `webapp` service passes the same secret to the application via environment variables.

---

## Frontend Notes

- `templates/index.html` renders the TODO list and right-hand status panel.
- `static/app.js` polls `/healthz`, `/db/health`, and `/todos.json` every five seconds and updates the status pills and counts.
- `static/style.css` contains the styling for the status panel and UI.

---

## CI: Build & Push Image (GitHub Actions)

Create `.github/workflows/docker-publish.yml` to build and push your image to Docker Hub:

```yaml
name: Build & Push Docker image (Docker Hub)

on:
  push:
    branches: [ "main" ]
    paths:
      - "Dockerfile"
      - "webapp/**"
      - "static/**"
      - "templates/**"
      - "alembic/**"
  pull_request:
    branches: [ "main" ]
    paths:
      - "Dockerfile"
      - "webapp/**"
      - "static/**"
      - "templates/**"
      - "alembic/**"
  workflow_dispatch:

env:
  IMAGE_NAME: hydramod/simple-docker-todo-app

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    permissions:
      contents: read

    steps:
      - uses: actions/checkout@v4
      - uses: docker/setup-buildx-action@v3

      - name: Login to Docker Hub
        uses: docker/login-action@v3
        with:
          username: ${{ secrets.DOCKERHUB_USERNAME }}
          password: ${{ secrets.DOCKERHUB_TOKEN }}

      - name: Extract metadata
        id: meta
        uses: docker/metadata-action@v5
        with:
          images: ${{ env.IMAGE_NAME }}
          tags: |
            type=sha
            type=ref,event=branch
            type=ref,event=tag
            type=raw,value=latest,enable={{is_default_branch}}

      - name: Build & push
        uses: docker/build-push-action@v6
        with:
          context: .
          file: ./Dockerfile
          push: ${{ github.event_name != 'pull_request' }}
          tags: ${{ steps.meta.outputs.tags }}
          labels: ${{ steps.meta.outputs.labels }}
          cache-from: type=gha
          cache-to: type=gha,mode=max
          platforms: linux/amd64
```

Secrets to add in GitHub (Repo → Settings → Secrets and variables → Actions):

`DOCKERHUB_USERNAME` – your Docker Hub username
`DOCKERHUB_TOKEN` – a Docker Hub Personal Access Token with Read & Write (no Delete needed)

About @v# in uses: lines: these are action versions, not “first run” counters. Use the latest stable major tag (e.g., @v4, @v6), or pin to a commit SHA for maximum reproducibility.

---

## Troubleshooting

These are the exact issues that can occur and how to resolve them.

### 1) `failed to read dockerfile: open Dockerfile: no such file or directory`
Cause: Compose was run from `deploy/` and looked for a Dockerfile there.  
Fix: Ensure the web service build uses the repo root and root Dockerfile:
```yaml
webapp:
  build:
    context: ..
    dockerfile: ./Dockerfile
```

### 2) `exec: "gunicorn": executable file not found in $PATH`
Cause: `gunicorn` not installed in the image or a stale build layer was reused.  
Fix: Add to `webapp/requirements.txt` and rebuild without cache:
```text
gunicorn>=22,<23
```
```bash
docker compose -f deploy/docker-compose.yaml build --no-cache webapp
```

### 3) Database error: `psycopg.errors.UniqueViolation: ... todos_id_seq ... already exists`
Cause: Two Gunicorn workers raced on `Base.metadata.create_all()` during import.  
Fix: Remove any startup `create_all()` call and use Alembic migrations. If partial objects exist from earlier runs, either drop them:
```bash
docker compose -f deploy/docker-compose.yaml exec postgres   psql -U appuser -d appdb -c "DROP TABLE IF EXISTS todos CASCADE; DROP SEQUENCE IF EXISTS todos_id_seq CASCADE;"
```
or baseline the database using `alembic stamp` and proceed with migrations.

### 4) Alembic import errors: `ModuleNotFoundError: No module named 'app'` or `'webapp'`
Cause: Different import roots on host vs inside the container.  
Fix: In `alembic/env.py`, prepend the project root to `sys.path` and import from `models` (with an optional fallback to `webapp.models`). This avoids importing the Flask runtime entirely.

### 5) Compose error: `services.<name>.environment.[0]: unexpected type map[string]interface {}`
Cause: `environment:` declared as a list of maps instead of a mapping or list of `KEY=VALUE` strings.  
Fix: Use a mapping:
```yaml
environment:
  REDIS_PASSWORD: ${REDIS_PASSWORD}
```
or list of strings:
```yaml
environment:
  - REDIS_PASSWORD=${REDIS_PASSWORD}
```

### 6) `/healthz` returns 500
Cause: Redis not reachable or auth mismatch (`NOAUTH`/`WRONGPASS`).  
Fix: Ensure `redis` service uses `--requirepass ${REDIS_PASSWORD}` and `webapp` has matching `REDIS_PASSWORD`. Test from inside containers with `redis-cli -a "$REDIS_PASSWORD" ping` and a short Python snippet using `redis.Redis(...).ping()`.

### 7) Compose warning: `the attribute version is obsolete`
Cause: Compose v2 ignores the `version:` key.  
Fix: Remove the `version:` line from `deploy/docker-compose.yaml`.

