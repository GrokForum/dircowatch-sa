"""Hygiene gate for the generated DIRCO Watch SA draft site.

Usage: python pipeline/site_gate.py [site_dir]   (default: build/site)

Fails closed (exit 1) if a required file is missing; a page lacks an effective
noindex, nofollow robots meta in <head> or a visible DRAFT banner; robots.txt
does not disallow all crawling; the privacy rules are not word for word;
a page lacks the standard footer notice or uses the old "corrected" wording;
the custom 404 page does not link back to the home page; manifest.json lacks
cadence_days or gives it as anything but null or a positive whole number;
changes/ or STATUS.md is in the site; JSON or XML is invalid; an internal link
is broken or an external link is unsafe; or any text holds personal contact
details, company-disclosure wording, a local path or an internal name.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from data_schemas import ALLOWED_HOSTS
from dw_common import (
    CHANGES_DIR,
    DATA_DIR,
    DIRECTOR_RE,
    PRIVACY_EMAIL,
    PRIVACY_RULES,
    REG_NUMBER_RE,
    ROOT,
    SIBLINGS,
    SITE_URL,
    banned_hits,
    decode_text,
    load_banned_hashes,
    normalise,
    personal_info_findings,
)

DEFAULT_SITE = ROOT / "build" / "site"
PAGES = ("/", "/audits/", "/oversight/", "/leadership/", "/missions/", "/statements/", "/votes/", "/spending/", "/sources/", "/method/", "/privacy/")
HTML_PAGES = tuple(p.lstrip("/") + "index.html" for p in PAGES)
NOT_FOUND_PAGE = "404.html"
REQUIRED_FILES = HTML_PAGES + (NOT_FOUND_PAGE, "robots.txt", "sitemap.xml", "llms.txt", "manifest.json", "assets/site.css")
# Standard footer notice (owner rule t70u, shared site kit RFC-WD-006).
FOOTER_NOTICE = ("E&OE. Findings are subject to the source data. Our methodology is published on the Method page. "
                 f"Report errors to {PRIVACY_EMAIL}; confirmed errors will be retracted.")
WATCH_NETWORK_TEXT = "Part of the Watch network — watch.grokforum.site"
LICENCE_LINE = "Software: AGPL-3.0. Data and text: CC BY-SA 4.0."
OLD_FOOTER_WORDING = "confirmed errors will be corrected"
TEXT_SUFFIXES = {".html", ".css", ".txt", ".json", ".xml"}
SCRIPT_TAG_RE = re.compile(r"<\s*/?\s*script\b", re.I)
HANDLER_RE = re.compile(r"<[^>]*\son[a-z]+\s*=", re.I)
HIDDEN_TAGS = {"template", "noscript", "script", "style", "textarea", "iframe", "noembed", "noframes"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
NEVER_IN_SITE = ("changes", "STATUS.md", ".git")
SHA256_RE = re.compile(r'"[0-9a-f]{64}"')
EXTERNAL_HOSTS = ALLOWED_HOSTS | {urlsplit(u).hostname for _, u in SIBLINGS}


def robots_value_ok(value: str) -> bool:
    parts = [p.strip().lower() for p in value.split(",")]
    return parts == ["noindex", "nofollow"]


class PageParser(HTMLParser):
    """Collect effective robots metas, the DRAFT banner, ordered lists, links and text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []  # open non-void tags
        self.seen_body = False
        self.in_head = False
        self.head_closed = False
        self.robots = []  # (content, effective)
        self.draft_depth = None
        self.draft_texts = []
        self._draft_buf = []
        self.ol_stack = []
        self.ordered_lists = []  # list of list of item texts
        self._li_buf = None
        self.text_parts = []
        self.attrs_values = []
        self.hrefs = []
        self.mismatched = False
        self.anchors = []  # (href, link text) for http(s) links
        self._a_href = None
        self._a_buf = []

    # -- helpers
    def _hidden(self) -> bool:
        return any(t in HIDDEN_TAGS for t in self.stack)

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        for v in a.values():
            self.attrs_values.append(v)
        if "href" in a:
            self.hrefs.append(a["href"])
        if tag == "a":
            self._a_href = a.get("href", "")
            self._a_buf = []
        if tag == "head":
            self.in_head = True
        if tag == "body":
            self.seen_body = True
            self.in_head = False
        if tag == "meta" and a.get("name", "").strip().lower() == "robots":
            effective = (
                self.in_head and not self.seen_body and not self.head_closed
                and not self._hidden() and "head" in self.stack
            )
            self.robots.append((a.get("content", ""), effective))
        if tag in VOID_TAGS:
            return
        classes = a.get("class", "").split()
        if tag == "div" and "draft" in classes and self.draft_depth is None and not self._hidden():
            self.draft_depth = len(self.stack)
            self._draft_buf = []
        if tag == "ol":
            self.ol_stack.append([])
        if tag == "li" and self.ol_stack:
            self._li_buf = []
        self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS and self.stack and self.stack[-1] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if not self.stack or self.stack[-1] != tag:
            self.mismatched = True
        if tag in self.stack:
            while self.stack:
                t = self.stack.pop()
                if t == "head" or (t == tag and tag == "head"):
                    self.head_closed = True
                if self.draft_depth is not None and t == "div" and len(self.stack) == self.draft_depth:
                    self.draft_texts.append(normalise("".join(self._draft_buf)))
                    self.draft_depth = None
                if t == "li" and self._li_buf is not None and self.ol_stack:
                    self.ol_stack[-1].append(normalise("".join(self._li_buf)))
                    self._li_buf = None
                if t == "ol" and self.ol_stack:
                    self.ordered_lists.append(self.ol_stack.pop())
                if t == tag:
                    break
            if tag == "head":
                self.head_closed = True
                self.in_head = False
        if tag == "a" and self._a_href is not None:
            self.anchors.append((self._a_href, normalise("".join(self._a_buf))))
            self._a_href = None
            self._a_buf = []

    def handle_data(self, data):
        if self._hidden():
            return
        self.text_parts.append(data)
        if self.draft_depth is not None:
            self._draft_buf.append(data)
        if self._li_buf is not None:
            self._li_buf.append(data)
        if self._a_href is not None:
            self._a_buf.append(data)

    def handle_comment(self, data):
        # Comments are never rendered: nothing inside them counts.
        return


