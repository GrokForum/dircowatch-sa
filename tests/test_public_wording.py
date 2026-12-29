"""Public wording gate: internal wording must stop the build and the site gate."""
import hashlib
import json
import shutil

import pytest

import build_site
import data_schemas as ds
import public_wording as pw
import site_gate

from conftest import ROOT


W = "Wa" + "ve 2"

BLOCKED = [
    (W, "intermediate-stage label"),
    ("wa" + "ve1", "intermediate-stage label"),
    ("WA" + "VE-3", "intermediate-stage label"),
    ("Wa" + "ves two", "intermediate-stage label"),
    ("Used in this " + "bui" + "ld", "intermediate-stage label"),
    ("first " + "sli" + "ce", "intermediate-stage label"),
    ("RF" + "C-007", "change-record identifier"),
    ("RF" + "C-WD-006", "change-record identifier"),
    ("Review" + "er A", "process wording"),
    ("Review" + "er B", "process wording"),
    ("review" + "ers", "process wording"),
    ("review" + "_kit", "process wording"),
    ("hand" + "off", "process wording"),
    ("hand" + "-off", "process wording"),
    ("G" + "O publish", "approval wording"),
    ("NO-" + "G" + "O", "approval wording"),
    ("D" + "W-ALL", "approval wording"),
    ("C" + "AB", "environment or process code"),
    ("D" + "EV/" + "T" + "EST/" + "P" + "ROD", "environment or process code"),
    ("draft" + "ing note", "unfinished note"),
    ("TO" + "DO", "unfinished note"),
    ("FIX" + "ME", "unfinished note"),
    ("IN" + "C-WN-2000-001", "internal record identifier"),
    ("t" + "123u", "message identifier"),
    ("/" + "home/" + "b" + "ox/file", "local path"),
    ("/" + "home/" + "b" + "ox", "local path"),
    ("/" + "work" + "space", "local path"),
    ("/" + "t" + "mp/file", "local path"),
    ("fi" + "le://" + "/file", "local path"),
]


def labels(text, suffix=".html", docs=False, names=None):
    return {label for _, label in pw.scan_text(text, names or pw.load_names(), suffix, docs=docs)}


@pytest.mark.parametrize("index", range(len(BLOCKED)))
def test_blocked_wording(index):
    text, expected = BLOCKED[index]
    assert expected in labels(text)


@pytest.mark.parametrize("text", [
    "Wave of protests and a heat wave",
    "Tidal waves reach the coast",
    "Microwave and waveform",
    "Wa" + "ves in the Indian Ocean",
    "Reported capture of a pilot",
    "Vacancies advertised in phases",
    "Handover of equipment",
    "The department will go ahead and test the service.",
    "Cabo Verde",
    "Mr Ronald Lamola",
    "Sister sites: PoliticianWatch SA and PublicFunds",
    "Anything naming a private person gets a privacy review before it's published.",
    "DRAFT",
    "Not yet covered",
    "Used on this site",
])
def test_ordinary_public_wording_passes(text):
    assert labels(text) == set()


@pytest.mark.parametrize("text,suffix", [
    ("&#87;" + "ave&#32;2", ".html"),
    ("%57" + "ave%202", ".html"),
    ("Wa<span></span>" + "v" + "e 2", ".html"),
    ("<b>Wa" + "v" + "e</b><b>2</b>", ".html"),
    ("Wa\u200b" + "ve 2", ".html"),
    ("Wa" + "ve\n2", ".html"),
    ("<!-- Wa" + "ve 2 -->", ".html"),
    (json.dumps({"note": W}).replace("W", "\\u0057"), ".json"),
    ("Ｗａ" + "ｖｅ ２", ".html"),
])
def test_encoded_or_split_wording_fails(text, suffix):
    assert "intermediate-stage label" in labels(text, suffix)


def test_file_name_is_checked():
    failures = pw.check_generated({"wa" + "ve-2/index.html": "<p>Fine</p>"})
    assert any("file name" in f for f in failures)


def test_current_built_site_and_repository_pass(built):
    assert pw.scan_tree(built) == []
    assert pw.scan_repository(ROOT) == []
    assert site_gate.check_site(built) == []
    for p in built.rglob("*"):
        if p.is_file():
            assert "wave" not in p.read_text(encoding="utf-8").lower()


