"""Parse DIRCO's leadership page into data/leadership.json.

Usage: python pipeline/parse_leadership.py PAGE_HTML OUT_JSON --as-of YYYY-MM-DD
"""
import argparse
import json
import re
import sys
from pathlib import Path

from parse_missions import lines_of

SOURCE_URL = "https://dirco.gov.za/ministry/"
ENTRY_RE = re.compile(
    r'<h4 class="elementor-heading-title[^"]*">(?P<name>.*?)</h4>.*?'
    r'<span class="elementor-heading-title[^"]*">(?P<role>.*?)</span>.*?'
    r'<a href="(?P<profile>[^"]+)"[^>]*>(?:<strong>)?Profile',
    re.S,
)


def parse(text: str, as_of: str) -> dict:
    people = []
    for m in ENTRY_RE.finditer(text):
        people.append({
            "name": " ".join(lines_of(m.group("name"))),
            "role": " ".join(lines_of(m.group("role"))),
            "profile_url": m.group("profile"),
            "label": "Proven",
            "source_url": SOURCE_URL,
        })
    if not people:
        raise ValueError("no leadership entries parsed")
    return {
        "schema": "dircowatch.leadership/v1",
        "as_of": as_of,
        "source_id": "dirco-leadership",
        "people": people,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("page")
    ap.add_argument("out")
    ap.add_argument("--as-of", required=True)
    a = ap.parse_args(argv)
    doc = parse(Path(a.page).read_text(encoding="utf-8"), a.as_of)
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
