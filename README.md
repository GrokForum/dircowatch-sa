# DIRCO Watch SA

A fact-first, zero-bias public tracker of South Africa's Department of International Relations and Cooperation (DIRCO) as an institution.

## Scope

DIRCO Watch SA covers the department as an institution: leadership, missions abroad, audits, budget, property, vacancies, performance against the department's own targets, and parliamentary oversight.

## Stance

- No editorialising. Each fact carries its source link and one of five labels: Proven, Established, Alleged, Disputed, Not established.
- Findings and the department's own explanations are shown side by side.
- Problems and routine or achieved work from the same sources are both recorded.

## Status

The site includes the source register, the 2025/26 audit, budget and performance baseline, parliamentary oversight, and the leadership and missions directory. The generated site is a DRAFT and is not indexed.

## Layout

- `data/`: source register and datasets
- `pipeline/`: parsers, schemas, data gate, site builder and site gate
- `tests/`: pytest suite
- `changes/`: change records

## Build and check

```
python -m pip install -r requirements.txt
python pipeline/popia_gate.py data
python pipeline/build_site.py build/site
python pipeline/site_gate.py build/site
python -m pytest -q
```

To refresh the missions directory, download the pages with `python pipeline/parse_missions.py --fetch raw/missions` and parse them with `python pipeline/parse_missions.py raw/missions data/missions.json --as-of YYYY-MM-DD`.

## Change control

Change records live in `changes/` in this repository and are not copied to the published site.

## Licences

- Software: AGPL-3.0 (`LICENSE`)
- Editorial text and arrangement: CC BY-SA 4.0 (`LICENSE-DATA`)
- Closed or proprietary use: `COMMERCIAL.md`

Official and third-party source material stays under the source's terms.

## Contact

privacy@grokforum.site
