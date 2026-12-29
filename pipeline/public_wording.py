"""Check that public files carry no internal build or process wording.

Adapted from the corresponding check used by LawWatch SA. Internal names are
stored only as SHA-256 hashes. The ordinary noun for a movement of water or
weather, as in a source title about heat waves, is not matched unless it is
followed by a number.
"""
import hashlib
import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from dw_common import ROOT, decode_text, load_banned_hashes

NAMES_FILE = Path(__file__).resolve().parent / "banned_terms.sha256"
CONTEXT_FILE = Path(__file__).resolve().parent / "context_terms.sha256"

B = r"(?<![A-Za-z0-9])"
E = r"(?![A-Za-z0-9])"


def _rx(pattern, flags=re.I):
    return re.compile(pattern, flags)


def _word(pattern):
    return B + "(?:" + pattern + ")" + E


RECORD = "change-record identifier"

# (label, pattern). Labels are neutral descriptions used in gate output.
RULES = (
    ("intermediate-stage label", _rx(
        r"(?<![A-Za-z])" + "wa" + r"ves?[\s_\-\u2010-\u2015]*"
        + r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|i{1,3}|iv|v|vi)(?![A-Za-z0-9])")),
    ("intermediate-stage label", _rx(_word(
        "bui" + r"ld[\s_-]+sta" + r"ges?|used in this " + "bui" + r"ld|"
        + r"(?:first|second|third|next|later|final|initial)[\s_-]+" + "sli" + r"ces?|"
        + "(?:" + "pha" + "se|" + "sli" + r"ce)[\s_-]*\d+"))),
    (RECORD, _rx(B + "RF" + r"C(?:[-_/]+[A-Za-z0-9_-]*|\d+|\s+\d+)")),
    ("process wording", _rx(_word(
        "review" + r"ers?|review" + r"[\s_-]+" + r"kit|"
        + "hand" + r"[\s_-]*" + r"offs?|"
        + "orchestrat" + r"ors?|sub" + r"-?agents?|"
        + r"must" + r"-fix(?:es)?|"
        + "PASS" + r"_WITH_CONCERNS|" + "NEEDS" + r"_TIDY_UP|"
        + r"(?:pending|awaiting)\s+" + "review|"
        + r"lean\s+" + "reviews?|"
        + r"(?:first|second)[\s-]+" + "pa" + r"ss"))),
    ("approval wording", _rx(_word("G" + "O|" + "NO" + "[-_ ]?" + "G" + "O"), 0)),
    ("approval wording", _rx(_word("D" + r"W-(?:\d+|ALL|PR\d+|[A-Z]{2,})"), 0)),
    ("environment or process code", _rx(_word("|".join((
        "C" + "AB", "D" + "EV", "T" + "EST", "P" + "ROD"))), 0)),
    ("unfinished note", _rx(_word("|".join(("TO" + "DO", "FIX" + "ME", "XX" + "X"))), 0)),
    ("unfinished note", _rx(_word(
        "(?:" + "draft" + r"(?:ing)?|internal)[\s_-]+" + "not" + r"es?"))),
    ("internal record identifier", _rx(_word(
        "(?:" + "IN" + "C|" + "PR" + r"B)-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"))),
    ("message identifier", _rx(_word(r"t\d+(?:u|ua|s)\d*"))),
    ("local path", _rx(
        "/" + "home/" + "b" + "ox|/" + "work" + "space|/" + "t" + "mp/|"
        + "fi" + "le:" + r"(?://|\\\\)|/" + "cur" + "sor/")),
)

# In the repository (not on the published site), the project's own numbered
# change records may be named, as the change-control convention requires.
OWN_RECORD = _rx("RF" + r"C[-/]\d{3}(?:-[a-z0-9]+(?:-[a-z0-9]+)*)?")

ROLE_BEFORE = _rx(
    r"(?:@|(?:" + "review" + r"ers?|approved|requested|" "rel" "ayed|created|asked|written|reported|"
    + r"forwarded|assigned|directed|checked|merged)(?:\s+(?:by|to|from))?\s*[:@]?\s*@?|"
    + r"(?<![A-Za-z])(?:author|cc)\s*[:@]\s*)$")
ROLE_AFTER = _rx(r"^\s*(?:\(\s*(?:grok|bot|agent)[^)]*\)|bot" + E + ")")

GAP_RE = re.compile(r"[\s_\-]+")
HTML_RE = re.compile(r"<!--.*?-->|</?[A-Za-z][^>]*>", re.S)
ZERO_WIDTH = re.compile("[\u200b-\u200d\u2060\ufeff\u00ad]")
UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")

# Generated or local folders at the repository root, ignored by git.
ROOT_SKIP = {".git", ".venv", "build", "raw", "logs"}
CACHE_SKIP = {".git", "__pycache__", ".pytest_cache"}
# Verbatim third-party licence texts.
LICENCES = {"LICENSE", "LICENSE-DATA"}


@lru_cache(maxsize=200000)
def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def load_names():
    """Load both hash lists. A missing, empty or malformed list raises."""
    return load_banned_hashes(NAMES_FILE), load_banned_hashes(CONTEXT_FILE)


def normalise(text: str) -> str:
    def unescape(m):
        c = chr(int(m.group(1), 16))
        return m.group(0) if 0xD800 <= ord(c) <= 0xDFFF else c
    text = UNICODE_ESCAPE.sub(unescape, text)
    return ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", decode_text(text)))


def _json_strings(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _json_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _json_strings(v)
    elif isinstance(value, str):
        yield value


def scan_text(text: str, names, suffix: str = "", docs: bool = False) -> list:
    """Return sorted unique (line or 0, label) findings."""
    suffix = suffix.lower()
    banned, context = names
    decoded = normalise(text)
    variants = [(decoded, True)]
    if suffix in (".html", ".htm", ".xml"):
        keep = lambda repl: (lambda m: repl + "\n" * m.group(0).count("\n"))
        variants.append((HTML_RE.sub(keep(""), decoded), True))
        variants.append((HTML_RE.sub(keep(" "), decoded), True))
    if suffix == ".json" or text.lstrip().startswith(("{", "[")):
        try:
            doc = json.loads(text)
        except ValueError:
            doc = None
        if isinstance(doc, (dict, list)):
            # Each string on its own line; used only to catch decoded content.
            variants.append((normalise("\n".join(_json_strings(doc))), False))

    hits = set()
    seen = set()
    unique = []
    for variant, lined in variants:
        if not any(variant == old for old, _ in unique):
            unique.append((variant, lined))
    for variant, lined in unique:
        found = []
        for label, rx in RULES:
            for m in rx.finditer(variant):
                if docs and label == RECORD and OWN_RECORD.fullmatch(m.group(0)):
                    continue
                found.append((m.start(), label))

        tokens = list(re.finditer(r"[^\W_]+", variant))
        words = [t.group(0).casefold() for t in tokens]
        for i, t in enumerate(tokens):
            phrase = ""
            for j in range(i, min(len(tokens), i + 4)):
                if j > i and not GAP_RE.fullmatch(variant, tokens[j - 1].end(), tokens[j].start()):
                    break
                phrase = words[j] if j == i else phrase + " " + words[j]
                d = _digest(phrase)
                end = tokens[j].end()
                if d in banned or (d in context and (
                        ROLE_BEFORE.search(variant[max(0, t.start() - 40):t.start()])
                        or ROLE_AFTER.search(variant[end:end + 40]))):
                    found.append((t.start(), "internal name"))
                    break
        for pos, label in found:
            if lined:
                line = variant.count("\n", 0, pos) + 1
                hits.add((line, label))
                seen.add(label)
            elif label not in seen:
                hits.add((0, label))
                seen.add(label)
    return sorted(hits)


def _report(rel: str, hits: list) -> list:
    return [f"{rel}:{line}: internal wording ({label})" for line, label in hits]


def scan_file(path: Path, rel: str, names, docs: bool = False) -> list:
    try:
        if path.is_symlink():
            return [f"{rel}: symbolic link (fails closed)"]
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return [f"{rel}: cannot read as UTF-8 text (fails closed)"]
    return _report(rel, scan_text(text, names, path.suffix, docs=docs))


def _walk(root: Path, docs: bool):
    """Yield files and directories; raise on unreadable directories."""
    def fail(exc):
        raise exc
    for current, dirs, files in os.walk(root, onerror=fail):
        cur = Path(current)
        rel_dir = cur.relative_to(root)
        kept = []
        for d in sorted(dirs):
            if docs and (d in CACHE_SKIP or (rel_dir == Path(".") and d in ROOT_SKIP)):
                continue
            kept.append(d)
        dirs[:] = kept
        for d in dirs:
            yield cur / d
        for f in sorted(files):
            if docs and rel_dir == Path(".") and f == ".git":
                continue
            yield cur / f


def _name_hits(rel: str, names, docs: bool) -> list:
    hits = scan_text(rel, names, docs=docs)
    return [f"{rel}: internal wording in file name ({label})" for _, label in hits]


def check_generated(files: dict, names=None) -> list:
    """Check generated site content before anything is written."""
    try:
        names = load_names() if names is None else names
    except (OSError, ValueError, UnicodeError):
        return ["internal-name list unusable (fails closed)"]
    failures = []
    for rel, text in sorted(files.items()):
        failures += _name_hits(rel, names, docs=False)
        failures += _report(rel, scan_text(text, names, Path(rel).suffix))
    return failures


def scan_tree(root: Path, docs: bool = False, names=None) -> list:
    root = Path(root)
    prefix = "repository/" if docs else ""
    try:
        names = load_names() if names is None else names
    except (OSError, ValueError, UnicodeError):
        return ["internal-name list unusable (fails closed)"]
    if not root.is_dir():
        return [f"{prefix or 'site'}: directory missing (fails closed)"]
    failures = []
    count = 0
    try:
        for path in _walk(root, docs):
            rel = path.relative_to(root).as_posix()
            failures += _name_hits(rel, names, docs)
            if path.is_symlink():
                failures.append(f"{prefix}{rel}: symbolic link (fails closed)")
                continue
            if path.is_dir():
                continue
            count += 1
            if docs and rel in LICENCES:
                continue
            failures += [prefix + f for f in scan_file(path, rel, names, docs=docs)]
    except OSError:
        failures.append(f"{prefix or 'site'}: cannot read directory (fails closed)")
    if not count:
        failures.append(f"{prefix or 'site'}: directory empty (fails closed)")
    return list(dict.fromkeys(failures))


def scan_repository(root: Path = ROOT) -> list:
    root = Path(root)
    failures = scan_tree(root, docs=True)
    for rel in ("README.md", "STATUS.md"):
        if not (root / rel).is_file():
            failures.append(f"repository/{rel}: required file missing (fails closed)")
    if not (root / "changes").is_dir():
        failures.append("repository/changes/: required directory missing (fails closed)")
    return failures
