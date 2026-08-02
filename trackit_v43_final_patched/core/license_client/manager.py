"""
LicenseManager — the single orchestration layer for every licensing
decision this app makes.

No other component -- not the UI, not `BackgroundServices`, not
`UpdateChecker`, not `ActivationClient` -- decides tier, trust, or grace
period. They call in here and act on an `EffectiveState`.

Wraps (does not replace) `core.licensing.License`: that module still owns
local Ed25519 verification and the plaintext `license.dat` file exactly as
it always has (untouched, 15 tests still green). This class adds the
network/cache layer *around* it.

Two read paths, deliberately different:
- `get_effective_state()` -- pure, local-only, never touches the network.
  Startup (Milestone E) calls this; it's what makes "startup never blocks
  on network" true.
- `revalidate()` -- may call the network, per the grace-period rules below.
  `BackgroundServices`/`ValidationScheduler` (Milestone C) call this on
  their own schedule; a manual "Retry Connection" action would too.

Grace period (see the architecture doc, §4): `soft_grace` (default 7 days)
is how long `revalidate()` trusts the cache *without even attempting* a
network call. `hard_limit` (default 30 days) is how long the cached tier
stays trusted at all, network reachable or not -- past it, both methods
fall back to `"free"`. Between the two, `revalidate()` does attempt a live
call, and falls back to the cache (not yet FREE) if that call fails for a
transient reason.

Clock-tamper handling: `last_observed_at` is updated on every call to
either read path that actually persists something (see below), online or
offline. If a later check's system clock is earlier than the stored
`last_observed_at`, the cache is treated as untrustworthy immediately --
skip straight to a live attempt (or, if unreachable, fail toward `"free"`
rather than toward "trust it").

Tier casing: the backend's `LicenseTier` enum is uppercase ("PRO"), but
`core.licensing.License.tier` (and the `_TIER_MODULES` dict it's checked
against) is lowercase ("pro") -- a real cross-boundary detail, not
guessed at (confirmed by reading `core/licensing.py` directly). Every
tier string this class stores or returns is lowercased at the boundary,
so the rest of the app never has to think about where a tier value came
from.
"""
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from core.license_client.activation_client import ActivationClient, DeviceInfo
from core.license_client.cache import SCHEMA_VERSION, CachedLicenseState, LicenseCache
from core.license_client.clock_witness import is_clock_plausible
from core.license_client.errors import ActivationError, ActivationRequiresConnectivityError, NetworkError
from core.license_client.machine_fingerprint import MachineFingerprint

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


@dataclass
class EffectiveState:
    """What the rest of the app needs to know right now: the tier to gate on, and why."""

    tier: str  # lowercase: "free" | "studio" | "pro"
    is_activated: bool  # True when a currently-trusted paid license backs `tier`
    source: str  # "no_local_license" | "local_only" | "cache" | "free_fallback" | "revoked"
    detail: str | None = None
    # Distinguishes revalidate()'s three "source=cache"-ish outcomes for
    # callers (ValidationScheduler) that need to tell "network unreachable,
    # back off" apart from "everything's fine." None = no live attempt was
    # made this call (skip-network path, or get_effective_state()). True =
    # a live call completed -- including an authoritative business
    # rejection, since the round-trip itself succeeded. False = the live
    # attempt raised NetworkError and this fell back to the cache.
    network_ok: bool | None = None


@dataclass
class LicenseBannerState:
    """
    Everything the Settings UI needs to render the license-health banner,
    fully pre-computed -- the UI does zero threshold/day-count math of its
    own (approved design: driven entirely from `LicenseManager`, no
    separate decision logic in the UI). `level` maps to a color via a
    plain lookup table in the UI; `message` is ready to display as-is.
    """

    level: str  # "healthy" | "offline_cached" | "grace" | "expired" | "revoked" | "activation_required"
    message: str


