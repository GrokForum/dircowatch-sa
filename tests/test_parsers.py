import json

import pytest

import parse_leadership
import parse_missions

EMAIL = "office" + "@" + "example.org"


def entry(title, body):
    return (f'<div class="eael-accordion-list"><div><span class="eael-accordion-tab-title">{title}</span></div>'
            f'<div class="eael-accordion-content clearfix">{body}</div></div>')


def row(left, right):
    return f"<table><tr><td>{left}</td><td>{right}</td></tr></table>"


LISTING = (f"<p>South African Embassy<br>1 Example Street<br>Testville</p><p>Tel: + 44 20 0000 0000</p>"
           f'<p>E-mail:<br><a href="mailto:{EMAIL}">{EMAIL}</a></p>')


def test_mission_fields_and_no_contacts():
    html = entry("Testland", row(LISTING, "<p>*Ambassador &#8211; HE Ms A B</p><p>First Secretary – C D</p>"))
    [e] = parse_missions.parse_page(html, "https://dirco.gov.za/x/", {"Testland": ["Testville"]})
    m = e["missions"][0]
    assert m == {"mission": "South African Embassy", "mission_type": "Embassy", "city": "Testville",
                 "head_title": "Ambassador", "head_name": "HE Ms A B", "head_status": "listed", "note": None}
    dumped = json.dumps(e)
    for leaked in (EMAIL, "0000", "Example Street", "C D"):
        assert leaked not in dumped


def test_vacant_and_unknown_city():
    html = entry("Testland", row(LISTING, "High Commissioner – Vacant"))
    [e] = parse_missions.parse_page(html, "u", {})
    m = e["missions"][0]
    assert (m["head_status"], m["head_name"], m["city"]) == ("vacant", None, None)


def test_accreditation_only():
    [e] = parse_missions.parse_page(entry("Testland", "<p>Representation accredited from <b>Rome,</b> Italy.</p>"), "u", {})
    assert e["accredited_from"] == ["Representation accredited from Rome, Italy."]
    assert e["missions"] == []


def test_sections():
    html = (entry("A", "<p>Representation accredited from X.</p>")
            + '<h2 class="elementor-heading-title">South African Representation in International Organisations Abroad</h2>'
            + entry("B", "<p>Representation accredited from Y.</p>"))
    assert [e["section"] for e in parse_missions.parse_page(html, "u", {})] == ["country", "international_organisation"]


def test_single_cell_listing_uses_outside_head():
    body = f"<table><tr><td>{LISTING}</td></tr></table><p>*Ambassador – HE Mr E F</p>"
    [e] = parse_missions.parse_page(entry("Testland", body), "u", {})
    assert e["missions"][0]["head_name"] == "HE Mr E F"


def test_city_in_title_wins():
    assert parse_missions.find_city(["Consulate – Barcelona", "Madrid Road"], ["Madrid", "Barcelona"]) == "Barcelona"


def test_empty_page_fails(tmp_path):
    (tmp_path / "a.html").write_text("<html></html>", encoding="utf-8")
    with pytest.raises(ValueError):
        parse_missions.build(tmp_path, "2026-12-28")


def test_leadership_parser():
    html = ('<h4 class="elementor-heading-title">Ms A B\n</h4><span class="elementor-heading-title">Minister</span>'
            '<a href="https://dirco.gov.za/ab/"><strong>Profile</strong></a>')
    doc = parse_leadership.parse(html, "2026-12-28")
    assert doc["people"][0]["name"] == "Ms A B" and doc["people"][0]["role"] == "Minister"
    with pytest.raises(ValueError):
        parse_leadership.parse("", "2026-12-28")