def parse_page(text: str) -> PageParser:
    p = PageParser()
    p.feed(text)
    p.close()
    return p


def check_html(rel: str, text: str) -> tuple:
    p = parse_page(text)
    failures = []
    effective = [c for c, ok in p.robots if ok]
    if not effective:
        failures.append(f"{rel}: no effective robots noindex meta in <head>")
    for c in effective:
        if not robots_value_ok(c):
            failures.append(f"{rel}: effective robots meta is not 'noindex, nofollow'")
    for c, ok in p.robots:
        if not ok and re.search(r"\bindex\b", c.lower()) and not re.search(r"\bnoindex\b", c.lower()):
            failures.append(f"{rel}: an indexable robots meta is present")
    if not any(t.upper().startswith("DRAFT") for t in p.draft_texts):
        failures.append(f"{rel}: visible DRAFT banner missing")
    visible_text = " ".join("".join(p.text_parts).split())
    if FOOTER_NOTICE not in visible_text:
        failures.append(f"{rel}: standard footer notice '{FOOTER_NOTICE}' missing")
    if WATCH_NETWORK_TEXT not in visible_text:
        failures.append(f"{rel}: watch network link '{WATCH_NETWORK_TEXT}' missing")
    if LICENCE_LINE not in visible_text:
        failures.append(f"{rel}: licence line '{LICENCE_LINE}' missing")
    if OLD_FOOTER_WORDING in " ".join(text.split()).lower():
        failures.append(f"{rel}: footer uses the old wording '{OLD_FOOTER_WORDING}'")
    if re.search(r"http-equiv\s*=\s*[\"']?refresh", text, re.I):
        failures.append(f"{rel}: meta refresh present")
    # The site is static and script-free: any <script> tag fails closed.
    if SCRIPT_TAG_RE.search(text):
        failures.append(f"{rel}: <script> tag present (site must stay script-free)")
    return failures, p



