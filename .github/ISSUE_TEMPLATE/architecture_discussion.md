---
name: Architecture discussion
about: Propose or discuss a change to how the system is designed, before implementing it
title: "[Architecture] "
labels: architecture
assignees: ""
---

## Context

<!-- What prompted this? A limitation you hit, a new requirement, a
     genuine defect discovered in the existing design (per
     CONTRIBUTING.md: "stop and explain before fixing it"). -->

## Current design

<!-- Describe how it works today. Reference docs/LICENSING_ARCHITECTURE.md
     where relevant, and the specific component(s) involved. -->

## Proposed change

<!-- What would change, and why the current design doesn't fit anymore. -->

## Which non-negotiable principles does this touch?

<!-- Check CONTRIBUTING.md §3. Does this change:
     - [ ] What layer owns a decision (e.g. moving logic into/out of a
           repository, service, or LicenseManager)
     - [ ] The dependency direction between components
     - [ ] Dependency injection vs. a new global/singleton
     - [ ] Whether `core/licensing.py` stays unmodified
     If none of these are touched, this is probably a Feature Request,
     not an Architecture Discussion. -->

## Trade-offs

<!-- What gets better, what gets worse or more complex. Be explicit --
     this project's own architecture doc models this well (see e.g. the
     grace-period or clock-tamper-witness trade-off sections). -->

## Alternatives considered

## Impact on existing tests / backward compatibility

<!-- Will existing tests need to change? Is this additive/backward
     compatible, or a breaking change? -->

## Decision

<!-- Left for the repository owner to fill in once discussed. Do not
     open an implementation PR until this section is resolved. -->
