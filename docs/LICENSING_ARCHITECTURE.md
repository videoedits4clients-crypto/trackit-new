# TrackIt Licensing System — Developer Architecture Guide

*Covers the backend licensing API (`backend/`) and the desktop licensing
client (`trackit_v43_final_patched/core/license_client/` +
`core/licensing.py`). Written at the end of the project's release-candidate
milestone; reflects the system as actually built and verified, not a plan.*

---

## 1. Architecture overview

Two codebases meet at one HTTP contract:

```mermaid
flowchart LR
    subgraph Desktop["TrackIt Desktop (Tkinter)"]
        Lic["core/licensing.py<br/>(local Ed25519 verify)"]
        LM["LicenseManager<br/>(orchestration)"]
        AC["ActivationClient<br/>(HTTP transport)"]
        Cache["LicenseCache<br/>(DPAPI-encrypted)"]
        FP["MachineFingerprint"]
        BG["BackgroundServices<br/>(ValidationScheduler + UpdateChecker)"]
        UI["SettingsUI<br/>(License card + banner)"]

        Lic --> LM
        LM --> AC
        LM --> Cache
        LM --> FP
        BG --> LM
        UI --> LM
    end

    subgraph Backend["FastAPI Backend"]
        EP["/activations endpoints"]
        Sig["license_signature.py<br/>(Ed25519 verify)"]
        Svc["ActivationService"]
        Repo["Repositories"]
        DB[(SQLite / Postgres)]

        EP --> Sig
        EP --> Svc
        Svc --> Repo
        Repo --> DB
    end

    AC -- "HTTPS, X-Request-ID" --> EP
```

**Guiding principles** (established across the project's milestones, held
throughout):

1. **`LicenseManager` is the only orchestration layer** on the desktop.
   Nothing else — not the UI, not `BackgroundServices`, not
   `UpdateChecker`, not `ActivationClient` — decides tier, trust, or grace
   period.
2. **`ActivationClient` is a dumb, stateless transport.** One HTTP call
   in, one typed result or exception out. No retry, no caching, no
   grace-period math.
3. **Every component is independently testable** with fakes; only
   `core/app.py` wires real instances together.
4. **Dependency injection over global singletons** for everything new;
   `core.licensing.license` (an existing singleton) is wrapped, not
   imitated.
5. **`core/licensing.py` is never modified.** It keeps its own 15 tests
   green, untouched, for the life of this project. Every new capability
   is additive, built *around* it (`restrict_to()` is its one public
   escape hatch, used for grace-period module gating).
6. **All networking is off the Tk thread**, marshalled back via
   `root.after(0, ...)`.
7. **Backend: repositories persist, services decide, endpoints translate.**
   No layer reaches past the one below it.

---

## 2. Component responsibilities

### Backend (`backend/app/`)

| Component | Responsibility |
|---|---|
| `core/license_signature.py` | Ed25519-verifies a license key's signature and decodes its payload. Does **not** check tier/status against the DB — that's `License.tier`/`status`, the sole source of truth. |
| `services/activation_service.py` | The one orchestrator for activation: signature → license exists → not blacklisted → status ACTIVE → not expired → atomic device-slot allocation → persist. |
| `repositories/*` | Persistence only — no business rules. `LicenseRepository.try_allocate_device_slot()` is a single atomic guarded `UPDATE`, race-free under concurrent activations. |
| `api/v1/endpoints/*` | Thin translation from HTTP to service calls and back to the `{"success", "data"/"error"}` envelope. |
| `core/security.py` | `AuthPlaceholderMiddleware` — a no-op seam for future admin-API authentication (see §16, Known Limitations). Unrelated to license-key verification, which is separate and already implemented. |

### Desktop (`trackit_v43_final_patched/core/`)

