# RFC-006: Shared watch-site footer style continuity

- **Environment**: DEV (branch `style/footer-licence-lines`, draft pull request; merge and publish gated)
- **Rollback SHA**: `6f4882cc8270df7c74a891811d337ea920e553e5` (RFC-005 on `main`)

## Goal
Align the DIRCO Watch SA footer with the shared Watch network style spec (reference pattern: LawWatch SA): add the missing licence line (`Software: AGPL-3.0. Data and text: CC BY-SA 4.0.`), the Watch network directory link (`Part of the Watch network — watch.grokforum.site`), and the full E&OE methodology sentence (`Our methodology is published on the Method page.`) on every generated page including `404.html`.

## Exact files changed
- `pipeline/build_site.py`: add `WATCH_NETWORK_URL`, `WATCH_NETWORK_TEXT`, `LICENCE_LINE` and update `page()` footer.
- `pipeline/site_gate.py`: enforce `WATCH_NETWORK_TEXT`, `LICENCE_LINE`, and the full `FOOTER_NOTICE` on every HTML page.
- `tests/test_site.py`: add mutation tests proving `site_gate.check_site` fails if any of the three footer lines is removed.
- `changes/RFC-006-footer-style-continuity.md`: this RFC record.
- `STATUS.md`: record RFC-006.

## What stays
- All datasets, pages, URLs, navigation, `<meta name="robots" content="noindex, nofollow">`, DRAFT banner, `robots.txt` (`Disallow: /`), `changes/` exclusion, and privacy rules stay unchanged.

## Proof of success
- `pytest` passes all tests including the three new footer mutation checks.
- `python3 pipeline/build_site.py` builds cleanly and `python3 pipeline/site_gate.py` exits 0.
- `review_kit.py` exits 0.

## Rollback
Git revert of the merge commit on `main` restores `6f4882cc8270df7c74a891811d337ea920e553e5`.

## Status
Draft PR open for two lean reviews (Reviewer A and independent second reviewer) and owner merge GO via orchestrator.
