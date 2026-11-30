# Technical terms

Plain explanations of the acronyms and technical words used in this project, one or two sentences each. Domain terms (Source, Claim, Tax Lot, Building, Holdout Scenario and so on) are defined in [`GLOSSARY.md`](../GLOSSARY.md), not here.

When a pull request introduces a new technical term, add it here in the same pull request.

## New York City data

**BBL (Borough, Block, Lot)**: the city's ten-digit ID for a Tax Lot: one digit for the borough, five for the block, four for the lot.

**BIN (Building Identification Number)**: the city's seven-digit ID for a single building. One Tax Lot can hold several BINs.

**DCP (Department of City Planning)**: the city agency that publishes PLUTO, PAD and the NTAs.

**DOB (Department of Buildings)**: the city agency that issues building permits; its job filings tell us when a building changed.

**NTA (Neighborhood Tabulation Area)**: an official set of neighborhood-sized areas drawn by DCP for statistics. We use the 2020 version to define our scope: MN0701, MN0702 and MN0703 (Upper West Side) and QN0201 (Long Island City) (ADR 0009).

**NYC Open Data**: the city's public data portal. It runs on Socrata, which gives each dataset an ID such as `9nt8-h7nd` (the 2020 NTAs) and an API to download it.

**PAD (Property Address Directory)**: DCP's list of valid addresses and the BBL and BIN each one belongs to. We use it to match an address to a Building.

**PLUTO (Primary Land Use Tax Lot Output)**: DCP's dataset with one row per Tax Lot: floors, units, year built, area, land use and more. Our first full Source.

## Maps and geometry

**Footprint**: the outline of a building as seen from above, drawn as a polygon on a map.

**Geometry**: a shape stored in the database: a point, a line or a polygon.

**PostGIS**: an extension that teaches PostgreSQL to store and query geometries, for example "which NTA contains this point?".

**SRID (Spatial Reference ID)**: the number that says which coordinate system a geometry uses. SRID 4326 is plain latitude and longitude, as in GPS. Geometries with different SRIDs must be converted before they can be compared.

## Data layers and modeling

**Bronze, Silver, Gold (medallion layers)**: the three stages data goes through. Bronze keeps exactly what each Source sent and is never changed. Silver holds cleaned, matched data. Gold holds the final, resolved registry. Silver and Gold can always be rebuilt from Bronze (ADR 0001).

**Data Vault**: a way to model data with three kinds of tables: hubs (one row per real-world thing, such as a Building), satellites (that thing's values over time, per Source) and links (relations between hubs). We use a light version in Silver (ADR 0003).

**dbt**: the tool that turns SQL files into tables and views in the database and tests them. A dbt model is one such SQL file; `dbt build` runs and tests them all.

**dbt seed**: a small CSV file kept in Git that dbt loads as a table. We use seeds for Owner Decisions.

**Elementary**: a dbt add-on that watches data over time (volumes, freshness, test history) and reports anomalies.

**Idempotent**: running something twice gives the same result as running it once. Our collectors must be.

## Collection

**API (Application Programming Interface)**: a documented way for programs to ask a website for data, usually as JSON.

**Backoff**: waiting longer after each failed request before trying again, so a struggling site is not flooded.

**Circuit breaker**: after too many failures in a row, stop calling a site for a while instead of retrying forever.

**Conditional request**: a request that says "send it only if it changed since the copy I have", using the `ETag` or `Last-Modified` values from the previous answer.

**Content-Signal**: a line some sites add to `robots.txt` to say how their content may be used, for example `ai-input=no` (do not send it to an AI model).

**Playwright**: a tool that drives a real browser from code; the last step of our collection ladder (ADR 0006).

**Retry-After**: a header a site sends to say how long to wait before asking again.

**robots.txt**: a file at the root of a website that says which pages automated clients may visit.

**User-Agent**: the name a program sends with each request to say who it is. Ours is `nyc-residential-registry/<version>`.

## Storage and infrastructure

**Airflow**: the tool that schedules and runs our pipelines. Each pipeline is a DAG (a list of steps and their order).

**Docker, container, image**: an image is a packaged, ready-to-run environment; a container is a running copy of it. Docker runs them.

**Docker Compose**: a file (`docker-compose.yml`) that starts several containers together with one command: `docker compose up -d`.

**Dev container**: a container set up for writing code. Our coding sessions run in one that sees only this repository (ADR 0011).

**Docker volume**: storage managed by Docker that survives when a container is recreated; `docker compose down -v` deletes it.

**PostgreSQL**: the database that holds Silver, Gold and the metadata of every Fetch (ADR 0002).

**S3 API**: the standard way to store and read files ("objects") in "buckets", created by Amazon S3. Our code uses only this API, so storage can be swapped.

**SeaweedFS**: the open-source program that provides the S3 API on this machine; it holds Bronze locally.

**Smoke check**: a quick test that every part of the local environment answers (`uv run python -m nyc_registry.smoke`).

## Code and quality

**CI (Continuous Integration)**: checks that GitHub runs automatically on every pull request; a pull request cannot merge while they fail.

**Fixture**: a saved, real example (such as a recorded web response) that tests use instead of calling the real Source.

**mypy**: checks that the Python code's types are consistent.

**pre-push hook**: a script Git runs before every `git push`; ours runs the same checks as CI.

**pydantic**: a Python library that checks each record against rules (types, required fields, "floors > 0") before it enters Silver.

**pytest**: the tool that runs our Python tests.

**ruff**: checks the code's style and some rules of ours (lint) and formats it.

**TDD (Test-Driven Development)**: write a failing test first, then the code that makes it pass.

**Tracer bullet**: a first, thin version that goes through every layer end to end, to prove the path works before adding detail (ticket #11).

**uv**: installs Python and the project's packages at the exact versions pinned in `uv.lock`, and runs commands with them (`uv run ...`).

## Working on GitHub

**ADR (Architecture Decision Record)**: a short document that records one important decision and why it was made. They live in `docs/adr/`.

**Branch protection**: GitHub rules on `main`: changes arrive only through pull requests with CI passing.

**Fine-grained token**: a GitHub access key limited to chosen repositories and permissions. The coding container uses one that reaches only this repository.

**Pull request (PR)**: a proposed change on its own branch, reviewed and checked before it is merged into `main`.

**Rebase**: replaying a branch's commits on top of the latest `main`, so the history stays a straight line.