| Component | Responsibility |
|---|---|
| `licensing.py` | Local-only Ed25519 verification of the `license.dat` file. Unmodified throughout this project. |
| `license_client/manager.py` | `LicenseManager` — the sole orchestrator. Combines `licensing.py` + `ActivationClient` + `LicenseCache` + `MachineFingerprint` into two read paths (`get_effective_state()`, `revalidate()`) plus `activate()`/`release()`/`get_banner_state()`. |
| `license_client/activation_client.py` | Thin HTTP transport: `activate()`, `release()`, `check_latest_version()`. |
| `license_client/cache.py` | `LicenseCache` — encrypted local snapshot of the last known server state. |
| `license_client/secure_storage.py` | DPAPI encrypt/decrypt, scoped to the current Windows user account. |
| `license_client/machine_fingerprint.py` | Stable SHA-256 hash from hardware/OS identifiers (WMI + registry), computed once per process and cached. |
| `license_client/clock_witness.py` | Pure "is this clock plausible" comparison backing the registry half of the clock-tamper witness. |
| `license_client/backoff.py` | `BackoffPolicy` — pure attempt-count → delay function. |
| `license_client/validation_scheduler.py` | Decides *when* to call `LicenseManager.revalidate()`; drives backoff off `EffectiveState.network_ok`. |
| `license_client/update_checker.py` | Decides *when* to call `check_latest_version()`; compares versions (handles the legacy bare-integer format). |
| `license_client/background.py` | `BackgroundServices` — one daemon thread ticking whichever jobs are due. |
| `core/app.py` | Constructs the shared `LicenseManager` + `BackgroundServices` once; applies the grace-period module-gating downgrade at startup; bridges background-thread results onto the Tk thread. |
| `modules/settings/ui.py` | Presentation only — renders `LicenseManager`'s state, runs its calls on background threads, shows dialogs keyed off error codes. |

---

## 3. Activation lifecycle

```mermaid
sequenceDiagram
    actor User
    participant UI as Settings UI
    participant LM as LicenseManager
    participant FP as MachineFingerprint
    participant AC as ActivationClient
    participant BE as Backend

    User->>UI: pastes key, clicks Activate
    UI->>LM: activate(key)  [background thread]
    LM->>LM: core.licensing.License.activate() -- local Ed25519 verify
    Note over LM: Only proceeds to the network if the local<br/>signature is genuinely valid.
    LM->>FP: get()  (computed once, cached)
    FP-->>LM: fingerprint hash
    LM->>AC: activate(key, fingerprint, hardware info)
    AC->>BE: POST /api/v1/activations
    BE-->>AC: 200 {activated, machine_id, license:{...}}
    AC-->>LM: ActivationResult
    LM->>LM: LicenseCache.save(result, now()) + registry witness write
    LM-->>UI: EffectiveState (network_ok=True)  [marshalled to Tk thread]
    UI-->>User: "License activated -- PRO edition", offer restart
```

First-time activation **requires connectivity** — there is no prior cache
to fall back to. A `NetworkError` here raises
`ActivationRequiresConnectivityError`, a distinct type from a routine
`revalidate()`'s network failure (which falls back to cache instead).

Business rejections (`blacklisted`, `license_status_invalid`,
`license_expired`, `device_limit_reached`, `license_not_found`,
`invalid_signature`) propagate as `ActivationError(code, message,
status_code)` and are routed to specific dialogs
(`modules/settings/license_dialogs.py`) keyed off `code` — never a generic
"something went wrong."

---

## 4. Revalidation flow

`ValidationScheduler` calls `LicenseManager.revalidate()` on its own
schedule (default every 12h) or on a manual retry. `revalidate()`:

