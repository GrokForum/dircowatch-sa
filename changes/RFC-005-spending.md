# RFC-005: DIRCO Watch SA spending, travel and summits

- **Date:** 29 Dec 2026
- **Environment:** DEV (branch `rfc/005-spending`, draft pull request). The matching site-repository branch is `rfc/005-site-spending` in `GrokForum/dircowatch-site`.
- **Status:** DRAFT, pending review. Merging and publishing need review and a separate owner GO.
- **Pre-change commit:** `952c77ec` (`main`, RFC-004 squash merge).
- **Request:** owner request of 29 Dec 2026 (03:56 SAST) for a DIRCO Watch breakdown of travel and other expenditure, including what it costs to host a summit or travel to one.

## Goal

Add a `/spending/` page, linked from the navigation and the home page, that sets out DIRCO spending by financial year, the published costs of summits South Africa hosted, and the published costs of travel to summits and missions abroad. Every figure carries its source, page or table reference, year or period, currency and amount type. Nothing is estimated, interpolated or added across amount types.

## Changes

1. **Data.** New `data/spending.json` (`dircowatch.spending/v1`) with 92 figure rows:
   - `annual`: 60 rows for 2020/21 to 2025/26 from the annual reports' appropriation statements and notes: final appropriation, actual expenditure, travel and subsistence (total, local and foreign), operating leases, consultants (business and advisory services), catering, venues and facilities, and transfers to foreign governments and international organisations. The 2025/26 financial statements are taken from the copy of the Annual Report published by PMG, because the PDF on dirco.gov.za ends at page 275, before Part F.
   - `summits`: 18 rows. G20: two proposed budgets from NW315 (Leaders' Summit only, and the Sherpa Track meetings plus the Summit), three Treasury allocations (R25 million in 2024/25, R191.5 million in 2025/26, R100 million in 2025/26), DIRCO's reported G20 presidency cost and private-sector sponsorships from NW97, national departments' spending as reported by National Treasury in NW97, and sponsorship amounts from the annual reports. BRICS: DIRCO's reported cost of hosting the XV BRICS Summit (NW3244). SADC: DIRCO's reported cost of hosting the 46th SADC Summit in Durban in August 2026, with the annexure breakdown (NW4654).
   - `travel`: 14 rows from parliamentary replies NW2595, NW84, NW1112 and NW4417: trips to the UN General Assembly, the BRICS Summit in Kazan, the G20 Summit in Rio de Janeiro, the AU Summit, SADC meetings, TICAD and the China State Visit, plus totals for the Minister and delegation and for each Deputy Minister.
   - `not_published`: 4 items that are not published as separate figures, with where they were looked for.
   - Amount types: budget, appropriated, actual, received (sponsorship income) and receivable (sponsorship recorded as owed). The page states that all amounts are nominal and not adjusted for inflation.
2. **Source register.** `data/sources.json`: 17 sources added (five earlier annual reports, the PMG copy of the 2025/26 Annual Report, three National Treasury Vote 6 documents and eight parliamentary replies). New use value `spending`, shown as "Spending" on the sources page.
3. **Page.** `pipeline/build_site.py` adds `/spending/` with tables for yearly spending, travel and subsistence, other lines, summits hosted, travel, and items not published, plus a small inline SVG bar chart of local and foreign travel and subsistence by year. The page is linked from the navigation, the home page, `llms.txt`, the sitemap and the manifest, and the method page gains a spending selection rule.
4. **Validation.** `pipeline/data_schemas.py` validates the new dataset: every row needs an id, a source id and URL, a reference, an amount type, a currency (ZAR), a year or period and an amount; annual rows must cover every line for every year; local and foreign travel must add up to the travel total; `static.pmg.org.za` is added to the allowed source hosts. `pipeline/site_gate.py` requires the new page.
5. **Tests.** New `tests/test_spending.py`: schema validity, a pinned SHA-256 of every row's id, amount, amount type, currency and source, headline figures, and negative cases for an altered amount, a missing source, a missing or unknown amount type, a wrong currency, a bad year, a broken travel split, a relabelled appropriation line and an unregistered source.

## What stays

The Wave 1 and Wave 2 datasets and pages, the ten privacy rules on the privacy page, `noindex, nofollow` on every page, `robots.txt` `Disallow: /`, the DRAFT banner, the "retracted" footer notice, the CSP, `changes/` in the repository, and the licences (AGPL-3.0 for code, CC BY-SA 4.0 for data and text). Nothing is merged or published by this change.

## Success

`python pipeline/popia_gate.py data`, `python pipeline/build_site.py build/site`, `python pipeline/site_gate.py build/site` and `python -m pytest -q` pass; review_kit and gitleaks are clean; figures match their sources.

## Rollback

Close the draft pull requests, or revert the merge commits. Git history is the rollback. No `.bkp` files.

## Seen, not touched

- Wide tables on phones still scroll sideways, as noted in RFC-003.
- `cadence_days` stays `null`; no refresh routine is scheduled.

## Addition: named G20 sponsors (29 Dec 2026)

- **Request:** owner request of 29 Dec 2026 to include the G20 sponsors.
- **Pre-change commit:** `b65fc9286ce224b80197dea87d3c9db61482fbe8` (previous head of `rfc/005-spending`).
- **Data.** `data/spending.json` gains `g20_sponsors`: 40 entries for 2025/26 from Annexure 1H of DIRCO's Annual Report 2025/26 (PDF pages 399, 400 and 402), 16 received in cash and 24 in kind. The five 2025/26 in-kind entries described only as "Various" (PDF pages 400 and 401) are recorded separately so the in-kind total can be checked. No new sources are needed.
- **Validation.** `pipeline/data_schemas.py` checks sponsor types, units, amounts, sources, duplicates and reconciliation to the annual report totals. `pipeline/popia_gate.py` checks that sponsor links match the registered source. `pipeline/site_gate.py` checks the rendered sponsor section against the data.
- **Page.** `pipeline/build_site.py` splits the summits table into G20 and other summits and places the sponsors table and a comparison with the NW97 total under G20. The method page names the source of the sponsor list. The comparison shows calculated sums of cash and in-kind receipts only to show the difference from NW97; receivables are excluded.
- **Tests.** `tests/test_spending.py` pins the sponsor section and tests invalid data and altered rendered pages.
- **Rollback.** Revert the commit that adds the sponsors. Licences, DRAFT status and `noindex, nofollow` stay unchanged.
- **Correction (29 Dec 2026):** the excluded R60,000 "Various" in-kind entry on PDF page 400 is now attributed to Cotonou instead of Conakry, the pinned sponsor digest is updated, and the comparison with NW97 states that the difference includes the R1,968,000 in excluded entries.