@pytest.mark.parametrize("rel", ["sources/index.html", "llms.txt", "manifest.json", "sitemap.xml", "404.html"])
def test_built_file_with_stage_label_fails_site_gate(site, rel):
    p = site / rel
    text = p.read_text(encoding="utf-8")
    if rel == "manifest.json":
        doc = json.loads(text)
        doc["note"] = W
        text = json.dumps(doc)
    elif rel.endswith(".html"):
        text = text.replace("</main>", f"<p>{W}</p></main>")
    else:
        text += f"\n{W}\n" if rel.endswith(".txt") else f"\n<!-- {W} -->\n"
    p.write_text(text, encoding="utf-8")
    failures = site_gate.check_site(site)
    assert any(f.startswith(rel + ":") and "internal wording (intermediate-stage label)" in f
               for f in failures)


@pytest.fixture
def repo(tmp_path):
    out = tmp_path / "repo"
    shutil.copytree(ROOT, out, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", ".pytest_cache", ".venv", "build", "raw", "logs"))
    return out


@pytest.mark.parametrize("rel", [
    "README.md", "STATUS.md", "COMMERCIAL.md", "changes/RFC-001-scoping.md",
    "changes/new-record.md", "data/sources.json", "pipeline/build_site.py",
])
def test_repository_internal_wording_fails(repo, built, rel):
    p = repo / rel
    original = p.read_text(encoding="utf-8") if p.exists() else ""
    bads = [W, "IN" + "C-WN-2000-001", "Review" + "er A", "/" + "work" + "space/x"]
    for bad in bads:
        p.write_text(original + "\n" + bad + "\n", encoding="utf-8")
        failures = pw.scan_file(p, rel, pw.load_names(), docs=True)
        assert any("internal wording" in f for f in failures), rel
    p.write_text(original + "\n" + W + "\n", encoding="utf-8")
    failures = site_gate.check_site(built, repo_root=repo)
    assert any(f.startswith("repository/" + rel + ":") and "internal wording" in f for f in failures)


def test_only_own_change_record_numbers_allowed_in_repository(repo):
    assert pw.scan_text("See RFC-007 and changes/RFC-007-public-wording.md", pw.load_names(), docs=True) == []
    assert labels("RF" + "C-WD-006", ".md", docs=True) == {"change-record identifier"}
    assert labels("RF" + "C-007", ".html", docs=False) == {"change-record identifier"}
    (repo / "changes" / ("wa" + "ve2.md")).write_text("Fine", encoding="utf-8")
    assert any("file name" in f for f in pw.scan_repository(repo))


def _synthetic(monkeypatch, tmp_path):
    one = "zq" + "synthetic"
    two = "zq" + "context"
    a = tmp_path / "names.sha256"
    b = tmp_path / "context.sha256"
    a.write_text(hashlib.sha256(one.encode()).hexdigest() + "\n"
                 + hashlib.sha256((one + " group").encode()).hexdigest() + "\n")
    b.write_text(hashlib.sha256(two.encode()).hexdigest() + "\n")
    monkeypatch.setattr(pw, "NAMES_FILE", a)
    monkeypatch.setattr(pw, "CONTEXT_FILE", b)
    return one, two


def test_internal_names_detected_without_printing_them(monkeypatch, tmp_path, repo, site):
    one, two = _synthetic(monkeypatch, tmp_path)
    p = site / "sources" / "index.html"
    p.write_text(p.read_text(encoding="utf-8") + f"<!-- {one.upper()} -->", encoding="utf-8")
    d = repo / "STATUS.md"
    d.write_text(d.read_text(encoding="utf-8") + f"\nApproved by {two}\n", encoding="utf-8")
    failures = site_gate.check_site(site, repo_root=repo)
    wording = [f for f in failures if "internal wording (internal name)" in f]
    assert any(f.startswith("sources/index.html:") for f in wording)
    assert any(f.startswith("repository/STATUS.md:") for f in wording)
    assert all(one not in f.lower() and two not in f.lower() for f in wording)
    names = pw.load_names()
    assert labels(one + " group", names=names) == {"internal name"}
    assert labels(f"The {two} website", names=names) == set()
    assert labels("x" + one + "x", names=names) == set()


def test_name_lists_hold_only_hashes():
    for path in (pw.NAMES_FILE, pw.CONTEXT_FILE):
        lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")]
        assert lines
        assert all(len(l) == 64 and set(l) <= set("0123456789abcdef") for l in lines)


@pytest.mark.parametrize("which", ["NAMES_FILE", "CONTEXT_FILE"])
@pytest.mark.parametrize("content", [None, "", "not-a-hash\n"])
def test_unusable_name_list_fails_closed(monkeypatch, tmp_path, built, which, content):
    p = tmp_path / "list.sha256"
    if content is not None:
        p.write_text(content, encoding="utf-8")
    monkeypatch.setattr(pw, which, p)
    assert any("fails closed" in f for f in pw.scan_tree(built))
    assert any("fails closed" in f for f in pw.scan_repository(ROOT))
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="public wording gate failed"):
        build_site.build(out)
    assert not out.exists()