```mermaid
flowchart TD
    Start(["revalidate() called"]) --> Valid{"local license valid?"}
    Valid -- No --> Free1["return free, no_local_license"]
    Valid -- Yes --> Rollback{"clock rolled back?<br/>(cache file OR registry witness)"}
    Rollback -- Yes --> Discard["discard cached trust"]
    Rollback -- No --> SoftCheck
    Discard --> SoftCheck{"within soft grace<br/>(7 days)?"}
    SoftCheck -- Yes --> SkipNet["skip network, touch witnesses,<br/>return cached state<br/>(network_ok=None)"]
    SoftCheck -- No --> Live["attempt live activate() call"]
    Live -- "NetworkError,<br/>within hard limit (30d)" --> StaleCache["trust stale cache<br/>(network_ok=False)"]
    Live -- "NetworkError,<br/>past hard limit" --> Free2["return free, free_fallback<br/>(network_ok=False)"]
    Live -- "ActivationError<br/>(business rejection)" --> Revoked["persist rejection,<br/>return free, revoked<br/>(network_ok=True)"]
    Live -- Success --> Fresh["save fresh cache,<br/>return cached state<br/>(network_ok=True)"]
```

`network_ok` (on `EffectiveState`) is what lets `ValidationScheduler` tell
"the network is unreachable, back off" apart from "everything's fine" —
`None` means no live attempt was made this call, `True` means a live call
completed (including an authoritative business rejection — the
round-trip itself succeeded), `False` means the live attempt raised
`NetworkError`.

The whole sequence runs inside `LicenseManager`'s single internal lock, so
a scheduled background revalidation and a user-initiated action (Activate,
Release) can never interleave and corrupt the cache.

---

## 5. Background services