class LicenseManager:
    """Orchestrates `core.licensing.License` + `ActivationClient` + `LicenseCache` + `MachineFingerprint`."""

    def __init__(
        self,
        license_,  # core.licensing.License (or a test double with the same interface)
        activation_client: ActivationClient,
        cache: LicenseCache,
        fingerprint: MachineFingerprint,
        app_dir: Path,
        soft_grace: timedelta = timedelta(days=7),
        hard_limit: timedelta = timedelta(days=30),
        clock: Callable[[], datetime] = _utcnow,
        witness_read: Callable[[], str | None] | None = None,
        witness_write: Callable[[str], None] | None = None,
    ) -> None:
        self._license = license_
        self._activation_client = activation_client
        self._cache = cache
        self._fingerprint = fingerprint
        self._app_dir = app_dir
        self._soft_grace = soft_grace
        self._hard_limit = hard_limit
        self._clock = clock
        self._lock = threading.Lock()
        self._last_network_ok: bool | None = None

        # Real registry I/O only resolved as a default when not injected,
        # so tests never touch the actual Windows registry unless they
        # explicitly want to (matches the `clock` param's own pattern).
        if witness_read is None or witness_write is None:
            from core.shared.helpers import read_clock_witness, write_clock_witness
            witness_read = witness_read or read_clock_witness
            witness_write = witness_write or write_clock_witness
        self._witness_read = witness_read
        self._witness_write = witness_write

    # ------------------------------------------------------------------
    # Local-only read -- never touches the network
    # ------------------------------------------------------------------

    def get_effective_state(self) -> EffectiveState:
        """
        Decide the tier to gate on right now, using only what's already on
        disk -- one cache read, one registry read, no network. Safe to call
        at any time, including on the Tk main thread at startup: never
        blocks, never raises. Returns `source`:
          - "no_local_license" -- no valid key at all (`core.licensing.
            license.is_valid` is False).
          - "local_only" -- key is locally valid but no cached server state
            exists yet (fresh activation, or a corrupted cache).
          - "cache" -- a cached server state exists and is still within the
            hard limit (`is_activated` reflects whether that cached status
            was "ACTIVE").
          - "free_fallback" -- hard limit exceeded, or a clock rollback was
            detected (see `detail` for which).
        """
        if not self._license.is_valid:
            return EffectiveState(tier="free", is_activated=False, source="no_local_license")

        cached = self._cache.load()
        if cached is None:
            # Locally valid, but no cached server state yet (first run right
            # after activation, or a corrupted cache) -- trust the local
            # signature verification alone. Deliberately NOT "free": the
            # license itself is genuine, we just haven't confirmed device
            # count/status with the backend yet.
            return EffectiveState(tier=self._license.tier, is_activated=True, source="local_only")

        now = self._clock()
        if self._clock_rolled_back(cached, now):
            return EffectiveState(
                tier="free", is_activated=False, source="free_fallback", detail="clock rollback detected"
            )

        if now - _parse(cached.last_validated_at) <= self._hard_limit:
            return self._state_from_cache(cached)

        return EffectiveState(tier="free", is_activated=False, source="free_fallback", detail="grace period expired")

    # ------------------------------------------------------------------
    # Activation (first time) and revalidation (repeat check-in)
    # ------------------------------------------------------------------

    def activate(self, key: str) -> EffectiveState:
        """
        First-time activation. Requires connectivity -- there is no prior
        cache to fall back to, so a network failure here is a real,
        distinct failure (`ActivationRequiresConnectivityError`), not
        "trust the cache" (which only makes sense once one exists).
        """
        with self._lock:
            success, message = self._license.activate(key, self._app_dir)
            if not success:
                raise ActivationError("invalid_local_signature", message)

            fingerprint = self._fingerprint.get()
            try:
                result = self._activation_client.activate(
                    license_key=key,
                    machine_fingerprint=fingerprint.value,
                )
            except NetworkError as exc:
                raise ActivationRequiresConnectivityError(
                    "Activation requires an internet connection the first time."
                ) from exc

            now = self._clock()
            state = self._save_from_result(result, fingerprint.value, now)
            return self._finish(self._state_from_cache(state, network_ok=True))

    def revalidate(self) -> EffectiveState:
        """
        Called by `ValidationScheduler` (Milestone C) on its own schedule,
        or by a manual "Retry Connection" action. Safe to call more often
        than strictly necessary -- it independently skips the network call
        whenever the cache is still within the soft-grace window, so
        over-eager callers don't cause extra traffic.
        """
        if not self._license.is_valid:
            return EffectiveState(tier="free", is_activated=False, source="no_local_license")

        with self._lock:
            cached = self._cache.load()
            now = self._clock()

            if cached is not None and self._clock_rolled_back(cached, now):
                logger.warning("System clock appears to have moved backward; discarding cached trust")
                cached = None

            if cached is not None and now - _parse(cached.last_validated_at) <= self._soft_grace:
                self._touch_observed(cached, now)
                return self._finish(self._state_from_cache(cached))

            # Soft grace exceeded (or no usable cache at all) -- attempt a live call.
            fingerprint = self._fingerprint.get()
            try:
                result = self._activation_client.activate(
                    license_key=self._license.raw_key,
                    machine_fingerprint=fingerprint.value,
                )
            except NetworkError:
                if cached is not None and now - _parse(cached.last_validated_at) <= self._hard_limit:
                    self._touch_observed(cached, now)
                    return self._finish(self._state_from_cache(cached, network_ok=False))
                return self._finish(EffectiveState(
                    tier="free",
                    is_activated=False,
                    source="free_fallback",
                    detail="offline past grace period",
                    network_ok=False,
                ))
            except ActivationError as exc:
                # Authoritative rejection -- persist it so a restart doesn't
                # fall back to stale "still active" cached data. The
                # round-trip itself succeeded, so network_ok=True: this is
                # not a transient failure ValidationScheduler should back
                # off for.
                self._save_revoked(exc, cached, fingerprint.value, now)
                return self._finish(EffectiveState(
                    tier="free", is_activated=False, source="revoked", detail=exc.code, network_ok=True
                ))

            state = self._save_from_result(result, fingerprint.value, now)
            return self._finish(self._state_from_cache(state, network_ok=True))

    def release(self) -> None:
        """
        Network release of this device's seat, then clears the local
        cache. Propagates any error rather than swallowing it -- deciding
        whether to proceed with a *local* "Remove License" anyway despite
        a failed release is a UI workflow choice (Milestone D), not a
        licensing decision this class should make silently.
        """
        if not self._license.is_valid:
            return
        fingerprint = self._fingerprint.get()
        with self._lock:
            self._activation_client.release(license_key=self._license.raw_key, machine_fingerprint=fingerprint.value)
            self._cache.clear()

    # ------------------------------------------------------------------
    # Self-service device management
    # ------------------------------------------------------------------

    def list_devices(self) -> list[DeviceInfo]:
        """
        Every active device on this license, for the "Manage Devices"
        dialog. Requires a locally-valid key -- but note that's already
        true the moment a Device Limit rejection is shown (`core.
        licensing.License.activate()` persists the key from its local
        signature check alone, before the network call that might then
        reject it), so this is reachable right from that dialog, not just
        the general Settings screen. Read-only against the network; never
        touches the local cache, so no lock is needed here (contrast with
        `release_device()` below).
        """
        if not self._license.is_valid:
            raise ActivationError("no_local_license", "No license is currently activated on this device.")
        fingerprint = self._fingerprint.get()
        return self._activation_client.list_devices(
            license_key=self._license.raw_key, machine_fingerprint=fingerprint.value
        )

    def release_device(self, machine_id: str, *, is_current: bool) -> None:
        """
        Release a specific device by its backend `machine_id` (from
        `list_devices()`). `is_current` is supplied by the caller from
        that same `DeviceInfo.is_current` flag -- this method has no other
        way to tell "released myself" from "released another device"
        without an extra round trip, and the two need different local
        follow-up: releasing THIS device clears the local cache exactly
        like `release()` above; releasing another device changes nothing
        locally (the next scheduled `revalidate()` picks up the freed
        slot naturally, same as it would after any other server-side
        device-count change).
        """
        with self._lock:
            self._activation_client.release_device(license_key=self._license.raw_key, machine_id=machine_id)
            if is_current:
                self._cache.clear()

    def get_banner_state(self) -> LicenseBannerState:
        """
        Everything the Settings UI's license-health banner needs, fully
        decided here -- pure and local-only (same cost as
        `get_effective_state()`: one cache read, one registry read), safe
        to call whenever the UI renders or a `license.revalidated`/
        `license.changed` event fires.
        """
        state = self.get_effective_state()

        if state.source == "no_local_license":
            return LicenseBannerState("activation_required", "No license activated.")

        if state.source == "local_only":
            return LicenseBannerState(
                "healthy", f"{state.tier.upper()} -- activated, confirming with the server soon."
            )

        if state.source == "free_fallback":
            if state.detail == "clock rollback detected":
                return LicenseBannerState(
                    "expired", "System clock issue detected -- license not trusted until this is resolved."
                )
            return LicenseBannerState(
                "expired",
                f"Couldn't validate this license online for over {self._hard_limit.days} days -- "
                "reverted to FREE. Reconnect to restore your tier.",
            )

        # state.source == "revoked" is never observed here: it only ever
        # appears in revalidate()'s OWN immediate return value, never on a
        # fresh get_effective_state() read -- a persisted rejection reads
        # back with source=="cache" and is_activated=False (`detail`
        # carries the rejection code verbatim, e.g. "blacklisted"). This
        # branch is what actually catches that, on every later read.
        if state.source == "cache" and not state.is_activated:
            code = state.detail or ""
            if code == "license_expired":
                return LicenseBannerState("expired", "This license has expired. Please renew it.")
            if code == "blacklisted":
                return LicenseBannerState("revoked", "This license has been disabled. Contact support.")
            return LicenseBannerState("revoked", f"License rejected ({code}). Contact support.")

        # state.source == "cache" and state.is_activated
        cached = self._cache.load()
        if cached is None:
            # Defensive only -- get_effective_state() only returns
            # source=="cache" after a successful cache load moments ago.
            return LicenseBannerState("healthy", f"{state.tier.upper()} -- active.")

        now = self._clock()
        elapsed = now - _parse(cached.last_validated_at)
        if elapsed <= self._soft_grace:
            return LicenseBannerState("healthy", f"{state.tier.upper()} -- active.")

        remaining_days = max(0, (self._hard_limit - elapsed).days)
        plural = "s" if remaining_days != 1 else ""
        if self._last_network_ok is False:
            return LicenseBannerState(
                "offline_cached",
                f"Offline -- using cached license. {remaining_days} day{plural} remaining "
                "before falling back to FREE.",
            )
        return LicenseBannerState(
            "grace", f"Grace period -- {remaining_days} day{plural} remaining before falling back to FREE."
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _finish(self, state: EffectiveState) -> EffectiveState:
        """Every `revalidate()`/`activate()` exit routes through here so
        `get_banner_state()` can tell 'offline, last attempt failed' apart
        from 'just haven't tried recently' (both look identical from
        `get_effective_state()` alone, which never touches the network)."""
        self._last_network_ok = state.network_ok
        return state

    def _clock_rolled_back(self, cached: CachedLicenseState, now: datetime) -> bool:
        """
        True if EITHER independent witness says the clock moved backward:
        the cache file's own `last_observed_at`, or the registry's
        separate copy (architecture doc §4/§5 -- a user must reset both
        to erase the trail, not just one file).
        """
        if now < _parse(cached.last_observed_at):
            return True
        witness = self._witness_read()
        registry_observed = _parse(witness) if witness else None
        return not is_clock_plausible(registry_observed, now)

    def _touch_observed(self, cached: CachedLicenseState, now: datetime) -> None:
        cached.last_observed_at = now.isoformat()
        self._cache.save(cached)
        self._witness_write(now.isoformat())

    def _save_from_result(self, result, machine_fingerprint: str, now: datetime) -> CachedLicenseState:
        state = CachedLicenseState(
            schema_version=SCHEMA_VERSION,
            tier=result.license.tier.lower(),
            status=result.license.status,
            max_devices=result.license.max_devices,
            current_devices=result.license.current_devices,
            expires_at=result.license.expires_at,
            machine_fingerprint=machine_fingerprint,
            last_validated_at=now.isoformat(),
            last_observed_at=now.isoformat(),
        )
        self._cache.save(state)
        self._witness_write(now.isoformat())
        return state

    def _save_revoked(self, exc: ActivationError, cached: CachedLicenseState | None, machine_fingerprint: str, now: datetime) -> None:
        state = CachedLicenseState(
            schema_version=SCHEMA_VERSION,
            tier=cached.tier if cached is not None else self._license.tier,
            status=exc.code,
            max_devices=cached.max_devices if cached is not None else 0,
            current_devices=cached.current_devices if cached is not None else 0,
            expires_at=cached.expires_at if cached is not None else None,
            machine_fingerprint=machine_fingerprint,
            last_validated_at=now.isoformat(),
            last_observed_at=now.isoformat(),
        )
        self._cache.save(state)
        self._witness_write(now.isoformat())

    @staticmethod
    def _state_from_cache(cached: CachedLicenseState, network_ok: bool | None = None) -> EffectiveState:
        return EffectiveState(
            tier=cached.tier,
            is_activated=cached.status == "ACTIVE",
            source="cache",
            detail=cached.status,
            network_ok=network_ok,
        )
