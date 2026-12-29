"""POPIA and hygiene gate for committed data files.

Usage: python pipeline/popia_gate.py [data_dir]

Fails closed (exit 1) if the data directory is missing or empty, a reviewed
file is missing, an unreviewed file is present, a file is not valid JSON or
fails its schema, a source_id is not in the register, any string holds an
identity number, phone number, email address, contact label, local path or
internal name, or the ten shared privacy rules have been altered.
"""
import json
import sys
from pathlib import Path

import data_schemas as ds
from dw_common import (
    DATA_DIR,
    PRIVACY_RULES,
    banned_hits,
    load_banned_hashes,
    personal_info_findings,
    privacy_rules_digest,
)

PRIVACY_RULES_SHA256 = "0c19ada087cacbe9e613459ee59a2747350b0bb63e856a206e8eb9825f80037b"


def check_privacy_rules(rules=PRIVACY_RULES) -> list:
    if len(rules) != 10 or privacy_rules_digest(rules) != PRIVACY_RULES_SHA256:
        return ["privacy rules are not the ten shared rules word for word"]
    return []


def walk_strings(value, where):
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield f"{where}.{k}", str(k)
            yield from walk_strings(v, f"{where}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from walk_strings(v, f"{where}[{i}]")


def scan_strings(pairs, banned: set) -> list:
    failures = []
    for where, text in pairs:
        failures.extend(personal_info_findings(text, where))
        if banned_hits(text, banned):
            failures.append(f"{where}: internal name")
    return failures


def check_tree(data_dir: Path = DATA_DIR) -> list:
    data_dir = Path(data_dir)
    failures = check_privacy_rules()
    if not data_dir.is_dir():
        return failures + ["data directory missing (fails closed)"]
    files = sorted(p for p in data_dir.rglob("*") if p.is_file())
    if not files:
        return failures + ["no data files (fails closed)"]
    try:
        banned = load_banned_hashes()
    except (OSError, ValueError) as exc:
        return failures + [f"banned-terms list unusable: {exc} (fails closed)"]
    present = {p.relative_to(data_dir).as_posix() for p in files}
    failures += [f"{name} missing (fails closed)" for name in ds.VALIDATORS if name not in present]
    docs = {}
    for path in files:
        rel = path.relative_to(data_dir).as_posix()
        if rel not in ds.VALIDATORS:
            failures.append(f"{rel}: file has no reviewed rule (fails closed)")
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            failures.append(f"{rel}: not valid JSON (fails closed)")
            continue
        try:
            errors = ds.VALIDATORS[rel](doc)
        except (TypeError, KeyError, AttributeError) as exc:
            errors = [f"{rel}: malformed ({exc.__class__.__name__}) (fails closed)"]
        failures.extend(errors)
        failures.extend(scan_strings(walk_strings(doc, rel), banned))
        if not errors:
            docs[rel] = doc
    register = docs.get("sources.json")
    if register:
        known = {s["id"]: s["status"] for s in register["sources"]}
        for name, doc in docs.items():
            if name == "sources.json":
                continue
            for sid in ds.source_ids_used(doc):
                if known.get(sid) != "ok":
                    failures.append(f"{name}: source_id {sid} is not a reachable registered source")
        spending = docs.get("spending.json")
        if spending:
            registered = {s["id"]: s for s in register["sources"]}
            sponsors = spending["g20_sponsors"]
            for r in sponsors["rows"] + sponsors["other_in_kind"]:
                s = registered.get(r["source_id"])
                if s and r["source_url"].split("#", 1)[0] not in [s["url"], *s["extra_urls"]]:
                    failures.append(f"spending.json: sponsor source URL does not match registered source {r['source_id']}")
    return failures


def main(argv) -> int:
    target = Path(argv[1]) if len(argv) > 1 else DATA_DIR
    failures = check_tree(target)
    if failures:
        for item in failures:
            print("FAIL", item)
        return 1
    print("PASS POPIA gate")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