One daemon thread (`BackgroundServices`), `SmartTracker`-shaped (matching
the app's existing background-thread precedent): a `_running` flag, a
fixed tick interval (default 60s), ticking whichever injected jobs are
due. Two jobs today:

- **`ValidationScheduler`** — see §4. Backs off (`BackoffPolicy`:
  exponential, jittered, capped at ~1h) after a real network failure;
  resumes normal cadence otherwise.
- **`UpdateChecker`** — checks `GET /versions/latest` once a day, compares
  against the running version (`_parse_version`/`_compare` handle the
  legacy bare-integer format, e.g. `"43"`, correctly — a naive string
  comparison would wrongly treat `"43" < "9"`). Never backs off — an
  unreachable update endpoint isn't urgent.

One job's exception is caught and logged; it never stops the loop or
blocks the other job's turn that tick. `stop()` uses a `threading.Event`
so shutdown interrupts an in-progress tick-sleep immediately rather than
waiting out the full interval.

`core/app.py` wraps `ValidationScheduler` in a small `_RevalidationBridge`
that marshals each tick's result onto the Tk thread before bus-emitting
`license.revalidated` — `ValidationScheduler`/`LicenseManager` stay
entirely bus/Tk-agnostic; this bridge is the only coupling point, and it's
kept local to `core/app.py` as app-wiring glue, not reusable library code.

---

## 6. Offline / cache behaviour

There is **no server-issued session token** — `POST /activations` is a
stateless per-call check. What's cached locally
(`core/license_client/cache.py`, DPAPI-encrypted) is a *snapshot of the
last server response*, plus two timestamps:

- **`last_validated_at`** — the last time a live call actually succeeded.
  Grace-period math is measured from this.
- **`last_observed_at`** — updated on *every* check that persists
  anything, online or offline. This is the clock-tamper witness (§8).

`get_effective_state()` (pure, local-only, never touches the network) is
what makes "startup never blocks on network" true — confirmed empirically
across every launch scenario tested (~0.5–0.6s regardless of cache
staleness or backend reachability).

---

## 7. Machine fingerprint generation

`MachineFingerprint.get()` hashes (SHA-256):

1. **`MachineGuid`** (`HKLM\SOFTWARE\Microsoft\Cryptography`) — the
   primary signal. Changes on a Windows reinstall (intentional: a
   reinstalled OS is treated as a new machine).
2. **`Win32_Processor.ProcessorId`** and **`Win32_DiskDrive.SerialNumber`**
   (via WMI, `win32com.client`) — layered on top when available and
   non-placeholder (`"Default string"` and similar SMBIOS placeholders
   are filtered so they never get hashed as if they were real, unique
   data).

Only the resulting hash is ever transmitted or logged — never the raw
identifiers.

**Two real bugs found and fixed during this project, worth knowing:**

- **COM apartment-threading** (Milestone C): `win32com.client.GetObject`
  requires COM initialized on the calling thread. It's implicit on the
  main thread but not on `BackgroundServices`' daemon thread — without
  `pythoncom.CoInitialize()`/`CoUninitialize()` around the WMI calls, the
  *same physical machine* produced a *different* fingerprint depending on
  which thread asked, and the backend recorded it as a second device.
  Fixed in `get()`.
- **No caching, contradicting documented design** (Milestone F audit):
  `get()` originally re-ran both WMI queries + the registry read on every
  call. Now memoized on the instance after the first call (hardware
  identifiers don't change at runtime).

---

## 8. Secure storage & clock-tamper witness

**`SecureStorage`** wraps `win32crypt.CryptProtectData`/
`CryptUnprotectData` (DPAPI), scoped to the current Windows user account.
A tampered ciphertext blob raises rather than silently decrypting to
garbage — DPAPI gives confidentiality *and* a meaningful integrity signal
for free, no extra library.

**Clock-tamper witness** — two *independent* signals, both must be reset
to erase the trail:

1. `last_observed_at` inside the encrypted cache file.
2. A duplicate copy in the registry (`HKCU\Software\TrackIt\LastObserved`),
   read/written by `core/shared/helpers.py`'s `read_clock_witness()`/
   `write_clock_witness()`, compared via `clock_witness.is_clock_plausible()`.

If *either* witness says the clock moved backward, the cache is treated
as untrustworthy immediately.

---

## 9. Grace-period behaviour

| Window | Duration | Behaviour |
|---|---|---|
| **Soft grace** | 7 days (default) | `revalidate()` trusts the cache *without even attempting* a network call. |
| **Hard limit** | 30 days (default) | Cached tier stays trusted at all, reachable or not. Past it, falls back to FREE. |

Both are constructor parameters on `LicenseManager` — real defaults ship
in `core/app.py`; verification scripts use shortened values instead of a
shipped config flag, so there is no "testing override" switch that could
accidentally ship enabled.

---

## 10. Update checker flow

`UpdateChecker.run()` calls `ActivationClient.check_latest_version()`
(`GET /versions/latest`, returns `None` on a 404 — no version currently
marked latest), compares the running version against `minimum_supported`
(→ `"mandatory"`) and `version` (→ `"optional"` if behind, else
`"none"`).

**UI surface (Milestone G):** `core/app.py`'s `_UpdateCheckBridge` wraps
`UpdateChecker` exactly like `_RevalidationBridge` wraps
`ValidationScheduler` — it marshals each tick's `UpdateStatus` onto the
Tk thread and bus-emits `"update.checked"`, since `core/app.py` cannot
import `modules/settings/...` directly. `SettingsUI` subscribes and maps
the outcome to a UI action (no decision logic of its own — the
mandatory/optional/none decision was already made by `UpdateChecker`):

- `"mandatory"` → `modules/settings/update_dialogs.show_mandatory_update_dialog()`,
  a modal built on the shared `open_modal()` helper. Not a hard lockout —
  the user can dismiss it ("Remind Me Later") and keep using the app; it
  reappears on the next check for as long as the version stays below
  `minimum_supported`, which `UpdateChecker`'s own daily interval already
  throttles to at most once a day. A guard flag in `SettingsUI`
  (`_mandatory_update_dialog_open`) prevents a second dialog stacking on
  top of one already open.
- `"optional"` → `send_toast()` (already existed, already proven safe to
  call off the Tk thread by the tracker module's daily-summary toast) —
  no dialog, no blocking.
- `"none"` → no action.

All user-facing text (dialog title/heading/body/buttons, toast
title/body) lives in `modules/settings/strings.py`, not inline in the
dialog-building code.

---

## 11. Error handling

| Layer | Pattern |
|---|---|
| Backend | Every rejection is a typed exception (`ForbiddenError`, `NotFoundError`, `ConflictError`) with a stable `error_code`, mapped to the `{"success": false, "error": {code, message}}` envelope. |
| `ActivationClient` | Splits `NetworkError` (transient: no connection, timeout, 5xx, 429) from `ActivationError` (business rejection) by response shape — callers branch on type, never on message text. |
| `LicenseManager` | Never raises from `revalidate()` — always returns an `EffectiveState` describing what happened (including `revoked`). `activate()` raises distinctly for "needs connectivity" vs. a real rejection. |
| UI | `_handle_activation_error()` routes by exception type/code to a specific dialog; the release flow separately distinguishes "already released" (`machine_not_found`/`license_not_found` — not an error, the end state the user wanted is already true) from a real connectivity failure. Never surfaces a raw traceback. |

---

## 12. Extension points for future development

- **New background job**: implement `is_due()`/`run()` (the `Job`
  Protocol in `background.py`) and add it to `BackgroundServices`' job
  list in `core/app.py`. It never needs to know about the others.
- **New license-health banner state**: add a branch in
  `LicenseManager.get_banner_state()` and a color mapping entry in
  `modules/settings/ui.py`'s `_refresh_banner()` — the UI never grows its
  own decision logic.
- **`UpdateChecker` UI**: wire a bus event (mirroring
  `_RevalidationBridge`'s pattern) and build the mandatory/optional
  dialogs described in the original architecture doc's §7.
- **Admin API authentication**: `AuthPlaceholderMiddleware`
  (`backend/app/core/security.py`) is the seam — implement `dispatch()`
  to verify a header and raise `HTTPException(401)`; no other file
  changes.
- **New product/tier**: `ConfigManager`/`build.py`'s build-variant system
  already threads a product identity through; `core.licensing._TIER_MODULES`
  is the tier→module map (backend `LicenseTier` enum mirrors it).

---

## 13. Production deployment checklist

- [ ] Design and implement admin API authentication before exposing the
      backend's admin routes publicly (see §16 — currently open).
- [ ] Set real `DATABASE_URL` (Postgres) and `SECRET_KEY` in the
      production environment — `.env`/`.env.example` defaults are
      dev-only.
- [ ] Confirm `ALLOWED_ORIGINS` is a real origin list, not `*`, once/if a
      browser-based admin frontend exists.
- [ ] Add rate limiting to `/activations` ahead of high-volume traffic.
- [ ] Desktop: configure a real code-signing certificate
      (`tools/create_cert.ps1`) before shipping an installer — signing is
      currently skipped in dev environments with no PFX configured.
- [ ] Run a full `python build.py --build=<variant> --run --installer`
      and manually walk through activation on the frozen exe before each
      release (the classic "works from source, missing-module crash when
      frozen" failure mode only shows up here).
- [ ] Confirm `builds/publisher.json` has real publisher details before
      the first public installer build.

---

## 14. Troubleshooting guide

| Symptom | Likely cause | Where to look |
|---|---|---|
| Activation fails immediately, no dialog | Local Ed25519 signature invalid | `core/licensing.py` logs "invalid key — falling back to FREE"; confirm the key matches the current `_PUBLIC_KEY_B64` |
| Activation requires internet even though online | First-time activation always requires connectivity by design | `ActivationRequiresConnectivityError` — expected, not a bug |
| App shows FREE tier after 30 days offline | Hard limit exceeded | `get_banner_state()` returns `"expired"` with a specific message; reconnect to restore |
| Same physical machine counted as 2+ devices | (Historical) COM not initialized on background thread | Fixed in `machine_fingerprint.py`'s `get()` — confirm `pythoncom.CoInitialize()`/`CoUninitialize()` wrap the WMI calls |
| "Remove License" leaves a device slot stranded | Pre-Milestone-D behavior; now `release()` is called best-effort before clearing the local key | `modules/settings/ui.py`'s `_remove()` worker |
| Settings banner shows "no connection?" after a device was already released elsewhere | Should now be handled (`_is_already_released`) | `modules/settings/ui.py` — confirm `error.code` is `machine_not_found`/`license_not_found` |
| Frozen exe crashes on startup, works fine via `python main.py` | A PyInstaller hidden-import gap | Check `build.py`'s hidden-imports list and the build's own `warn-<Label>.txt`; confirmed clean for `nacl`/`requests`/`pywin32`/`comtypes` as of this milestone |
| Backend returns 500 on a garbage license key | (Historical) unhandled `ValueError` from PyNaCl on malformed-length input | Fixed in `license_signature.py`'s fallback `except Exception` clause |

---

## 15. Security considerations

- **License key authenticity**: Ed25519, verified independently on both
  sides (desktop locally; backend before any DB work). The desktop holds
  no private key — only the public verification key. The backend *can*
  hold the production private signing key, supplied only via
  `LICENSE_SIGNING_PRIVATE_KEY_B64` in the real deployment environment
  (never committed, never in `.env.example`) — see
  `app.core.license_signature.sign_license_payload`. As of M9 Phase 4,
  `POST /api/v1/licenses/issue` (admin-authenticated) uses this to
  generate, sign, and persist a brand-new license on demand, using the
  exact existing `TRACKIT-<payload>.<sig>` format `tools/generate_license.py`
  already produces — no new license format, no desktop-side change.
  Signing is deterministic, so issuing the same tier for the same
  customer twice on the same calendar day returns `409
  duplicate_license_key` rather than silently producing (or being unable
  to produce) a second key — see `LicenseService.issue`.
- **Local cache confidentiality/integrity**: DPAPI, tied to the current
  Windows user account; tampering causes a decrypt failure, not silent
  corruption.
- **Clock-tamper resistance**: two independent witnesses (§8) — raises
  the bar past "just change the system date," not a formal guarantee.
- **Device fingerprint privacy**: only a SHA-256 hash ever leaves the
  machine; raw hardware identifiers never transmitted or logged.
- **No secrets in logs**: audited — no license key, signature, or
  fingerprint value appears in any log statement on either side.
- **Threat model, stated plainly**: this defends against casual license
  sharing beyond the device limit, casual clock-rollback, and network
  interception (via TLS). It does **not**, and no client-side scheme can,
  defend against a determined reverse engineer patching the compiled exe
  to skip these checks — that's a losing battle for any locally-installed,
  non-SaaS product, and not the goal here.
- **Admin API has no authentication today** — see §16. This is the one
  finding in this whole review rated Critical.

---

## 16. Known limitations

- 🚨 **Backend admin API (`/customers`, `/licenses`, `/machines`,
  `/blacklist`, `/app-versions`, `/license-events`, `/stats`) has no
  authentication.** Fine for admin/Postman-only internal use (this
  project's scope so far); must be closed before public exposure.
- No rate limiting on `/activations`.
- No self-service "list my other devices" endpoint — a user hitting the
  device limit is currently directed to release from another machine or
  contact support.
- `ALLOWED_ORIGINS=*` — low risk today with no browser-based admin
  frontend, worth tightening if one is built.
- No real code-signing certificate configured in the dev environment used
  to build/verify this project (signing gracefully skips rather than
  failing).

---

## 17. Future roadmap

1. Admin API authentication (API key or JWT) — highest priority before
   any public backend exposure.
2. Rate limiting on `/activations`.
3. Self-service device list/release endpoint.
4. Real code-signing certificate + a genuine installer smoke test in a
   clean environment ahead of first public release.
5. Team/floating licenses, multi-product support — explicitly deferred,
   real schema/design work when actually needed (see the original
   architecture doc's own §12 for the full discussion of why these are
   deliberately not built prematurely).
