# Contributing to TrackIt

This document is the permanent engineering workflow for this repository —
the backend licensing API (`backend/`) and the desktop client
(`trackit_v43_final_patched/`). It codifies the process this project has
followed since its first commit and is binding for all future work,
by any contributor, human or AI.

See also: [`docs/LICENSING_ARCHITECTURE.md`](docs/LICENSING_ARCHITECTURE.md)
for the system's architecture,
[`docs/PRODUCTION_READINESS_REPORT.md`](docs/PRODUCTION_READINESS_REPORT.md)
for current known limitations, and
[`docs/ENGINEERING_REPORT_TEMPLATE.md`](docs/ENGINEERING_REPORT_TEMPLATE.md)
for the report every milestone-level Pull Request includes.

---

## 1. Branching

- **Never commit directly to `main`.** `main` is always releasable and
  reflects only reviewed, approved, merged work.
- Every change starts from a feature branch off `main`:
  - `feature/<short-description>` — new functionality
  - `fix/<short-description>` — bug fixes
  - `docs/<short-description>` — documentation-only changes
  - `chore/<short-description>` — tooling, dependency, CI changes with no
    behavior impact
- Branch names are short, hyphenated, and describe the *outcome*, not the
  ticket number (e.g. `feature/update-checker-ui`, not `feature/issue-42`).

## 2. Before writing any code

- **Explain the architecture before implementing.** State which layer(s)
  the change touches, what it depends on, and how it fits the existing
  design — before opening an editor. If the change is small and obviously
  additive (a new test, a docs fix), a one-line note is enough; anything
  that touches orchestration logic, adds a new component, or changes a
  public interface needs a short design explanation first.
- **Wait for approval before making architectural changes.** "Architectural"
  means: a new abstraction, a new dependency, a change to which layer owns
  a decision, or anything that deviates from an already-agreed design. Pure
  bug fixes and additive, backward-compatible changes don't need a design
  review, but should still be explained in the PR description.
- If a genuine defect or design gap is discovered while working on
  something else, **stop and explain it before fixing it** — don't bundle
  an unrelated architectural change into an unrelated PR.

## 3. Architecture rules (non-negotiable)

These are the load-bearing principles this codebase has followed since
Phase 1. A PR that violates one of these should not be merged without an
explicit, reasoned exception documented in the PR description.

- **Repositories are persistence-only.** No business logic, no decisions,
  no validation beyond what the database itself enforces. If a repository
  method needs an `if`, ask whether that `if` belongs in a service instead.
- **Business logic lives in services (backend) or managers (desktop) only.**
  `ActivationService`, `LicenseService`, etc. on the backend; `LicenseManager`
  on the desktop. Endpoints and UI code call into these and act on what
  they return — they don't make licensing/business decisions themselves.
- **`LicenseManager` is the desktop's only orchestration layer.** Nothing
  else (`BackgroundServices`, `ValidationScheduler`, `UpdateChecker`,
  `ActivationClient`, any UI code) decides tier, trust, or grace period.
- **Maintain dependency injection.** New components take their
  dependencies through `__init__`, not through a module-level import of a
  live singleton. `core.licensing.license` is an existing, grandfathered
  singleton — it is not a pattern to imitate for anything new.
- **Dependency direction only flows one way**: endpoints → services →
  repositories → database; UI → managers → transport/storage. Nothing
  lower ever imports from something above it. `core/licensing.py` is never
  modified by anything in `core/license_client/`.
- **No unnecessary abstractions.** Don't add a new interface, config flag,
  or generic mechanism for a need that doesn't exist yet. Three similar
  lines beat a premature abstraction.

## 4. Testing

- **Every change gets a test.** A bug fix gets a regression test that
  fails without the fix. A new capability gets tests covering its normal
  path and its realistic failure modes. UI-only changes with no existing
  Tkinter test harness are the one accepted exception — those are verified
  manually (see below) and that verification is described in the PR.
- **Run the complete desktop and backend test suites before every merge** —
  not just the tests for the file you changed. From the repo root:

  ```bash
  cd backend && python -m pytest -q
  cd ../trackit_v43_final_patched && python -m pytest -q
  ```

  Both must be 100% green. A merge with a single failing or skipped test
  is not acceptable, including tests unrelated to your change — a
  regression anywhere is still a regression.
- Prefer real dependencies over mocks where mocking wouldn't prove
  anything real (DPAPI, WMI, the actual signature-verification round trip)
  — this project has repeatedly found real bugs this way that mocks would
  have hidden. Use fakes for orchestration-layer unit tests
  (`LicenseManager`, `ValidationScheduler`, etc.) where isolating the
  logic under test is the actual goal.

## 5. Manual verification

- **Verify behavior manually for anything user-facing** — a UI change, a
  new endpoint's actual request/response shape, an installer/build change.
  Automated tests prove the code is correct; manual verification proves
  the *feature* is correct.
- For desktop changes touching licensing: run the real flow against a
  locally running backend, using an isolated `%APPDATA%` directory (never
  the real installed license) and a throwaway Ed25519 keypair for test
  license keys — never the real production signing key.
- For anything touching packaging: a real `python build.py --run` and a
  launch of the frozen exe, not just spec generation. Interpreted-source
  behavior and frozen-exe behavior have diverged before (missing
  PyInstaller hidden imports) and will again.
- Describe exactly what you did and what you observed in the PR — "tested
  locally" is not manual verification; the steps and the actual result are.

## 6. Committing

- Conventional commit messages: `feat:`, `fix:`, `docs:`, `refactor:`,
  `test:`, `chore:` prefix, imperative mood, short summary line, body
  explaining *why* when it isn't obvious from the diff.
- Small, reviewable commits over one giant commit — but don't split a
  single logical change across commits just for the sake of it.
- Never commit secrets, API keys, license signing keys, certificates,
  `.env` files, local databases, caches, virtual environments, or build
  artifacts. `.gitignore` covers the known cases — if you're about to
  commit something that looks like it might be sensitive, stop and check
  its actual contents first, regardless of the filename.

## 7. Pushing and merging

- **Push the feature branch first.** Never merge locally and push `main`
  directly.
- Open a Pull Request using the repository's PR template — Purpose,
  Architecture impact, Files changed, Tests added, Manual verification
  performed, Breaking changes, Rollback plan. All sections filled in, not
  left as placeholders.
- **Wait for explicit approval before merging into `main`.** This applies
  regardless of how confident the change feels — the review step is not
  optional, including for documentation-only changes.
- After merge, delete the feature branch. `main` should only ever
  accumulate merge commits (or a clean fast-forward/rebase, per the
  repository owner's preference at merge time) — never direct commits.

## 8. Issues

Use the repository's issue templates
(`.github/ISSUE_TEMPLATE/`) — Feature Request, Bug Report, or Architecture
Discussion. Pick Architecture Discussion for anything that would require
an exception to §3 above, *before* opening an implementation PR.