def check_shared_privacy(site: Path) -> list:
    import hashlib
    shared_path = ROOT / "shared" / "watch-privacy-shared-section.html"
    if not shared_path.is_file():
        return ["shared/watch-privacy-shared-section.html: missing"]
    raw = shared_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "53ed3da8555d18ea0f6153fb1f8546fcf74399561517f2995045c2c502a0896b":
        return ["shared/watch-privacy-shared-section.html: sha256 mismatch"]
    text = (site / "privacy" / "index.html").read_text(encoding="utf-8")
    shared_text = raw.decode("utf-8")
    if text.count(shared_text) != 1 or '<section id="about-this-site">' not in text:
        return ["privacy/index.html: shared privacy section missing or duplicated"]
    if text.index(shared_text) > text.index('<section id="about-this-site">'):
        return ["privacy/index.html: shared privacy section must precede about-this-site"]
    return []

def check_privacy_rules(rel: str, p: PageParser) -> list:
    want = [normalise(r) for r in PRIVACY_RULES]
    for ol in p.ordered_lists:
        if [normalise(x) for x in ol] == want:
            return []
    found = set()
    for ol in p.ordered_lists:
        found.update(normalise(x) for x in ol)
    missing = [i + 1 for i, r in enumerate(want) if r not in found]
    if missing:
        return [f"{rel}: privacy rules missing or not word for word: rules {missing}"]
    return [f"{rel}: privacy rules not listed in order as one ordered list of ten"]


def check_robots_txt(site: Path) -> list:
    path = site / "robots.txt"
    if not path.is_file():
        return ["robots.txt missing"]
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if lines != ["User-agent: *", "Disallow: /"]:
        return ["robots.txt does not disallow all crawling"]
    return []


def check_changes(changes_dir: Path = CHANGES_DIR) -> list:
    changes_dir = Path(changes_dir)
    if not changes_dir.is_dir():
        return ["changes/ folder missing from the repository"]
    if not any(p.is_file() for p in changes_dir.iterdir()):
        return ["changes/ folder is empty"]
    return []


def check_links(site: Path, rel: str, p: PageParser) -> list:
    failures = []
    for href in p.hrefs:
        h = decode_text(href).strip()
        if h.startswith("#"):
            continue
        if h == f"mailto:{PRIVACY_EMAIL}":
            continue
        if h.startswith("/") and not h.startswith("//"):
            path = urlsplit(h).path.lstrip("/")
            target = site / (path + "index.html" if path == "" or path.endswith("/") else path)
            if ".." in path.split("/") or not target.is_file():
                failures.append(f"{rel}: broken internal link {h}")
            continue
        parts = urlsplit(h)
        if parts.scheme != "https" or parts.hostname not in (set(EXTERNAL_HOSTS) | {"inforegulator.org.za", "www.goatcounter.com"}):
            failures.append(f"{rel}: link to an unexpected address")
    return failures


