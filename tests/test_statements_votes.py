import json
from pathlib import Path

import data_schemas as ds
import popia_gate

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_statements_cover_2026_archive():
    doc = load("statements.json")
    assert ds.validate_statements(doc) == []
    items = doc["items"]
    assert len(items) == 114
    assert sum(1 for x in items if x["kind"] == "Media statement") == 110
    assert sum(1 for x in items if x["kind"] == "Joint communiqué") == 4
    assert sum(1 for x in items if x["document_url"]) == 8
    assert doc["period_start"] == "2026-01-03"
    assert doc["period_end"] == "2026-12-28"
    assert items[0]["title"] == "South Africa condemns US military strikes against Cuba"
    assert all(x["label"] == "Proven" for x in items)


def test_unga_votes_counts_and_south_africa():
    doc = load("unga_votes.json")
    assert ds.validate_unga_votes(doc) == []
    votes = doc["votes"]
    assert len(votes) == 288
    assert sum(1 for x in votes if x["stage"] == "Committee") == 284
    assert sum(1 for x in votes if x["stage"] == "Plenary") == 4
    by_source = {}
    for x in votes:
        by_source[x["source_id"]] = by_source.get(x["source_id"], 0) + 1
    assert by_source["un-c1-80-inf3-add1"] == 160
    assert by_source["un-c2-80-inf1-add1"] == 45
    assert by_source["un-c4-80-inf3-add1"] == 20
    assert by_source["un-c2-81-inf1-add1"] == 43
    assert by_source["un-c3-80-sr42"] == 6
    assert by_source["un-c3-80-sr43"] == 3
    assert by_source["un-c3-80-sr52"] == 1
    assert by_source["un-a-80-568"] == 2
    assert by_source["un-a-80-568-add1"] == 2
    assert by_source["un-a-80-568-add2"] == 2
    assert sum(1 for x in votes if x["body"] == "Third Committee") == 10
    assert sum(1 for x in votes if x["body"] == "Fifth Committee") == 6
    positions = {}
    for x in votes:
        positions[x["south_africa"]] = positions.get(x["south_africa"], 0) + 1
    assert positions == {"In favour": 245, "Against": 13, "Abstaining": 30}
    reversed_rows = [x for x in votes if x["note"] and "reverse order" in x["note"]]
    assert {x["proposal"] for x in reversed_rows} == {
        "A/C.2/80/L.62", "A/C.2/80/L.63", "A/C.2/80/CRP.2",
        "A/C.5/80/L.12", "Oral amendment to section XVII of A/C.5/80/L.5", "A/C.5/80/L.25",
        "Oral amendment to A/C.5/80/L.32/Rev.1",
    }
    assert all(x["south_africa"] in ("Against", "Abstaining") for x in reversed_rows)
    assert all(x["date"] >= y["date"] for x, y in zip(votes, votes[1:]))
    assert [x["id"] for x in votes] == [f"V{i:03d}" for i in range(1, len(votes) + 1)]
    registered = {s["id"] for s in load("sources.json")["sources"]}
    assert all(x["source_id"] in registered for x in votes)


def test_statements_votes_pages(built):
    statements = (built / "statements" / "index.html").read_text(encoding="utf-8")
    votes = (built / "votes" / "index.html").read_text(encoding="utf-8")
    assert "South Africa condemns US military strikes against Cuba" in statements
    assert statements.count("<tr>") == 115
    assert "A/RES/80/209" in votes and "A/RES/81/141" in votes
    assert "decision 80/506" in votes
    assert "A/C.3/80/L.57" in votes and "A/C.5/80/L.32/Rev.1" in votes
    assert votes.count("<tr>") == 289 + 4
    assert 'href="/statements/"' in (built / "index.html").read_text(encoding="utf-8")
    assert 'href="/votes/"' in (built / "index.html").read_text(encoding="utf-8")


def test_statement_duplicate_url_rejected():
    doc = load("statements.json")
    doc["items"][1]["source_url"] = doc["items"][0]["source_url"]
    assert any("duplicate" in e for e in ds.validate_statements(doc))


def test_vote_bad_position_rejected():
    doc = load("unga_votes.json")
    doc["votes"][0]["south_africa"] = "Yes"
    assert ds.validate_unga_votes(doc)


def test_vote_unexplained_tally_mismatch_rejected():
    doc = load("unga_votes.json")
    row = next(x for x in doc["votes"] if x["note"] is None and x["stage"] == "Committee")
    row["listed_in_favour"] += 1
    assert any("tally" in e for e in ds.validate_unga_votes(doc))


def test_new_sources_are_reachable_in_register():
    sources = {s["id"]: s for s in load("sources.json")["sources"]}
    for sid in ("dirco-media-statement-archive", "un-c1-80-inf3-add1", "un-c2-80-inf1-add1",
                "un-c4-80-inf3-add1", "un-c2-81-inf1-add1", "un-a-80-pv2", "un-a-80-pv3",
                "un-digital-library-voting-4096559", "un-digital-library-voting-4136242",
                "un-c3-80-sr42", "un-c3-80-sr43", "un-c3-80-sr52", "un-a-80-568",
                "un-a-80-568-add1", "un-a-80-568-add2"):
        assert sources[sid]["status"] == "ok"
    assert popia_gate.check_tree(DATA) == []


def test_vote_titles_have_no_layout_marker():
    # A/C.1/80/INF/3/Add.1 prints a separate "OPEN" marker on its own line under three titles.
    votes = load("unga_votes.json")["votes"]
    assert not [x["id"] for x in votes if x["title"].endswith(" OPEN") or " OPEN " in x["title"]]
    titles = {x["proposal"]: x["title"] for x in votes}
    assert titles["A/C.1/80/L.43"] == "Comprehensive Nuclear-Test-Ban Treaty"
    assert titles["A/C.1/80/L.26"] == "Ethical imperatives for a nuclear-weapon-free world"
