import json

import pytest

import build_site
import site_gate
from dw_common import PRIVACY_RULES


def edit(site, rel, old, new):
    p = site / rel
    text = p.read_text(encoding="utf-8")
    assert old in text
    p.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_built_site_passes(built):
    assert site_gate.check_site(built) == []


def test_page_lists_agree():
    assert tuple(p for p, _ in build_site.PAGES) == site_gate.PAGES


@pytest.mark.parametrize("rel", site_gate.HTML_PAGES)
def test_every_page_is_draft(built, rel):
    text = (built / rel).read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex, nofollow">' in text
    assert '<div class="draft"' in text


def test_robots(built):
    assert (built / "robots.txt").read_text(encoding="utf-8") == "User-agent: *\nDisallow: /\n"


def test_changes_not_published(built):
    assert not (built / "changes").exists()


def test_build_is_deterministic(built, tmp_path):
    again = build_site.build(tmp_path / "again")
    for p in built.rglob("*"):
        if p.is_file():
            assert p.read_bytes() == (again / p.relative_to(built)).read_bytes()


def test_build_refuses_bad_data(data_copy, tmp_path):
    (data_copy / "sources.json").write_text("{}", encoding="utf-8")
    out = tmp_path / "out"
    with pytest.raises(SystemExit):
        build_site.build(out, data_copy)
    assert not out.exists()


def test_build_refuses_foreign_directory(tmp_path):
    (tmp_path / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit):
        build_site.build(tmp_path)
    assert (tmp_path / "keep.txt").exists()


def test_method_page_rules(built):
    text = (built / "method/index.html").read_text(encoding="utf-8")
    for heading in ("Fact labels", "Sources", "Selection rule", "Findings and explanations", "Unavailable sources"):
        assert f"<h2>{heading}</h2>" in text


def test_privacy_rules_rendered(built):
    p = site_gate.parse_page((built / "privacy/index.html").read_text(encoding="utf-8"))
    assert list(PRIVACY_RULES) in p.ordered_lists


def test_html_is_escaped():
    assert build_site.link("https://dirco.gov.za/", "<b>") .endswith("&lt;b&gt;</a>")


META = '<meta name="robots" content="noindex, nofollow">'


@pytest.mark.parametrize("rel,old,new", [
    ("index.html", META, ""),
    ("index.html", META, f"<!-- {META} -->"),
    ("index.html", META, '<meta name="robots" content="index, follow">'),
    ("index.html", '<div class="draft"', '<div class="note"'),
    ("index.html", "</body>", "<script></script></body>"),
    ("index.html", "<main", '<main onclick="x()"'),
    ("index.html", "</main>", ""),
    ("index.html", 'href="/audits/"', 'href="/missing/"'),
    ("index.html", 'href="/audits/"', 'href="javascript:alert(1)"'),
    ("index.html", 'href="/audits/"', 'href="https://example.org/"'),
    ("index.html", "</main>", "<p>" + "a" + "@" + "example.org</p></main>"),
    ("index.html", "</main>", "<p>Registration number 2010/123456/07</p></main>"),
    ("privacy/index.html", "People convicted by a court may be named.", "Changed."),
    ("robots.txt", "Disallow: /", "Allow: /"),
    ("sitemap.xml", "</urlset>", ""),
    ("manifest.json", '"indexable": false', '"indexable": true'),
    ("manifest.json", "{", ""),
    ("llms.txt", "DRAFT", "LIVE"),
    ("index.html", "Software: AGPL-3.0. Data and text: CC BY-SA 4.0.", ""),
    ("index.html", "Part of the Watch network — watch.grokforum.site", ""),
    ("index.html", "Our methodology is published on the", ""),
])
def test_site_gate_catches(site, rel, old, new):
    edit(site, rel, old, new)
    assert site_gate.check_site(site)


def test_changes_in_site_fails(site):
    (site / "changes").mkdir()
    (site / "changes" / "RFC.md").write_text("x", encoding="utf-8")
    assert any("changes must not" in f for f in site_gate.check_site(site))


def test_missing_page_fails(site):
    (site / "missions/index.html").unlink()
    assert site_gate.check_site(site)


def test_missing_changes_dir_fails(built, tmp_path):
    assert site_gate.check_site(built, tmp_path / "none")


def test_missing_site_fails(tmp_path):
    assert site_gate.check_site(tmp_path / "none")


def test_manifest_hashes(built):
    import hashlib
    doc = json.loads((built / "manifest.json").read_text(encoding="utf-8"))
    for d in doc["datasets"]:
        assert hashlib.sha256((build_site.ROOT / d["file"]).read_bytes()).hexdigest() == d["sha256"]


