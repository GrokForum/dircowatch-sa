"""RFC-005: spending page figures, schema rules and gates."""
import copy
import hashlib
import json
from pathlib import Path

import data_schemas as ds
import popia_gate

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# SHA-256 of every spending row's id, amount, amount type, currency and source, in file order.
PINNED_FIGURES = "e990183385c4f5cc4699d90c7bededf3e94fd274a92ce7f369770d736d2b681d"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def rows(doc):
    return doc["annual"] + doc["summits"] + doc["travel"]


def digest(doc):
    canon = json.dumps([[r["id"], r["amount_rand"], r["amount_type"], r["currency"], r["source_id"]] for r in rows(doc)],
                       separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


def by_id(doc):
    return {r["id"]: r for r in rows(doc)}


def test_spending_schema_valid():
    doc = load("spending.json")
    assert ds.validate_spending(doc) == []
    assert popia_gate.check_tree(DATA) == []


def test_spending_figures_are_pinned():
    doc = load("spending.json")
    assert len(rows(doc)) == 92
    assert digest(doc) == PINNED_FIGURES


def test_headline_figures():
    r = by_id(load("spending.json"))
    assert r["travel_total-2025-26"]["amount_rand"] == 437972000
    assert r["travel_foreign-2025-26"]["amount_rand"] == 333471000
    assert r["travel_local-2025-26"]["amount_rand"] == 104501000
    assert r["travel_total-2020-21"]["amount_rand"] == 66693000
    assert r["g20-dirco-cost"]["amount_rand"] == 391161972.93
    assert r["g20-dirco-cost"]["amount_type"] == "actual"
    assert r["g20-national-departments"]["amount_rand"] == 1032000000
    assert r["g20-sponsorships"]["amount_type"] == "received"
    assert r["g20-budget-leaders-summit"]["amount_type"] == "budget"
    assert r["g20-baseline-2025-26"]["amount_type"] == "appropriated"
    assert r["brics-2023-dirco-cost"]["amount_rand"] == 104350405.79
    assert r["sadc-2026-annexure-total"]["amount_rand"] == 396832532
    assert r["travel-brics-kazan-2024"]["amount_rand"] == 811478.60
    assert r["actual_expenditure-2023-24"]["amount_rand"] == 7268318000
    assert r["final_appropriation-2023-24"]["amount_type"] == "appropriated"


def test_altered_amount_fails_pin():
    doc = load("spending.json")
    doc["summits"][6]["amount_rand"] += 1
    assert digest(doc) != PINNED_FIGURES


def test_missing_source_rejected():
    doc = load("spending.json")
    doc["annual"][0]["source_url"] = ""
    assert ds.validate_spending(doc)
    doc = load("spending.json")
    doc["travel"][0]["source_id"] = ""
    assert ds.validate_spending(doc)


def test_missing_amount_type_year_or_currency_rejected():
    for section, key, value in (("annual", "amount_type", ""), ("summits", "amount_type", "estimate"),
                                ("travel", "currency", "USD"), ("annual", "year", "2025")):
        doc = load("spending.json")
        doc[section][0][key] = value
        assert ds.validate_spending(doc), (section, key)
    doc = load("spending.json")
    del doc["summits"][0]["currency"]
    assert ds.validate_spending(doc)


def test_travel_split_must_add_up():
    doc = load("spending.json")
    next(r for r in doc["annual"] if r["id"] == "travel_local-2024-25")["amount_rand"] += 1000
    assert any("add up" in e for e in ds.validate_spending(doc))


def test_budget_row_cannot_be_relabelled_as_appropriation_line():
    doc = load("spending.json")
    next(r for r in doc["annual"] if r["id"] == "final_appropriation-2022-23")["amount_type"] = "actual"
    assert ds.validate_spending(doc)


def test_unregistered_source_fails_gate(tmp_path):
    for p in DATA.glob("*.json"):
        (tmp_path / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    doc = load("spending.json")
    doc["travel"][0]["source_id"] = "not-registered"
    (tmp_path / "spending.json").write_text(json.dumps(doc), encoding="utf-8")
    assert any("not-registered" in f for f in popia_gate.check_tree(tmp_path))


def test_spending_page(built):
    page = (built / "spending" / "index.html").read_text(encoding="utf-8")
    home = (built / "index.html").read_text(encoding="utf-8")
    assert 'href="/spending/"' in home
    assert 'href="/spending/"' in page
    assert "nominal rand amounts" in page and "not adjusted for inflation" in page
    for text in ("R437,972,000", "R391,161,972.93", "R1,032,000,000", "R104,350,405.79", "R396,832,532",
                 "R811,478.60", "R3,385,949.98", "R43,170,138"):
        assert text in page, text
    for text in ("Budget", "Appropriated", "Actual", "Received", "Receivable"):
        assert f'<span class="label">{text}</span>' in page
    assert "<svg" in page
    assert "Not published" in page
    assert 'content="noindex, nofollow"' in page and "DRAFT" in page
