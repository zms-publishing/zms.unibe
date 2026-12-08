# AGENTS.md

## Repository Overview

`zms.unibe` is a Python library that extends [ZMS](https://github.com/zms-publishing/ZMS) and [Zope](https://github.com/zopefoundation/Zope), and adds [FastAPI](https://fastapi.tiangolo.com) support. It powers the Web/Mobile Platform of the University of Bern (UniBE), but its `helpers` module is also usable as a standalone library in any Python project.

- **Package name:** `zms.unibe` (importable as `zms.unibe`, namespace package under `zms`)
- **Python:** 3.12+
- **Frameworks:** Zope 6 / ZMS 6 (optional, `[zope]` extra), FastAPI / Uvicorn (optional, `[fastapi]` extra)
- **Package/project manager:** [`uv`](https://docs.astral.sh/uv/)
- **License:** MIT

See [README.md](README.md) for end-user installation instructions, [EXAMPLES.md](EXAMPLES.md) for Helper Function usage examples, [TIMEZONES.md](TIMEZONES.md) for supported timezone names, and [dev/README.md](dev/README.md) for the Docker-based development environment and feature overview.

## Repository Layout

```
zms.unibe
├── pyproject.toml          # package metadata, extras, console scripts
├── Dockerfile.zope          # builds the Zope/ZMS CMS image
├── Dockerfile.fastapi       # builds the FastAPI headless image
├── compose.yaml             # multi-container dev environment (zope, fastapi, memcached, redis, postgresql)
├── dev/                     # dev-only bootstrap project (uv workspace), local editable checkouts of Zope/ZMS go here
├── tests/                   # pytest test suite
└── src/zms/unibe/
    ├── helpers/              # standalone helper functions (datetime, string, system, DotDict, MockDecorator)
    ├── fastapi/              # FastAPI app entrypoints (app.py, main.py) and endpoint modules (mobileapp, zmscontent)
    ├── foundation/           # core content object SQLModels/schemas (ZMSBase, ZMSSite, ZMSFolder, ZMSDocument, ...)
    ├── agenda/ announcements/ contacts/ datatables/ formulator/ layouts/ mobileapp/ teasers/ uniaktuell/
    │                         # domain modules, each with schemas/ (Pydantic) and sqlmodels/ (SQLModel ORM)
    ├── patches/              # monkey patches + RestrictedPython security assertions, enabled via site.zcml
    ├── conf/                 # Zope app-server config (zope.conf, zope.ini, zodb-*.conf, *.zcml)
    ├── alembic/              # SQL schema migrations (see its own README)
    ├── utils/                # zms2sql CLI, zope context/update utilities, db.py, dependencies.py, enums.py
    └── tasks/ maintenance/   # cron/scheduled task configuration, scheduler registry
```

## Setting Up a Development Environment

The project uses `uv` as package/project manager. Two main workflows exist:

**A) Standalone helper-function use (no Zope needed):**
```bash
uv add git+https://github.com/zms-publishing/zms.unibe
```

**B) Full local dev environment (Zope/ZMS + FastAPI via Docker Compose):**
```bash
git clone https://github.com/zms-publishing/zms.unibe.git
cd zms.unibe/dev
git clone https://github.com/zopefoundation/Zope.git
git clone https://github.com/zms-publishing/ZMS.git
docker compose build --no-cache
docker compose up --watch
```
This mounts `./src` into the containers and watches for file changes; see `develop.watch` in [compose.yaml](compose.yaml). Zope/ZMS ZMI is served at http://127.0.0.1:8088/manage, FastAPI docs at http://127.0.0.1:5055/v1/docs and /v3/docs.

> **Note:** Tests involving Zope/ZMS/FastAPI integrations require those optional extras installed; the Helper Functions tests do not.

## Running Tests

```bash
pytest tests/
```

Run a single test file:
```bash
pytest tests/test_datetime.py
```

## Linting

No lint configuration (ruff/flake8 sections) is currently defined in `pyproject.toml`. If adding one, prefer `ruff` and keep configuration local to `pyproject.toml`.

## Conventions

- Helper functions in `src/zms/unibe/helpers/` must remain usable from `RestrictedPython` contexts (`py`, `zpt`, `dtml` scripts) — avoid introducing dependencies or constructs incompatible with that sandbox. Changes there should also be reflected in [EXAMPLES.md](EXAMPLES.md) with runnable, doctest-style snippets.
- Domain modules pair a `schemas/` package (Pydantic, for FastAPI request/response models) with a `sqlmodels/` package (SQLModel, mirroring ZMS/ZODB content objects into SQL) — follow this pairing when adding a new domain module.
- Zope application-server configuration lives in `src/zms/unibe/conf/`; it is synced into the dev containers and should not hardcode environment-specific values.
- Monkey patches and security assertions belong in `src/zms/unibe/patches/` and are opt-in via the `site.zcml` include shown in [README.md](README.md)/[EXAMPLES.md](EXAMPLES.md).
- Console scripts (`zms2sql`, `update-zope-constraints`) are declared under `[project.scripts]` in `pyproject.toml`; keep their entry points (`zms.unibe.utils.zms2sql.cli:main`, `zms.unibe.utils.zope.update:main`) in sync with any module moves.
- Use the pinned dependency sets in `dev/pyproject.toml` (`constraint-dependencies`, generated via `update-zope-constraints`) rather than hand-editing versions when working against a specific Zope release.
