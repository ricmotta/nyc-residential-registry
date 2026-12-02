# AGENTS.md

## Language

Everything in this repository is in English: code, comments, commit messages,
issues, PRs and docs. The conversation with the owner may be in another language.

## Before you start

Read the ticket, `GLOSSARY.md` and the ADRs in `docs/adr/` that touch your area.
Use the glossary's terms.

## Checks

The project uses Python 3.12 and [uv](https://docs.astral.sh/uv/) (`uv.lock` pins every version). Install with `uv sync`, then run the same checks as CI:

- Lint: `uv run ruff check .`
- Format: `uv run ruff format --check .` (fix with `uv run ruff format .`)
- Types: `uv run mypy`
- Tests: `uv run pytest`

Lint includes ruff `banned-api` rules (TID251, in `pyproject.toml`): `boto3`/`botocore` only in `nyc_registry.storage`, `psycopg` only in `nyc_registry.db`, and `httpx` only in the collector HTTP client `nyc_registry.fetcher` (plus the one line marked `# noqa: TID251` in `nyc_registry.smoke`, removed with #15). If one fires, follow its message; that line is the only allowed `noqa: TID251`, so do not add another or a per-file ignore to get around a rule.

CI runs all four on every pull request and never calls a real data Source. The tests include end-to-end tests against PostgreSQL + PostGIS and SeaweedFS, so start the local environment first (`docker compose up -d`, below); CI starts the same Compose services. Each test uses its own schema and Bronze key prefixes and removes them afterwards, so it never touches real Bronze; recorded Source responses are replayed by a fake HTTP server (`tests/fake_http.py`, fixtures in `tests/fixtures/`). Add new commands here when they exist (for example `dbt build`).

Enable the pre-push hook once per clone with `git config core.hooksPath .githooks`. `.githooks/pre-push` runs the same four checks and blocks the push on the first failure (ADR 0010). It falls back to `python -m uv` (or `python3 -m uv`) when `uv` is not on PATH. CI stays the final gate; when a check is added here, add it to the hook and to CI too.

Local environment (Docker, see README): `docker compose up -d`, then `uv run python -m nyc_registry.smoke` must exit 0.

Pipeline (ADR 0010, what the evaluator runs): `uv run python -m nyc_registry.pipeline`. It collects every `approved` Source in the Source Registry (`src/nyc_registry/sources.toml`) that is due under its cadence, rebuilds each Source's Silver tables from Bronze, then runs `dbt deps` and `dbt build`; it exits non-zero on any failure and logs JSON lines to stderr. Tests and Airflow use its entry point `nyc_registry.pipeline.run_source`. Settings always come from environment variables (`.env`, copied from `.env.example`); never hard-code endpoints or credentials, and reach object storage only through the S3 API (ADR 0002).

Coding sessions run in the dev container (`.devcontainer/`, ADR 0011, see README). Run `bash .devcontainer/verify-isolation.sh` there first; if it fails, stop and report it instead of working outside the container. `gh` and `git` use only the scoped token (`NYC_REGISTRY_GH_TOKEN` on the host, `GH_TOKEN` inside); never ask for or fall back to the owner's login. Evaluator and scenario-author sessions run on the host.

## Conventions

- One branch and one PR per ticket. Never push to `main`.
- Commit prefixes: `feat`, `fix`, `docs`, `test`, `chore`.
- Tests first for parsers, normalizers and collectors.
- Every stored value carries its source and fetch date.
- Collectors are idempotent and retry with backoff.
- Unverified facts are marked "to confirm".
- Column names: Bronze keeps each Source's own field names; Silver and Gold use descriptive snake_case names, the same name for the same concept across models (for example `nta_code`, `borough_name`).
- Every stable surface and every Gold model has an enforced dbt contract (ADR 0010); internal Silver models need not.
- A PR that introduces a new domain term or NYC data acronym adds it to `GLOSSARY.md`.

## Delivery flow (ADR 0010)

- Every ticket starts with `Holdout: required` or `Holdout: not needed`. A `Holdout: required` ticket gets `ready-for-agent` only once its Holdout Scenarios are `confirmed`.
- Before opening a pull request, run the checks and self-review with the `mattpocock-skills:code-review` skill; put a one-line self-review summary in the PR body.
- After a failing Holdout Report, fix on the same branch using only the report lines, with at most 2 fix attempts. If it still fails, stop, label the ticket `ready-for-human` and comment what you tried.
- Changes to Terms Status, Owner Decisions or ADRs are never merged without the owner.

## Never

- Collect from a source whose terms status in `docs/source-catalog.md` is not
  `approved`. Only the owner sets `approved`.
- Modify or delete anything in Bronze. It is append-only.
- Fail silently: no bare `except`, no swallowed errors. Log and propagate.
- Add personal or employment-related information to the repository.
- Read, search or copy the Holdout Scenarios repository (`nyc-residential-registry-holdout`) from a coding session, by any tool including Bash or scripts, or guess its expected values. `.claude/settings.json` denies the common paths; discipline covers the rest (ADR 0010).
- Mark a Holdout Scenario `confirmed` or `retired`. Only the owner does.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for this repo (`gh` CLI). See `docs/agents/issue-tracker.md`.

### Triage labels

Default triage vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` at the root and ADRs in `docs/adr/`. See `docs/agents/domain.md`.
