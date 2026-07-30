"""
core.license_client — the desktop licensing client.

New package, entirely additive: `core/licensing.py` (local Ed25519
verification, tier/module gating) is not touched by anything here and
keeps its own 15 passing tests untouched. This package is the
orchestration/networking/caching layer *around* that existing module --
see `manager.LicenseManager` for the one place licensing decisions are
made (Milestone B onward). Milestone A only adds the leaf, dependency-free
pieces: `activation_client`, `secure_storage`, `machine_fingerprint`,
`errors`.
"""