def check_groundwork(site: Path) -> list:
    failures = []
    try:
        root = ET.fromstring((site / "sitemap.xml").read_text(encoding="utf-8"))
        locs = [el.text for el in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        if locs != [SITE_URL + p for p in PAGES]:
            failures.append("sitemap.xml: does not list exactly the site pages")
    except (OSError, ET.ParseError):
        failures.append("sitemap.xml: missing or invalid XML")
    try:
        doc = json.loads((site / "manifest.json").read_text(encoding="utf-8"))
        if doc.get("status") != "DRAFT" or doc.get("indexable") is not False:
            failures.append("manifest.json: must be a non-indexable DRAFT")
        if doc.get("pages") != list(PAGES) or not doc.get("datasets"):
            failures.append("manifest.json: pages or datasets missing")
        cadence = doc.get("cadence_days", "missing")
        if cadence != "missing" and cadence is not None and not (
                isinstance(cadence, int) and not isinstance(cadence, bool) and cadence > 0):
            failures.append("manifest.json: cadence_days must be null or a positive whole number of days")
        if cadence == "missing":
            failures.append("manifest.json: cadence_days missing")
    except (OSError, ValueError, AttributeError):
        failures.append("manifest.json: missing or invalid JSON")
    try:
        text = (site / "llms.txt").read_text(encoding="utf-8")
        if "DRAFT" not in text or any(f"({SITE_URL}{p})" not in text for p in PAGES):
            failures.append("llms.txt: DRAFT status or a page link missing")
    except OSError:
        failures.append("llms.txt: missing")
    return failures


class SponsorParser(HTMLParser):
    """Collect the tables within the G20 sponsors section."""

    def __init__(self):
        super().__init__()
        self.active = False
        self.sections = 0
        self.tables = []
        self.cell = None
        self.row = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("h2", "h3"):
            self.active = tag == "h3" and a.get("id") == "g20-sponsors"
            if self.active:
                self.sections += 1
        if not self.active:
            return
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.row = []
            self.tables[-1].append(self.row)
        elif tag == "td" and self.row is not None:
            self.cell = {"text": "", "links": []}
            self.row.append(self.cell)
        elif tag == "a" and self.cell is not None:
            self.cell["links"].append(a.get("href"))
        elif tag == "br" and self.cell is not None:
            self.cell["text"] += " "

    def handle_endtag(self, tag):
        if tag == "td":
            self.cell = None

    def handle_data(self, data):
        if self.active and self.cell is not None:
            self.cell["text"] += data


def check_sponsors(text: str, data_file: Path | None = None) -> list:
    data_file = data_file or DATA_DIR / "spending.json"
    try:
        s = json.loads(data_file.read_text(encoding="utf-8"))
        rows = s["g20_sponsors"]["rows"]
        expected = []
        from build_site import SPONSOR_TYPE_TEXT, money, published, sponsors_section

        for r in rows:
            source = r["reference"] + (f" {r['note']}" if r["note"] else "")
            values = [r["sponsor"], r["purpose"], r["period"],
                      f"{money(r['amount_rand'])} {published(r)}", SPONSOR_TYPE_TEXT[r["amount_type"]], source]
            expected.append(([normalise(v) for v in values], [r["source_url"]]))
        want_section = sponsors_section(s)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"spending/index.html: sponsor data unreadable ({exc.__class__.__name__})"]
    p = SponsorParser()
    p.feed(text)
    failures = []
    if p.sections != 1 or len(p.tables) != 2:
        return ["spending/index.html: G20 sponsors section or its tables missing"]
    actual = []
    for row in p.tables[0]:
        if row:
            actual.append(([normalise(c["text"]) for c in row], [u for c in row for u in c["links"]]))
    if actual != expected:
        failures.append("spending/index.html: G20 sponsors table does not match the sponsor data")
    if want_section not in text:
        failures.append("spending/index.html: G20 sponsors section differs from the rendered data")
    g20 = text.find('id="g20"')
    sponsors = text.find('id="g20-sponsors"')
    others = text.find('id="other-summits"')
    if not (0 <= g20 < sponsors < others):
        failures.append("spending/index.html: G20 sponsors must follow the G20 figures and precede other summits")
    return failures


