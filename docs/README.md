# Documentation Index

Start here. This index covers both the backend licensing API (`backend/`)
and the desktop client (`trackit_v43_final_patched/`).

## Engineering workflow

- [`CONTRIBUTING.md`](../CONTRIBUTING.md) — the permanent development
  workflow for this repository: branching, architecture-review process,
  the non-negotiable layering rules, testing requirements, and the
  merge process. **Read this before opening any PR.**
- [`.github/ISSUE_TEMPLATE/`](../.github/ISSUE_TEMPLATE/) — Feature
  Request, Bug Report, and Architecture Discussion templates.
- [`.github/PULL_REQUEST_TEMPLATE.md`](../.github/PULL_REQUEST_TEMPLATE.md) —
  the required PR template (Purpose, Architecture impact, Files changed,
  Tests added, Manual verification, Breaking changes, Rollback plan).

## Architecture & operations

- [`LICENSING_ARCHITECTURE.md`](LICENSING_ARCHITECTURE.md) — full system
  design: component responsibilities, activation lifecycle, revalidation
  flow, background services, offline/cache behavior, machine
  fingerprinting, secure storage, grace-period behavior, the update
  checker, error handling, sequence diagrams, extension points, a
  production deployment checklist, troubleshooting guide, security
  considerations, known limitations, and the future roadmap.
- [`PRODUCTION_READINESS_REPORT.md`](PRODUCTION_READINESS_REPORT.md) —
  current release status: what's production-ready, remaining technical
  debt, and any critical blockers, with recommended priorities.

## Component-level docs

- [`../backend/README.md`](../backend/README.md) — backend setup, local
  dev, and deployment notes.
- [`../trackit_v43_final_patched/README.md`](../trackit_v43_final_patched/README.md) —
  desktop client setup and build notes.
- [`../trackit_v43_final_patched/USER_GUIDE.md`](../trackit_v43_final_patched/USER_GUIDE.md) —
  end-user guide.
- [`../trackit_v43_final_patched/docs/HOW_TO_CREATE_MODULE.md`](../trackit_v43_final_patched/docs/HOW_TO_CREATE_MODULE.md) —
  how to add a new desktop module.
- [`../TrackIt_v43_ProjectContext_v10.md`](../TrackIt_v43_ProjectContext_v10.md) —
  historical developer context doc for the desktop app predating the
  licensing system (still accurate for the modules it covers; superseded
  by `LICENSING_ARCHITECTURE.md` for anything licensing-related).
