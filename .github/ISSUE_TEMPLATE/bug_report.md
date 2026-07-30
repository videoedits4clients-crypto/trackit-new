---
name: Bug report
about: Report a defect in the backend or desktop client
title: "[Bug] "
labels: bug
assignees: ""
---

## Summary

<!-- What's broken, in one or two sentences? -->

## Where

<!-- Backend, desktop client, or both? Which component if known
     (e.g. ActivationService, LicenseManager, a specific endpoint,
     the Settings UI License card)? -->

## Steps to reproduce

1.
2.
3.

## Expected behavior

<!-- What should have happened? -->

## Actual behavior

<!-- What actually happened? Include exact error messages/tracebacks if
     available -- never a screenshot of a traceback alone, paste the text. -->

## Environment

- Component/version:
- OS (desktop bugs only):
- Backend environment (dev/SQLite or prod/Postgres), if known:
- Frozen exe or `python main.py`? (desktop bugs only -- these have
  diverged before, e.g. missing PyInstaller hidden imports)

## Logs / evidence

<!-- Backend: relevant log lines with the X-Request-ID if available.
     Desktop: relevant lines from the app's debug log. -->

## Suspected cause (optional)

<!-- If you have a hypothesis, share it -- but per CONTRIBUTING.md,
     confirm it against the real behavior before proposing a fix; this
     project has repeatedly found the actual cause differs from the
     first guess. -->
