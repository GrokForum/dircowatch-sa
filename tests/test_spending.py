"""RFC-005: spending page figures, schema rules and gates."""
import copy
import hashlib
import json
from pathlib import Path

import data_schemas as ds
import popia_gate
import site_gate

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


# SHA-256 of the whole sponsor section, including names, purposes, units, types and sources.
PINNED_SPONSORS = "8fb7d216a85965cf4c31232afae1fda88989e47328417e54943629bc7c76fbfd"


def sponsor_digest(doc):
    canon = json.dumps(doc["g20_sponsors"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


def test_g20_sponsors_are_pinned():
    doc = load("spending.json")
    sponsors = doc["g20_sponsors"]["rows"]
    assert len(sponsors) == 40
    cash = [r for r in sponsors if r["amount_type"] == "received"]
    kind = [r for r in sponsors if r["amount_type"] == "in-kind"]
    assert (len(cash), sum(r["amount_rand"] for r in cash)) == (16, 182300000)
    assert (len(kind), sum(r["amount_rand"] for r in kind)) == (24, 85275000)
    assert sum(r["amount_rand"] for r in doc["g20_sponsors"]["other_in_kind"]) == 1968000
    assert (sponsors[0]["sponsor"], sponsors[0]["amount_as_published"]) == ("Peoples Republic of China", "41,400")
    assert (sponsors[-1]["sponsor"], sponsors[-1]["amount_as_published"]) == ("United Arab Emerates", "34,302")
    assert sponsor_digest(doc) == PINNED_SPONSORS
    doc["g20_sponsors"]["rows"][1]["sponsor"] = "Another company"
    assert sponsor_digest(doc) != PINNED_SPONSORS


def test_invalid_g20_sponsors_rejected():
    cases = [
        ("amount_rand", 1),
        ("source_unit", "rand"),
        ("amount_as_published", "41,401"),
        ("amount_type", "pledged"),
        ("amount_type", "in-kind"),
        ("amount_type", "actual"),
        ("currency", "USD"),
        ("period", "2024/25"),
        ("sponsor", ""),
        ("source_url", "http://static.pmg.org.za/DIRCO_ANNUAL_REPORT_2025-2026.pdf#page=399"),
        ("source_url", "https://static.pmg.org.za/DIRCO_ANNUAL_REPORT_2025-2026.pdf#page=400"),
        ("reference", "Annexure 1H, PDF page 400"),
        ("id", "g20-sponsorships"),
    ]
    for key, value in cases:
        doc = load("spending.json")
        doc["g20_sponsors"]["rows"][0][key] = value
        assert ds.validate_spending(doc), (key, value)
    doc = load("spending.json")
    duplicate = copy.deepcopy(doc["g20_sponsors"]["rows"][0])
    duplicate["id"] = "g20-sponsor-copy"
    doc["g20_sponsors"]["rows"].append(duplicate)
    assert any("duplicate sponsorship" in e for e in ds.validate_spending(doc))
    doc = load("spending.json")
    doc["g20_sponsors"]["rows"].pop(0)
    assert any("do not add up" in e for e in ds.validate_spending(doc))
    doc = load("spending.json")
    del doc["g20_sponsors"]
    assert ds.validate_spending(doc)
    doc = load("spending.json")
    doc["g20_sponsors"]["comparison_id"] = "g20-dirco-cost"
    assert ds.validate_spending(doc)


def test_g20_sponsor_source_fails_data_gate(data_copy):
    p = data_copy / "spending.json"
    doc = load("spending.json")
    doc["g20_sponsors"]["rows"][0]["source_id"] = "not-registered"
    p.write_text(json.dumps(doc), encoding="utf-8")
    assert any("rows[0].source_id" in f for f in popia_gate.check_tree(data_copy))

    p.write_text(json.dumps(load("spending.json")), encoding="utf-8")
    register_path = data_copy / "sources.json"
    register = json.loads(register_path.read_text(encoding="utf-8"))
    for src in register["sources"]:
        if src["id"] == "pmg-dirco-ar-2025-26":
            src["url"] = "https://static.pmg.org.za/another-report.pdf"
    register_path.write_text(json.dumps(register), encoding="utf-8")
    assert any("sponsor source URL does not match" in f for f in popia_gate.check_tree(data_copy))


def test_g20_sponsors_page(built):
    page = (built / "spending" / "index.html").read_text(encoding="utf-8")
    start = page.index('id="g20-sponsors"')
    end = page.index('id="other-summits"')
    assert page.index('id="g20"') < start < end
    section = page[start:end]
    for text in ("Peoples Republic of China", "Absa", "MUZP (Pty) Ltd", "Hyndai Korea", "United Arab Emerates",
                 "R182,300,000", "R85,275,000", "R267,575,000", "R290,556,901.41", "R22,981,901.41",
                 "do not add up", "In-kind (received)", "Received (cash)"):
        assert text in section, text
    assert site_gate.check_sponsors(page) == []


def test_changed_g20_sponsors_fail_site_gate(built):
    page = (built / "spending" / "index.html").read_text(encoding="utf-8")
    assert site_gate.check_sponsors(page.replace("<td>Absa</td>", "<td>Other Bank</td>"))
    assert site_gate.check_sponsors(page.replace("R22,981,901.41", "R0"))
    assert site_gate.check_sponsors(page.replace('id="g20-sponsors"', 'id="removed"'))