def check_visitor_counter(rel: str, text: str) -> list:
    if rel == "index.html":
        canon = "/"
    elif rel == "404.html":
        canon = "/404/"
    elif rel.endswith("/index.html"):
        canon = "/" + rel[: -len("index.html")]
    else:
        canon = "/" + rel
    expected = f'<img src="https://grokforum.goatcounter.com/count?p=/dircowatch{canon}" alt="" width="1" height="1">'
    visible = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    if expected not in visible:
        return [f"{rel}: must have exactly one GoatCounter count pixel for {canon}"]
    images = [m.group(0) for m in re.finditer(r"<img\b[^>]*>", text, re.I)]
    if text.count(expected) != 1 or images != [expected] or text.count("/count?p=") != 1:
        return [f"{rel}: must have exactly one GoatCounter count pixel for {canon}"]
    failures = []
    if "count.js" in text or "gc.zgo.at" in text:
        failures.append(f"{rel}: has a GoatCounter script")
    if "goatcounter.com/counter" in text:
        failures.append(f"{rel}: must not have a GoatCounter SVG badge")
    return failures


def check_site(site: Path = DEFAULT_SITE, changes_dir: Path = CHANGES_DIR) -> list:
    site = Path(site)
    failures = check_changes(changes_dir)
    if not site.is_dir():
        return failures + ["site directory missing (fails closed)"]
    files = sorted(p for p in site.rglob("*") if p.is_file())
    if not files:
        return failures + ["site directory empty (fails closed)"]
    for req in REQUIRED_FILES:
        if not (site / req).is_file():
            failures.append(f"{req}: required file missing")
    for path in site.rglob("*"):
        if path.name in NEVER_IN_SITE:
            failures.append(f"{path.name} must not be copied into the site")
    try:
        banned = load_banned_hashes()
    except (OSError, ValueError) as exc:
        return failures + [f"banned-terms list unusable: {exc} (fails closed)"]
    failures.extend(check_robots_txt(site))
    nf = site / NOT_FOUND_PAGE
    if nf.is_file() and '<a href="/">Back to the home page</a>' not in nf.read_text(encoding="utf-8", errors="replace"):
        failures.append(f"{NOT_FOUND_PAGE}: no link back to the home page")
    failures.extend(check_groundwork(site))
    for path in files:
        rel = path.relative_to(site).as_posix()
        suffix = path.suffix.lower()
        if suffix not in TEXT_SUFFIXES:
            failures.append(f"{rel}: unexpected file type in site")
            continue
        if rel not in REQUIRED_FILES:
            failures.append(f"{rel}: unexpected file in site")
        text = path.read_text(encoding="utf-8", errors="replace")
        scan = SHA256_RE.sub('""', text) if suffix == ".json" else text
        if suffix == ".html":
            page_failures, p = check_html(rel, text)
            failures.extend(page_failures)
            failures.extend(check_visitor_counter(rel, text))
            if not text.lower().startswith("<!doctype html>") or p.stack or p.mismatched or not p.seen_body:
                failures.append(f"{rel}: HTML is not well formed")
            if HANDLER_RE.search(text):
                failures.append(f"{rel}: inline event handler present")
            if rel == "privacy/index.html":
                failures.extend(check_privacy_rules(rel, p))
                failures.extend(check_shared_privacy(site))
            if rel == "spending/index.html":
                failures.extend(check_sponsors(text))
            failures.extend(check_links(site, rel, p))
            scan = text + "\n" + "\n".join(p.text_parts) + "\n" + "\n".join(p.attrs_values)
        decoded = decode_text(scan)
        failures.extend(personal_info_findings(scan, rel))
        if REG_NUMBER_RE.search(decoded):
            failures.append(f"{rel}: registration-number pattern")
        if DIRECTOR_RE.search(decoded):
            failures.append(f"{rel}: company-disclosure wording")
        if banned_hits(scan, banned):
            failures.append(f"{rel}: internal name")
    return failures


def main(argv) -> int:
    site = Path(argv[1]) if len(argv) > 1 else DEFAULT_SITE
    failures = check_site(site)
    if failures:
        for item in failures:
            print("FAIL", item)
        return 1
    print("PASS site gate")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
