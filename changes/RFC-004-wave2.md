# RFC-004: DIRCO Watch SA Wave 2, first slice (statements timeline and UN General Assembly votes)

- **Date:** 29 Dec 2026
- **Environment:** DEV (branch `rfc/004-wave2`, draft pull request). The matching site-repository branch is `rfc/004-site-wave2` in `GrokForum/dircowatch-site`.
- **Status:** DRAFT, pending review. Merging and publishing need review and a separate owner GO.
- **Pre-change commit:** `008a3c5e` (`main`, RFC-003 squash merge).
- **Request:** owner build GO of 29 Dec 2026 (02:12 SAST) for Wave 2 of DIRCO Watch SA.

## Goal

Ship the first slice of Wave 2: a timeline of DIRCO media statements for 2026, and South Africa's position in recorded votes of the United Nations General Assembly at its 80th and 81st sessions, wherever an official UN document that lists each country's vote could be read. Every row cites its source. Nothing is inferred.

## Changes

1. **Statements timeline.** New `data/statements.json` (`dircowatch.statements/v1`): 114 posts from the DIRCO Media Statement category archive dated in 2026, from 3 January 2026 to 28 December 2026. 110 are in the Media Statement category and 4 are also in the Joint Communiqué category. Media invites, media advisories and media alerts are not included. Titles are the titles on each post page. Eight posts publish the statement only as an attached PDF, and those rows link the PDF. Each row links its post page and is labelled Proven.
2. **UN General Assembly votes.** New `data/unga_votes.json` (`dircowatch.unga_votes/v1`): 288 recorded votes with the date, session, body, meeting, proposal, title, outcome, the tally as printed or stated by the source, the counts of countries named in each list, and South Africa's position taken from the country lists. Rows, newest first:
   - First Committee, 80th session, A/C.1/80/INF/3/Add.1: 160.
   - Second Committee, 80th session, A/C.2/80/INF/1/Add.1: 45.
   - Second Committee, 81st session, A/C.2/81/INF/1/Add.1: 43.
   - Fourth Committee, 80th session, A/C.4/80/INF/3/Add.1: 20.
   - Third Committee, 80th session, summary records A/C.3/80/SR.42 (6), A/C.3/80/SR.43 (3) and A/C.3/80/SR.52 (1): 10.
   - Fifth Committee, 80th session, reports A/80/568 (2), A/80/568/Add.1 (2) and A/80/568/Add.2 (2): 6.
   - Plenary: A/80/PV.2 and A/80/PV.3 (2), and UN Digital Library voting data records 4096559 (A/RES/80/209) and 4136242 (A/RES/81/141), read through the library OAI-PMH service (2): 4.
   - South Africa's positions: 245 in favour, 13 against, 30 abstaining.
   - Seven rows record a tally that the source states in the reverse order of its own country lists (three Second Committee amendment votes and four Fifth Committee votes on rejected proposals or on retaining paragraphs). Each carries a note, and South Africa's position is taken from the country list.
   - Three First Committee titles (13 rows: A/C.1/80/L.26, A/C.1/80/L.34 and A/C.1/80/L.43) drop the separate "OPEN" marker that the addendum prints on its own line under the title.
   - The date of the Fifth Committee 27th meeting (27 March 2026) comes from its summary record A/C.5/80/SR.27.
   - Coverage is partial and the dataset says so: most plenary meeting records, several Third Committee summary records, and the 81st session First and Fourth Committee lists could not be read from the UN document system on 29 December 2026 (the document links returned an error page), and the UN Digital Library search pages returned a bot check.
3. **Source register.** `data/sources.json`: `as_of` 2026-12-29; 15 sources added or annotated for Wave 2 (the Media Statement category archive, the four committee addenda, the three Third Committee summary records, the three Fifth Committee reports, A/80/PV.2, A/80/PV.3 and the two voting data records). The sources page label for `wave2` sources now reads "Wave 2" instead of "Planned for a later phase".
4. **Pages.** `pipeline/build_site.py` adds `/statements/` and `/votes/`, links them from the home page and navigation, lists them in `llms.txt`, the sitemap and the manifest, and adds both selection rules to the method page. `pipeline/site_gate.py` requires both pages.
5. **Validation.** `pipeline/data_schemas.py` validates both new datasets: required fields, dates inside the covered period, newest-first order, no duplicate statement URLs, known kinds and positions, tally format, and a note wherever the printed tally differs from the listed counts.
6. **Tests.** New `tests/test_wave2.py`: pinned counts, South Africa's positions, reversed-tally rows, newest-first order, sequential ids, registered sources, page content, and negative cases for duplicate URLs, bad positions and unexplained tally mismatches.

## Later slices of Wave 2 (not in this change)

- **Treaties and agreements:** DIRCO Treaty Section and the UN Treaty Collection. The DIRCO treaty database returned HTTP 503 on 28 December 2026 and needs a retry.
- **Spend cross-link:** DIRCO procurement and mission spend, linked to the TenderWatch and PublicFunds data rather than rebuilt here.
- **Lead intake:** department-level leads forwarded for DIRCO Watch, and the link feed to PoliticianWatch for the minister.
- **Votes coverage:** the remaining plenary recorded votes and Third Committee votes, once the UN document links serve those records again, and the 81st session First and Fourth Committee lists.
- **Hub listing** on `watch.grokforum.site`, only on a separate GO.

## Site repository

`GrokForum/dircowatch-site` branch `rfc/004-site-wave2` receives the rebuilt output: the two new pages, updated home, sources, method, `llms.txt`, sitemap and manifest. `CNAME`, `robots.txt`, `_config.yml`, the licences and `changes/` are unchanged. `changes/` stays in the repository and off the published site.

## What stays

The Wave 1 datasets, the ten privacy rules on the privacy page, `noindex, nofollow` on every page, `robots.txt` `Disallow: /`, the DRAFT banner, the "retracted" footer notice, the CSP, `changes/` in the repository, and the licences (AGPL-3.0 for code, CC BY-SA 4.0 for data and text). Nothing is merged or published by this change.

## Success

`python pipeline/popia_gate.py data`, `python pipeline/build_site.py build/site`, `python pipeline/site_gate.py build/site` and `python -m pytest -q` pass; review_kit and gitleaks are clean; sampled rows match their sources.

## Rollback

Close the draft pull requests, or revert the merge commits. Git history is the rollback. No `.bkp` files.

## Seen, not touched

- Wide tables on phones still scroll sideways, as noted in RFC-003.
- `cadence_days` stays `null`; no refresh routine is scheduled.