@pytest.mark.parametrize("kind", ["missing", "empty", "binary", "symlink"])
def test_unreadable_or_missing_site_fails_closed(tmp_path, kind):
    root = tmp_path / "site"
    if kind != "missing":
        root.mkdir()
    if kind == "binary":
        (root / "bad.bin").write_bytes(b"\xff\xfe")
    if kind == "symlink":
        target = tmp_path / "target.txt"
        target.write_text("Fine", encoding="utf-8")
        (root / "link.txt").symlink_to(target)
    assert any("fails closed" in f for f in pw.scan_tree(root))


@pytest.mark.parametrize("rel", ["README.md", "STATUS.md"])
def test_missing_required_document_fails_closed(repo, rel):
    (repo / rel).unlink()
    assert any(rel in f and "fails closed" in f for f in pw.scan_repository(repo))


def test_bad_data_stops_build_and_keeps_previous_output(site, data_copy):
    p = data_copy / "sources.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc["sources"][0]["notes"] = W
    p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    before = {f.relative_to(site): f.read_bytes() for f in site.rglob("*") if f.is_file()}
    with pytest.raises(SystemExit, match="public wording gate failed"):
        build_site.build(site, data_copy)
    after = {f.relative_to(site): f.read_bytes() for f in site.rglob("*") if f.is_file()}
    assert before == after


def test_build_stops_on_bad_repository_document(monkeypatch, repo, tmp_path):
    with (repo / "README.md").open("a", encoding="utf-8") as f:
        f.write("\n" + W + "\n")
    monkeypatch.setattr(build_site, "ROOT", repo)
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="public wording gate failed"):
        build_site.build(out)
    assert not out.exists()


def _assert_all_blocked():
    names = pw.load_names()
    missed = [expected for text, expected in BLOCKED
              if expected not in {label for _, label in pw.scan_text(text, names, ".html")}]
    assert not missed, missed


def test_known_bad_mutation_control(monkeypatch):
    """A disabled rule must be detected by the same checks that pass normally."""
    _assert_all_blocked()
    original = pw.RULES
    for disabled in sorted({label for label, _ in original}):
        monkeypatch.setattr(pw, "RULES", tuple(r for r in original if r[0] != disabled))
        with pytest.raises(AssertionError):
            _assert_all_blocked()
    monkeypatch.setattr(pw, "RULES", original)
    _assert_all_blocked()


def test_source_labels_match_actual_use(built):
    data = ROOT / "data"
    register = json.loads((data / "sources.json").read_text(encoding="utf-8"))["sources"]
    used = set()
    for p in data.glob("*.json"):
        if p.name != "sources.json":
            used.update(ds.source_ids_used(json.loads(p.read_text(encoding="utf-8"))))
    page = (built / "sources" / "index.html").read_text(encoding="utf-8")
    rows = [r for r in page.split("<tr>") if "<td>" in r]
    assert len(rows) == len(register)
    for src, row in zip(register, rows):
        cells = row.split("</td>")
        shown = cells[4].split("<td>")[-1]
        if src["used_in"] in ("used", "not_covered"):
            expected = "Used on this site" if src["id"] in used else "Not yet covered"
            assert shown == expected, src["id"]
        else:
            assert shown == build_site.USE_TEXT[src["used_in"]]