NOTICE = "confirmed errors will be retracted."
ALL_HTML = site_gate.HTML_PAGES + (site_gate.NOT_FOUND_PAGE,)


@pytest.mark.parametrize("rel", ALL_HTML)
def test_footer_notice_is_retracted(built, rel):
    text = (built / rel).read_text(encoding="utf-8")
    assert NOTICE in text
    assert "will be corrected" not in text


def test_custom_404_page(built):
    text = (built / "404.html").read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex, nofollow">' in text
    assert '<div class="draft"' in text
    assert "DRAFT." in text
    assert NOTICE in text
    assert '<a href="/">Back to the home page</a>' in text
    assert "<h1>Page not found</h1>" in text


def test_404_not_in_sitemap_or_manifest(built):
    assert "404" not in (built / "sitemap.xml").read_text(encoding="utf-8")
    assert "404" not in json.dumps(json.loads((built / "manifest.json").read_text(encoding="utf-8"))["pages"])


def test_manifest_cadence_days_null(built):
    doc = json.loads((built / "manifest.json").read_text(encoding="utf-8"))
    assert "cadence_days" in doc
    assert doc["cadence_days"] is None


NOT_FOUND_CASES = [
    ("404.html", META, ""),
    ("404.html", '<div class="draft"', '<div class="note"'),
    ("404.html", NOTICE, "confirmed errors will be corrected."),
    ("404.html", '<a href="/">Back to the home page</a>', "Back to the home page"),
    ("404.html", "</main>", "<script></script></main>"),
    ("index.html", NOTICE, "confirmed errors will be corrected."),
    ("missions/index.html", NOTICE, "confirmed errors will be corrected."),
    ("manifest.json", '"cadence_days": null', '"cadence_days": 0'),
    ("manifest.json", '"cadence_days": null', '"cadence_days": "7"'),
    ("manifest.json", '"cadence_days": null', '"cadence_days": true'),
    ("manifest.json", '  "cadence_days": null,\n', ""),
]


@pytest.mark.parametrize("rel,old,new", NOT_FOUND_CASES)
def test_site_gate_catches_tidy_up_rules(site, rel, old, new):
    edit(site, rel, old, new)
    assert site_gate.check_site(site)


def test_missing_404_fails(site):
    (site / "404.html").unlink()
    assert any("404.html: required file missing" in f for f in site_gate.check_site(site))


def test_positive_cadence_allowed(site):
    edit(site, "manifest.json", '"cadence_days": null', '"cadence_days": 7')
    assert site_gate.check_site(site) == []


def test_sync_site_preserves_repository_files(built, tmp_path):
    import sync_site
    dst = tmp_path / "site-repo"
    dst.mkdir()
    kept = {".git": None, "CNAME": "dircowatch.grokforum.site\n", "LICENSE": "agpl", "LICENSE-DATA": "cc", "COMMERCIAL.md": "c",
            "README.md": "r", "_config.yml": "exclude:\n  - changes/\n"}
    for name, text in kept.items():
        if name == ".git":
            (dst / name).mkdir()
        else:
            (dst / name).write_text(text, encoding="utf-8")
    (dst / "changes").mkdir()
    (dst / "changes" / "RFC-003-pre-directory-tidy-up.md").write_text("record", encoding="utf-8")
    (dst / "stale.html").write_text("old", encoding="utf-8")
    (dst / "index.html").write_text("old", encoding="utf-8")
    sync_site.sync(str(built), str(dst))
    for name, text in kept.items():
        if text is not None:
            assert (dst / name).read_text(encoding="utf-8") == text
    assert (dst / ".git").is_dir()
    assert (dst / "changes" / "RFC-003-pre-directory-tidy-up.md").read_text(encoding="utf-8") == "record"
    assert not (dst / "stale.html").exists()
    assert (dst / "index.html").read_bytes() == (built / "index.html").read_bytes()
    assert (dst / "404.html").is_file()
    assert (dst / "robots.txt").read_text(encoding="utf-8") == "User-agent: *\nDisallow: /\n"


def test_sync_site_refuses_non_build(tmp_path):
    import sync_site
    src = tmp_path / "src"
    src.mkdir()
    dst = tmp_path / "dst"
    (dst / ".git").mkdir(parents=True)
    (dst / "LICENSE").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit):
        sync_site.sync(str(src), str(dst))
    assert (dst / "LICENSE").exists()
