import json
from pathlib import Path

import pytest

import data_schemas as ds
from dw_common import DATA_DIR, LABELS

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(ds.VALIDATORS))
def test_committed_data_is_valid(name):
    assert ds.VALIDATORS[name](load(name)) == []


def test_five_labels():
    assert list(LABELS) == ["Proven", "Established", "Alleged", "Disputed", "Not established"]


def test_sources_record_unavailable_reasons():
    sources = {s["id"]: s for s in load("sources.json")["sources"]}
    for sid in ("dirco-treaties-db", "un-digital-library", "harvard-un-votes"):
        assert sources[sid]["status"] == "unavailable"
        assert sources[sid]["unavailable_reason"]
    for sid in ("dirco-ar-2025-26", "pmg-committee-49", "pmg-questions", "treasury-vote6-2026", "dirco-missions"):
        assert sources[sid]["status"] == "ok"
    assert len(sources["dirco-missions"]["extra_urls"]) == 23


def finding(fid):
    return next(f for f in load("audits_budget.json")["findings"] if f["id"] == fid)


def figs(fid):
    return {g["name"]: g["value"] for g in finding(fid)["figures"]}


def test_expenditure_reconciliations():
    u = figs("unauthorised-expenditure")
    assert u["Opening balance"] + u["Confirmed in 2025/26"] == u["Closing balance"] == 1_413_407_000
    i = figs("irregular-expenditure")
    assert i["Opening balance"] + i["Adjustment to opening balance"] == i["Opening balance as restated"]
    assert i["Opening balance as restated"] + i["Confirmed in 2025/26"] == i["Closing balance"] == 2_193_139_000
    f = figs("fruitless-expenditure")
    assert f["Opening balance as restated"] + f["Confirmed in 2025/26"] == f["Closing balance"]


def test_headline_figures():
    a = load("audits_budget.json")
    assert figs("audit-opinion-2025-26")["Understatement of movable tangible capital assets"] == 119_500_000
    assert figs("vacancy-rate")["Vacancy rate 2025/26"] == 26.3
    assert figs("vacancy-rate")["Vacancy rate 2024/25"] == 24.6
    assert a["budget"]["total"]["y2026_27"] == 7227.1
    assert a["performance"]["targets_total"] == 34
    assert a["performance"]["targets_achieved"] == 32


def test_every_finding_has_an_explanation():
    for f in load("audits_budget.json")["findings"]:
        assert f["explanation_quote"]["text"]


def test_oversight_contains_named_questions():
    codes = {q["code"] for q in load("oversight.json")["questions"]["items"]}
    assert {"NW6128", "NW6130", "NW6029", "NW5923", "NW6030", "NW4417"} <= codes


def test_leadership_roles():
    roles = [p["role"] for p in load("leadership.json")["people"]]
    assert roles.count("Minister") == 1 and "Director-General" in roles


def test_missions_cover_every_letter_page():
    import parse_missions
    urls = {e["source_url"] for e in load("missions.json")["entries"]}
    assert urls == {parse_missions.page_url(x) for x in parse_missions.LETTERS}


def mutate(name, fn):
    doc = load(name)
    fn(doc)
    return ds.VALIDATORS[name](doc)


@pytest.mark.parametrize("name,fn", [
    ("sources.json", lambda d: d["sources"][0].update(extra=1)),
    ("sources.json", lambda d: d["sources"][0].update(url="http://dirco.gov.za/")),
    ("sources.json", lambda d: d["sources"][0].update(url="https://example.org/")),
    ("sources.json", lambda d: d["sources"].append(dict(d["sources"][0]))),
    ("sources.json", lambda d: d["sources"][0].update(status="unavailable")),
    ("sources.json", lambda d: d.update(sources=[])),
    ("audits_budget.json", lambda d: d["findings"][0].update(explanation_quote=None)),
    ("audits_budget.json", lambda d: d["findings"][0].update(label="Reported")),
    ("audits_budget.json", lambda d: d["expenditure"]["programmes"][0].update(variance=0)),
    ("audits_budget.json", lambda d: d["budget"]["total"].update(y2026_27=1.0)),
    ("audits_budget.json", lambda d: d["performance"]["targets"].pop()),
    ("audits_budget.json", lambda d: d["performance"]["consular_cases"].update(total=1)),
    ("oversight.json", lambda d: d["questions"]["items"][0].update(date="2020-01-01")),
    ("oversight.json", lambda d: d["questions"]["items"].append(dict(d["questions"]["items"][0]))),
    ("oversight.json", lambda d: d["committee"]["meetings"][0].pop("title")),
    ("leadership.json", lambda d: d["people"][0].update(name="")),
    ("missions.json", lambda d: d["entries"][0].update(accredited_from=[])),
    ("missions.json", lambda d: d["entries"][1]["missions"][0].update(phone="x")),
    ("missions.json", lambda d: d["entries"][1]["missions"][0].update(head_status="vacant")),
])
def test_schema_rejects_bad_data(name, fn):
    assert mutate(name, fn)


def test_repository_layout():
    for rel in ("LICENSE", "LICENSE-DATA", "COMMERCIAL.md", "README.md", "STATUS.md",
                "changes/RFC-001-scoping.md", "changes/RFC-002-wave1-baseline.md"):
        assert (ROOT / rel).is_file(), rel
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Attribution-ShareAlike 4.0" in (ROOT / "LICENSE-DATA").read_text(encoding="utf-8")
