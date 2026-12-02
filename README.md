# NYC Residential Registry

A registry of residential buildings in one New York City neighborhood, built from
public sources. Every value keeps its origin, and missing data is shown as a gap
instead of being hidden.

> A personal learning project. It uses only public data and is not affiliated
> with any company or agency.

## Goals

1. Build a trustworthy multi-source data pipeline: collection, matching,
   provenance and freshness.
2. Practice an AI-assisted "software factory" workflow: clear specs, small
   tickets, automated checks, and coding agents working under human review.

## Development

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync            # install dependencies from uv.lock
uv run pytest      # run the tests
```

`AGENTS.md` lists every check that CI runs.

Enable the pre-push hook once per clone, so `git push` runs the same checks first
and stops on the first failure:

```sh
git config core.hooksPath .githooks
```

The hook checks the working tree, not only the commits being pushed, so commit or
set aside unrelated changes first. CI still runs every check on each pull request
and stays the final gate.

## Local environment

Requires Docker with Docker Compose. One command starts PostgreSQL 17 with PostGIS 3.7,
SeaweedFS 4.52 (S3-compatible storage for Bronze) and Airflow 3.4 (LocalExecutor).

```sh
cp .env.example .env                       # then replace every change-me value
docker compose up -d                       # start
uv run python -m nyc_registry.smoke        # check that everything is reachable
docker compose stop                        # stop, keeping data
docker compose down -v                     # reset: delete containers and all local data
```

The smoke check exits 0 only if PostGIS is installed, the Bronze bucket accepts a write
and a read through the S3 API, every Airflow component is healthy and `dbt debug` passes.
It creates the Bronze bucket on first run.

| Service | Local address |
|---|---|
| PostgreSQL (project database `registry`) | `localhost:5432` |
| S3 API (SeaweedFS) | `http://localhost:8333` |
| Airflow UI and API | `http://localhost:8080` (no login locally) |

Airflow keeps its own metadata in a separate database (`airflow`) on the same server.
Ports and credentials come from `.env`.

### Pipeline

One command runs the whole pipeline (ADR 0010):

```sh
uv run python -m nyc_registry.pipeline
```

It collects every `approved` Source in the Source Registry (`src/nyc_registry/sources.toml`)
that is due under its refresh cadence, rebuilds Silver from Bronze, then runs `dbt deps` and
`dbt build`. It exits non-zero if any step fails; logs are JSON lines on stderr, with the
Source and run id. A run that finds nothing due fetches nothing and only rebuilds.

Where things land:

| What | Where |
|---|---|
| Fetch bytes (the original response) | Bronze bucket, key `<source_id>/sha256/<content hash>` |
| Fetch metadata (one row per Fetch) | `bronze.fetch` |
| One row per run and Source | `observability.pipeline_runs` |
| 2020 NTA polygons | `silver.nta_2020` (loaded by Python), exposed by the dbt model `silver.scope_nta` |

`bronze.fetch` rejects UPDATE, DELETE and TRUNCATE with a trigger: Bronze is append-only.

### dbt

The dbt project lives in `dbt/` and reads its connection, and the scope
(`SCOPE_NTA_CODES`), from the same environment variables. Load `.env` into your shell first (for example `set -a; . ./.env; set +a`
in a POSIX shell), then:

```sh
cd dbt
uv run dbt deps --profiles-dir .
uv run dbt debug --profiles-dir .
```

## Coding container

Coding sessions (an agent implementing tickets) run in a dev container that sees only
this repository (ADR 0011). The Holdout Scenarios repository, the host's credentials,
the host's `~/.claude` folder and the host's Docker are not available inside it.

1. On the host, put the fine-grained token scoped to this repository (#29) in
   `NYC_REGISTRY_GH_TOKEN` (a dedicated name, so a broader `GH_TOKEN` is never passed
   in by mistake). Never commit it.
2. Start the local environment on the host: `docker compose up -d`.
3. Start the container and open a shell in it with the devcontainer CLI:

       npx @devcontainers/cli up --workspace-folder .
       npx @devcontainers/cli exec --workspace-folder . bash

4. Inside the container, run `bash .devcontainer/verify-isolation.sh`. It must pass
   before any coding session starts. Then start Claude Code with `claude`; its login
   is kept in a Docker volume, not on the host. The agent skills plugin
   (`mattpocock-skills`, needed for the self-review in AGENTS.md) is installed there by
   `.devcontainer/post-create.sh` from the plugin marketplace, never copied from the host.

Only the CLI is supported for now: VS Code's "Reopen in Container" opens channels back
to the host (credential helper, IPC sockets) that the isolation check rejects.

Inside the container the services are reached through `host.docker.internal`, with
ports read from `.env` (`.devcontainer/container-env.sh`); confirmed on Docker Desktop
for Windows. The evaluator and scenario-author sessions run on the host, in the
Holdout Scenarios repository.

## Status

Phase 1: local infrastructure and one official Source end to end. See the [Phase 1 spec](https://github.com/ricmotta/nyc-residential-registry/issues/8).

- Plan: [`docs/project-plan.md`](docs/project-plan.md)
- Sources: [`docs/source-catalog.md`](docs/source-catalog.md)
- Decisions: [`docs/adr/`](docs/adr/)
- Glossary: [`GLOSSARY.md`](GLOSSARY.md) (domain terms, NYC data and maps)
