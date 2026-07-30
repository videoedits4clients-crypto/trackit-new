## Purpose

<!-- What does this PR do, and why? Link the issue it closes, if any. -->

## Architecture impact

<!-- Does this introduce a new component, change which layer owns a
     decision, add a dependency, or otherwise touch the principles in
     CONTRIBUTING.md §3? If yes, link the Architecture Discussion issue
     where this was agreed. If no architectural change, say so explicitly. -->

## Files changed

<!-- Brief, grouped summary -- not a restatement of the diff. E.g.:
     - `core/license_client/manager.py` -- added X
     - `tests/test_license_manager.py` -- N new tests covering X -->

## Tests added

<!-- What's newly covered, and why those cases. If no tests were added,
     explain why (e.g. UI-only change with no Tkinter test harness --
     see CONTRIBUTING.md §4). -->

- [ ] Full desktop suite run locally (`cd trackit_v43_final_patched && python -m pytest -q`) -- all passing
- [ ] Full backend suite run locally (`cd backend && python -m pytest -q`) -- all passing

## Manual verification performed

<!-- What you actually did and what you actually observed -- not
     "tested locally". For licensing-flow changes: confirm an isolated
     %APPDATA% and a throwaway signing key were used, never the real
     installed license or the production private key. -->

## Breaking changes

<!-- None, or describe exactly what breaks and who/what is affected. -->

## Rollback plan

<!-- How to revert this cleanly if it causes a problem after merge --
     e.g. "revert this merge commit, no data migration to undo" or
     specific steps if a migration/config change needs manual reversal. -->

---

- [ ] I have explained the architecture/approach before implementing (or this is a non-architectural change)
- [ ] I have not merged this myself -- waiting for explicit approval
