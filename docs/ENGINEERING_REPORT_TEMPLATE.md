# Engineering Report Template

This is the canonical template for the engineering report included in
every milestone Pull Request going forward — starting with the
design-system initiative's M2 onward. Copy the section headers below
into the PR description and fill in each one; don't leave a section as
a placeholder or skip it because "not applicable" — say so explicitly
instead, so a reader knows it was considered, not forgotten.

**Scope.** This is the standard for milestone-level engineering work —
a new component, a new subsystem, a feature that spans multiple files
or introduces a new abstraction. It is not meant for trivial changes (a
one-line typo fix, a config tweak); those still use the repository's
existing lightweight PR template
([`.github/PULL_REQUEST_TEMPLATE.md`](../.github/PULL_REQUEST_TEMPLATE.md)).
When in doubt, use this one — a report with a short, honest "N/A, this
change is too small for this section to apply" is cheap; a milestone
that turns out to need this level of scrutiny and didn't get it is not.

This document is companion to, not a replacement for,
[`CONTRIBUTING.md`](../CONTRIBUTING.md) — that file governs *how* work
gets done (branching, review, testing, merge policy). This one governs
*how a completed milestone gets documented* once the work is ready for
review.

---

## 1. Executive Summary

A concise explanation of what this milestone delivers — a few sentences
a reviewer can read before looking at a single diff and already know
what changed and why it matters. State the outcome, not the process
("adds X so that Y becomes possible," not "worked on X for a while").

## 2. Architectural Changes

List every new reusable primitive, component, API, or abstraction this
milestone introduces. For each one: what it is, and what problem it
solves that didn't already have a shared answer. If this milestone
introduces zero new abstractions (a pure bug fix, a mechanical
migration), say so explicitly rather than omitting the section.

## 3. Files Changed

Not a restatement of the diff — group changed files by *why* they
changed, so a reviewer can map "this file" to "this reason" without
opening every one. New files and modified files are both worth a line;
a one-line edit to an existing file still deserves a sentence on why.

## 4. Public API Changes

Document every new public function, class, method signature, or
interface this milestone adds or changes — the exact call shape a
future caller (a later milestone, or another contributor) would use.
Include parameter names/types/defaults where they aren't obvious from
the function name alone. If an existing public signature changed in a
way that isn't purely additive, call that out specifically here, not
just in Backward Compatibility below.

## 5. Future Dependencies

Name which future milestones (or, outside this initiative, which future
features) now depend on what this milestone introduced, and specifically
*what* they depend on — not just "M3 will use this," but "M3's themed
dialogs will call `rounded_frame()` for their container and `animate()`
for open/close transitions."

## 6. Technical Debt Removed

List technical debt this milestone eliminated — a workaround deleted, a
duplicated implementation consolidated, a stale artifact removed. Cite
the audit finding or issue this resolves where one exists.

## 7. Technical Debt Introduced

List any compromises accepted on purpose, and *why* the trade-off was
worth it at this point — not a confession, a documented decision so a
future contributor doesn't waste time rediscovering something already
considered and consciously deferred.

## 8. Risks

Describe any remaining architectural or implementation risk this
milestone leaves behind — something that could break, scale badly, or
need revisiting later — even if it's not blocking this PR from merging.
If a risk was identified and already mitigated within this same PR, say
so and explain the mitigation instead of just the original risk.

## 9. Manual Verification

Explain exactly what was tested manually and what was actually observed
— not "tested locally." Include the specific scenario, the steps taken,
and the result, the same standard CONTRIBUTING.md §5 already sets for
every user-facing change. Screenshots or a description of what a
screenshot showed are welcome where the change is visual.

## 10. Automated Verification

Full desktop test suite result, full backend test suite result (even
when a milestone doesn't touch the backend — "unaffected, confirmed by
running it anyway" is the expected answer, not an assumption), any
linting/static-analysis pass performed, and any smoke test written
specifically for this milestone. State pass counts, not just "passing."

## 11. Performance Impact

State plainly whether startup time, memory footprint, rendering cost, or
UI responsiveness changed — including "no measurable change, and here's
why that's expected" as a valid, complete answer. Don't leave this
section out just because the milestone "obviously" has no performance
angle; say that explicitly instead.

## 12. Backward Compatibility

Confirm whether every existing behavior remains unchanged. If this
milestone is additive-only (the expected case for most of this
initiative's milestones), say so plainly. If anything existing had to
change shape to make this milestone work, describe exactly what and who
it affects — this is the one section where a vague answer is not
acceptable.

## 13. Production Readiness

State whether this milestone is production-ready on its own — safe to
ship if, for whatever reason, work stopped right after this PR merged —
or whether it's deliberately inert infrastructure waiting on a later
milestone to actually be used. Both are valid answers; an unstated one
is not.

## 14. Lessons Learned

Briefly document any architectural decision that changed *during*
implementation from what was originally proposed, and why — the same
spirit as the "stop and explain before changing the architecture" rule
this project already follows. If nothing changed from the original
proposal, say so; that's a legitimate, useful data point too.
