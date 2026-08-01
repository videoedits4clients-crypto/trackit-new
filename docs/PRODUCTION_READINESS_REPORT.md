# TrackIt Licensing System — Production Readiness Report

*Release-candidate review. Companion document: [`LICENSING_ARCHITECTURE.md`](LICENSING_ARCHITECTURE.md).*

---

## ✅ Production-ready

- **License key authenticity** — Ed25519 signature verification, independently implemented and verified on both the desktop (local, `core/licensing.py`, unmodified, 15 tests) and the backend (`license_signature.py`, gates `/activations` before any DB work).
- **Activation lifecycle** — device-limit / blacklist / status / expiry enforcement, atomic race-free device-slot allocation, full audit trail (`activations` + `license_events`).
- **Offline resilience** — two-tier grace period (7-day soft / 30-day hard), verified live across reachable, unreachable, and hard-limit-exceeded scenarios; startup never blocks on the network (~0.5–0.6s constructed, confirmed empirically in every tested scenario).
- **Clock-tamper resistance** — two independent witnesses (cache file + registry), both must be defeated to erase the trail.
- **Local storage security** — DPAPI-encrypted cache, user-account-scoped, tamper-evident.
- **Machine fingerprinting** — stable, hash-only (no raw hardware data ever transmitted/logged), COM-threading bug found and fixed, now memoized per the module's own documented design.
- **Background services** — single daemon thread, backoff on real network failure, clean bounded shutdown, verified under genuine concurrent load (scheduled + user-initiated calls against the same lock).
- **UI integration** — fully threaded off the Tk main thread, responsive throughout every network operation, dedicated dialogs for device-limit/expired/blacklisted/already-released cases.
- **Packaging** — real PyInstaller build verified end-to-end (not just spec generation); the frozen exe completed a genuine activate → background-revalidate cycle against a live backend.
- **Test coverage** — 151 desktop tests, 113 backend tests, all green, zero known regressions.
- **Layering & dependency direction** — repositories persist, services orchestrate, endpoints translate; `LicenseManager` is the sole desktop orchestrator; UI holds no business logic; confirmed via a full reverse-import sweep (zero violations found).
- **Documentation** — every public class/function in the licensing-critical path now has a docstring; module-level docs updated to match current, not historical, behavior.
- **Update checker UI** (Milestone G) — mandatory updates get a dismissible-but-recurring modal dialog; optional updates get a toast; verified live against a real backend for all three outcomes (mandatory/optional/none), including confirming the dialog's open/close guard actually tracks a real Toplevel window's lifecycle, not just the call that creates it.

## ⚠ Remaining technical debt

- No rate limiting on `/activations`.
- No self-service "list my other devices" endpoint for device-limit resolution.
- `ALLOWED_ORIGINS=*` (low risk today, no browser-based admin frontend exists).
- No code-signing certificate configured in the environment used to build/verify this project — installer signing is currently skipped, not failing.
- One small duplicated constant (`core/app.py`'s `_FREE_TIER_MODULES`, mirroring `core/licensing.py`'s private `_TIER_MODULES["free"]`) — deliberate, to avoid touching the one file this whole project keeps untouched.

## 🚨 Critical blockers

- **The backend's entire admin API has no authentication.** `/customers`, `/licenses`, `/machines`, `/blacklist`, `/app-versions`, `/license-events`, `/stats` accept requests from anyone who can reach the backend URL. This exposes customer PII and lets anyone manipulate licenses/devices. **Must be resolved (or the backend kept off the public internet) before any public commercial launch.** The fix seam (`AuthPlaceholderMiddleware`) is already correctly wired in; only the auth scheme itself needs designing and implementing.

## Recommended priorities before public release

1. Design and implement admin API authentication. *(Blocking.)*
2. Decide whether the backend goes fully public or stays behind a private network/VPN for the interim, if #1 isn't done first.
3. Add rate limiting to `/activations`.
4. Configure a real code-signing certificate and run one full clean-environment installer walkthrough.
5. Everything else in "Remaining technical debt" — non-blocking, address opportunistically.
