"""Parse DIRCO's South African Representation Abroad pages into data/missions.json.

Usage:
  python pipeline/parse_missions.py RAW_DIR OUT_JSON [--as-of YYYY-MM-DD]
  python pipeline/parse_missions.py --fetch RAW_DIR

RAW_DIR holds one HTML file per letter page (a.html, b.html, ...).
Only the country or organisation, mission name and type, city, head-of-mission
title and name, and the source URL are kept. Street addresses, phone and fax
numbers, email addresses, social handles and junior staff are not copied.
The city is taken only when a reviewed place name from mission_cities.json
appears in that mission's own listing; otherwise it is left empty.
"""
import argparse
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

BASE = "https://dirco.gov.za/south-african-representation-abroad"
LETTERS = "abcdefghijklmnopqrstuvyz"
CITIES_PATH = Path(__file__).resolve().parent / "mission_cities.json"
USER_AGENT = "Mozilla/5.0 (compatible; DIRCOWatchSA/1.0)"

SECTIONS = {
    "South African Representation in International Organisations Abroad": "international_organisation",
    "Other": "other",
}
TYPES = (
    ("honorary", "Honorary consulate"),
    ("consulate", "Consulate"),
    ("high commission", "High Commission"),
    ("permanent mission", "Permanent mission"),
    ("embassy", "Embassy"),
    ("representative office", "Representative office"),
    ("liaison office", "Liaison office"),
)
HEAD_RE = re.compile(r"^\**\s*(?P<title>.+?)\s*(?:\s[–—-]\s|\s:\s)\s*(?P<name>.+?)\s*$")
ACCREDITED_RE = re.compile(r"accredited from|takes care of matters related to|^refer to", re.I)


def page_url(letter: str) -> str:
    return BASE + "/" if letter == "a" else f"{BASE}-{letter}/"


def lines_of(fragment: str) -> list:
    t = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", "", fragment)
    t = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|h\d|td|th)>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ")
    return [re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines() if ln.strip()]


def mission_type(name: str, title: str) -> str:
    low = name.lower()
    if "honorary" in low or "honorary" in title.lower():
        return "Honorary consulate"
    for key, label in TYPES:
        if key in low:
            return label
    return "Other office"


def split_head(line: str):
    m = HEAD_RE.match(line)
    if not m:
        return None
    return m.group("title").strip(), m.group("name").strip()


def find_city(listing: list, candidates: list):
    if not listing:
        return None
    for c in candidates:
        if c in listing[0]:
            return c
    block = []
    for ln in listing[1:]:
        if re.match(r"(?i)(tel|te1|fax|e-?mail|website|postal|p\.?\s?o\.?\s?box|jurisdiction)\b", ln) or "@" in ln:
            break
        block.append(ln)
    text = "\n".join(block)
    for c in candidates:
        if c in text:
            return c
    return None


def _mission(listing, head_line, candidates):
    name = listing[0]
    for ln in listing[1:3]:
        if re.match(r"(?i)(south african|sa) (embassy|permanent mission)", ln):
            name = ln
            break
    head = split_head(head_line) if head_line else None
    title, person = head if head else (None, None)
    status = "listed"
    if person and person.lower() == "vacant":
        status, person = "vacant", None
    elif not person:
        status = "not_listed"
    notes = [ln.strip("()") for ln in listing[1:3] if re.search(r"(?i)is closed|temporary address", ln)]
    return {
        "mission": name,
        "mission_type": mission_type(name, title or ""),
        "city": find_city(listing, candidates),
        "head_title": title,
        "head_name": person,
        "head_status": status,
        "note": "; ".join(n.rstrip(":") for n in notes) or None,
    }


def parse_page(text: str, url: str, cities: dict) -> list:
    entries = []
    section = "country"
    token = re.compile(
        r'<h2 class="elementor-heading-title[^"]*">(?P<h>.*?)</h2>'
        r'|<span class="eael-accordion-tab-title">(?P<t>.*?)</span>'
        r'|class="eael-accordion-content[^"]*"[^>]*>',
        re.S,
    )
    marks = list(token.finditer(text))
    title = None
    for i, m in enumerate(marks):
        if m.group("h") is not None:
            h = " ".join(lines_of(m.group("h")))
            section = SECTIONS.get(h, section)
            continue
        if m.group("t") is not None:
            title = " ".join(lines_of(m.group("t")))
            continue
        if title is None:
            continue
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[m.end():end]
        cut = body.find("<section")
        if cut != -1:
            body = body[:cut]
        entries.append(parse_entry(title, body, url, section, cities.get(title, [])))
        title = None
    return entries


def parse_entry(title, body, url, section, candidates) -> dict:
    missions, accreditation, notes = [], [], []
    outside = lines_of(re.sub(r"(?is)<table\b.*?</table>", "", body))
    for ln in outside:
        if ACCREDITED_RE.search(ln) and not ln.startswith("*"):
            accreditation.append(ln.lstrip("· ").strip())
    for row in re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr>", body):
        cells = [lines_of(c) for c in re.findall(r"(?is)<t[dh]\b[^>]*>(.*?)</t[dh]>", row)]
        if not any(cells):
            continue
        left = cells[0]
        right = cells[1] if len(cells) > 1 else []
        if len(cells) == 1:
            if left and ACCREDITED_RE.search(left[0]):
                accreditation.extend(left)
            elif left:
                head = next((ln for ln in outside if split_head(ln)), "")
                missions.append(_mission(left, head, candidates))
            continue
        if not left and right:
            text = " ".join(right)
            if len(right) == 1 and not split_head(right[0]):
                notes.append(text)
            continue
        if not left:
            continue
        if right and ACCREDITED_RE.search(right[0]):
            accreditation.append(right[0])
            continue
        missions.append(_mission(left, right[0] if right else "", candidates))
    return {
        "country": title,
        "section": section,
        "accredited_from": accreditation,
        "notes": notes,
        "missions": missions,
        "label": "Proven",
        "source_url": url,
    }


def build(raw_dir: Path, as_of: str) -> dict:
    cities = json.loads(CITIES_PATH.read_text(encoding="utf-8"))
    entries = []
    for letter in LETTERS:
        path = Path(raw_dir) / f"{letter}.html"
        page = parse_page(path.read_text(encoding="utf-8"), page_url(letter), cities)
        if not page:
            raise ValueError(f"no entries parsed from page {letter}")
        entries.extend(page)
    return {
        "schema": "dircowatch.missions/v1",
        "as_of": as_of,
        "source_id": "dirco-missions",
        "note": "As listed by DIRCO on the date checked. Entries under International Organisations and Other may repeat a mission also listed under its host country.",
        "entries": entries,
    }


def fetch(raw_dir: Path) -> None:
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    for letter in LETTERS:
        req = urllib.request.Request(page_url(letter), headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as resp:
            (raw_dir / f"{letter}.html").write_bytes(resp.read())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw_dir")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--as-of")
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch(Path(a.raw_dir))
        return 0
    if not a.out or not a.as_of:
        ap.error("OUT_JSON and --as-of are required")
    doc = build(Path(a.raw_dir), a.as_of)
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
