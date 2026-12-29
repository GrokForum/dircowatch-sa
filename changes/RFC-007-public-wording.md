# RFC-007: DIRCO Watch SA public wording

- **Date:** 29 Dec 2026
- **Environment:** development.
- **Pre-change commit:** `96ff5498d9a6958db3883ff3b2516761f6067fde` (`main`).

## Goal

Remove internal preparation labels from the sources page and add a check that blocks internal wording from published pages and the public repository.

## Changes

1. **Sources page.** The 26 source entries previously labelled with an internal preparation name now use plain public wording. The 15 entries already cited by the statements timeline or the UN General Assembly votes read "Used on this site". The other 11 read "Not yet covered". The six entries previously marked as used in a build now also read "Used on this site".
2. **Source categories.** In `data/sources.json`, `pipeline/data_schemas.py` and `pipeline/build_site.py`, the corresponding category values are now `used` and `not_covered`.
3. **Wording check.** New `pipeline/public_wording.py`, adapted from LawWatch SA. The build checks generated content and the repository before writing any output. `pipeline/site_gate.py` checks the built site again, including every file and file name, as well as the repository. Missing files, unreadable files and unusable name lists fail the check.
   - The published site may not contain numbered project-stage labels, change-record identifiers, internal process or approval wording, unfinished notes, internal record identifiers, internal names or local file paths.
   - The repository check covers README.md, STATUS.md, COMMERCIAL.md, `changes/`, data, code, tests and configuration. The repository may name its own numbered change records, in file names and in text, because its change records link to one another. The verbatim third-party licence texts `LICENSE` and `LICENSE-DATA` are excluded. Generated and local folders ignored by git are not checked.
   - Internal names remain stored as SHA-256 hashes in `pipeline/banned_terms.sha256`. Names that are also public site names or the names of public officials are stored as hashes in `pipeline/context_terms.sha256` and are blocked only when used to describe an internal role.
   - Ordinary uses of the word for a movement of water or weather, such as "heat wave" in a source title, are not blocked.
4. **Documentation.** Internal wording was removed from `README.md`, `STATUS.md` and earlier change records. Two change records and one test file were renamed to plain descriptions.
5. **Tests.** New `tests/test_public_wording.py` checks blocked wording, ordinary source wording, encoded variants, missing or unreadable inputs, the current site, source labels, and a control that disables each rule and confirms that the checks detect the missing rule.

## What stays

All facts, source links, quotations and datasets other than the source-category values; the ten privacy rules word for word; `noindex, nofollow` on every page; `robots.txt` `Disallow: /`; the DRAFT banner; the footer; the licences; and the publication settings. Nothing is merged or published by this change.

## Success

`python pipeline/popia_gate.py data`, `python pipeline/build_site.py build/site`, `python pipeline/site_gate.py build/site` and `python -m pytest -q` pass. The built site contains no internal preparation labels.

## Rollback

Close the draft pull request, or revert the merge commit on `main` to restore the state of `96ff5498d9a6958db3883ff3b2516761f6067fde`. Git history is the rollback.

## Status

Prepared as a draft pull request.
