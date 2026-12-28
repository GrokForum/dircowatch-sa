# Status

| Date (Africa/Johannesburg) | RFC | Environment | Result | Rollback SHA |
|---|---|---|---|---|
| 28 Dec 2026 | RFC-001 | DEV (repository seed on `main`) | SUCCEEDED (repository seeded with licences and scoping record) | none (new repository) |
| 28 Dec 2026 | RFC-002 | DEV (branch `rfc/002-wave1-baseline`, pull request #1, bound head `a5242530`) | SUCCEEDED (Wave 1: five datasets, eight draft pages, data and site gates, tests). Reviewer A: PASS_WITH_CONCERNS (0 must-fix). Independent second reviewer: PASS_WITH_CONCERNS (0 must-fix). Owner merge and publish GO: GO DW-PR1, 28 Dec 2026. Squash-merged to `main` as `89b737d5`. Initial site publish `a016a142`; HTTPS live and enforced at `6824ec37` (Let's Encrypt certificate through 2027-03-28). | `bbc9ca41` (RFC-001 on `main`) |
| 28 Dec 2026 | RFC-003 | DEV (branch `rfc/003-pre-directory-tidy-up`, draft pull request; merge and publish gated) | Pre-directory tidy-up: footer notice says "retracted", `cadence_days: null` in `manifest.json`, custom `404.html`, read-only pinned CI, sync script keeps site-repository files, Wave 1 close-out recorded in RFC-002. noindex and `robots.txt` `Disallow: /` unchanged. | `89b737d5` (RFC-002 on `main`) |
