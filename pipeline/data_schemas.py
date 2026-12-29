"""Schema checks for the DIRCO Watch SA data files."""
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from dw_common import LABELS

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ALLOWED_HOSTS = {
    "dirco.gov.za", "www.dirco.gov.za", "treaties.dirco.gov.za", "pmg.org.za",
    "www.treasury.gov.za", "www.agsa.co.za", "treaties.un.org", "documents.un.org",
    "digitallibrary.un.org", "www.un.org", "dataverse.harvard.edu", "www.etenders.gov.za",
    "static.pmg.org.za",
}
SOURCE_STATUSES = {"ok", "unavailable"}
SOURCE_USES = {"used", "not_covered", "spending", "reference"}
MISSION_TYPES = {"Embassy", "High Commission", "Consulate", "Honorary consulate", "Permanent mission",
                 "Representative office", "Liaison office", "Other office"}
HEAD_STATUSES = {"listed", "vacant", "not_listed"}
SECTIONS = {"country", "international_organisation", "other"}
FINDING_CATEGORIES = {"audit", "expenditure", "property", "governance", "staffing"}
UNITS = {"ZAR", "percent", "count"}
QUESTION_RE = re.compile(r"^(NW|NO|CW|CO)\d+$")


class Checker:
    def __init__(self, name):
        self.name = name
        self.errors = []

    def err(self, where, msg):
        self.errors.append(f"{self.name}{where}: {msg}")

    def obj(self, v, where, keys):
        if not isinstance(v, dict):
            self.err(where, "expected object")
            return False
        extra = set(v) - set(keys)
        missing = set(keys) - set(v)
        if extra:
            self.err(where, f"unexpected fields {sorted(extra)}")
        if missing:
            self.err(where, f"missing fields {sorted(missing)}")
            return False
        return True

    def text(self, v, where, nullable=False):
        if v is None and nullable:
            return
        if not isinstance(v, str) or not v.strip():
            self.err(where, "expected non-empty text")

    def num(self, v, where):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            self.err(where, "expected number")
            return False
        return True

    def date(self, v, where):
        if not isinstance(v, str) or not DATE_RE.match(v):
            self.err(where, "expected YYYY-MM-DD")

    def url(self, v, where):
        if not isinstance(v, str):
            self.err(where, "expected URL")
            return
        parts = urlsplit(v)
        if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS or parts.username or parts.password:
            self.err(where, "URL is not an https link to a registered source host")

    def label(self, v, where):
        if v not in LABELS:
            self.err(where, "unknown fact label")

    def one_of(self, v, where, allowed):
        if v not in allowed:
            self.err(where, "value not allowed")

    def items(self, v, where, allow_empty=False):
        if not isinstance(v, list) or (not v and not allow_empty):
            self.err(where, "expected a list of items")
            return []
        return [(f"{where}[{i}]", x) for i, x in enumerate(v)]

    def head(self, doc, schema, keys):
        if not self.obj(doc, "", ("schema", "as_of", *keys)):
            return False
        if doc["schema"] != schema:
            self.err(".schema", "wrong schema id")
        self.date(doc["as_of"], ".as_of")
        return True


def validate_sources(doc):
    c = Checker("sources.json")
    if not c.head(doc, "dircowatch.sources/v1", ("sources",)):
        return c.errors
    seen = set()
    keys = ("id", "name", "url", "extra_urls", "format", "cadence", "used_in", "last_checked",
            "http_status", "status", "unavailable_reason", "notes")
    for w, s in c.items(doc["sources"], ".sources"):
        if not c.obj(s, w, keys):
            continue
        for k in ("id", "name", "format", "cadence", "notes"):
            c.text(s[k], f"{w}.{k}")
        if s["id"] in seen:
            c.err(w, "duplicate id")
        seen.add(s["id"])
        c.url(s["url"], f"{w}.url")
        for ew, u in c.items(s["extra_urls"], f"{w}.extra_urls", allow_empty=True):
            c.url(u, ew)
        c.one_of(s["used_in"], f"{w}.used_in", SOURCE_USES)
        c.date(s["last_checked"], f"{w}.last_checked")
        c.num(s["http_status"], f"{w}.http_status")
        c.one_of(s["status"], f"{w}.status", SOURCE_STATUSES)
        if s["status"] == "unavailable":
            c.text(s["unavailable_reason"], f"{w}.unavailable_reason")
        elif s["unavailable_reason"] is not None:
            c.err(w, "reachable source has an unavailable reason")
        elif s["http_status"] != 200:
            c.err(w, "reachable source without HTTP 200")
    return c.errors


def _quote(c, q, where, nullable=False):
    if q is None and nullable:
        return
    if c.obj(q, where, ("text", "page", "source_url")):
        c.text(q["text"], f"{where}.text")
        c.num(q["page"], f"{where}.page")
        c.url(q["source_url"], f"{where}.source_url")


def validate_audits(doc):
    c = Checker("audits_budget.json")
    keys = ("period", "coverage_note", "findings", "expenditure", "budget", "performance", "activities")
    if not c.head(doc, "dircowatch.audits_budget/v1", keys):
        return c.errors
    c.text(doc["period"], ".period")
    c.text(doc["coverage_note"], ".coverage_note")
    fkeys = ("id", "category", "title", "label", "summary", "source_id", "page", "source_url", "finding_by",
             "finding_quote", "explanation_by", "explanation_quote", "figures", "figures_page", "note")
    ids = set()
    for w, f in c.items(doc["findings"], ".findings"):
        if not c.obj(f, w, fkeys):
            continue
        for k in ("id", "title", "summary", "source_id", "finding_by", "explanation_by"):
            c.text(f[k], f"{w}.{k}")
        if f["id"] in ids:
            c.err(w, "duplicate id")
        ids.add(f["id"])
        c.one_of(f["category"], f"{w}.category", FINDING_CATEGORIES)
        c.label(f["label"], f"{w}.label")
        c.url(f["source_url"], f"{w}.source_url")
        c.num(f["page"], f"{w}.page")
        c.num(f["figures_page"], f"{w}.figures_page")
        c.text(f["note"], f"{w}.note", nullable=True)
        _quote(c, f["finding_quote"], f"{w}.finding_quote", nullable=True)
        _quote(c, f["explanation_quote"], f"{w}.explanation_quote")
        for fw, g in c.items(f["figures"], f"{w}.figures", allow_empty=True):
            if c.obj(g, fw, ("name", "value", "unit")):
                c.text(g["name"], f"{fw}.name")
                c.num(g["value"], f"{fw}.value")
                c.one_of(g["unit"], f"{fw}.unit", UNITS)
    x = doc["expenditure"]
    xkeys = ("source_id", "page", "source_url", "label", "unit", "final_appropriation", "actual_expenditure",
             "variance", "summary_quote", "programmes")
    if c.obj(x, ".expenditure", xkeys):
        c.url(x["source_url"], ".expenditure.source_url")
        c.label(x["label"], ".expenditure.label")
        c.text(x["summary_quote"], ".expenditure.summary_quote")
        totals = [0, 0, 0]
        ok = all(c.num(x[k], f".expenditure.{k}") for k in ("final_appropriation", "actual_expenditure", "variance"))
        for w, p in c.items(x["programmes"], ".expenditure.programmes"):
            if not c.obj(p, w, ("programme", "final_appropriation", "actual_expenditure", "variance", "explanation")):
                ok = False
                continue
            c.text(p["programme"], f"{w}.programme")
            c.text(p["explanation"], f"{w}.explanation")
            if all(c.num(p[k], f"{w}.{k}") for k in ("final_appropriation", "actual_expenditure", "variance")):
                if p["final_appropriation"] - p["actual_expenditure"] != p["variance"]:
                    c.err(w, "variance does not reconcile")
                totals[0] += p["final_appropriation"]
                totals[1] += p["actual_expenditure"]
                totals[2] += p["variance"]
            else:
                ok = False
        if ok and totals != [x["final_appropriation"], x["actual_expenditure"], x["variance"]]:
            c.err(".expenditure", "programme figures do not add up to the totals")
    b = doc["budget"]
    years = ("y2026_27", "y2027_28", "y2028_29")
    if c.obj(b, ".budget", ("source_id", "source_url", "label", "unit", "vote", "total", "programmes")):
        c.url(b["source_url"], ".budget.source_url")
        c.label(b["label"], ".budget.label")
        if c.obj(b["total"], ".budget.total", years):
            sums = dict.fromkeys(years, 0.0)
            ok = all(c.num(b["total"][y], f".budget.total.{y}") for y in years)
            for w, p in c.items(b["programmes"], ".budget.programmes"):
                if not c.obj(p, w, ("programme", *years)):
                    ok = False
                    continue
                c.text(p["programme"], f"{w}.programme")
                for y in years:
                    if c.num(p[y], f"{w}.{y}"):
                        sums[y] += p[y]
                    else:
                        ok = False
            # Printed figures are rounded to one decimal place.
            if ok and any(abs(sums[y] - b["total"][y]) > 0.25 for y in years):
                c.err(".budget", "programme allocations do not add up to the total")
    p = doc["performance"]
    pkeys = ("source_id", "label", "targets_total", "targets_achieved", "achievement_percent",
             "overall_source_url", "overall_note", "targets", "consular_cases")
    if c.obj(p, ".performance", pkeys):
        c.label(p["label"], ".performance.label")
        c.url(p["overall_source_url"], ".performance.overall_source_url")
        c.text(p["overall_note"], ".performance.overall_note")
        rows = c.items(p["targets"], ".performance.targets")
        achieved = 0
        for w, t in rows:
            if not c.obj(t, w, ("programme", "indicator", "target", "actual", "status", "reason", "page", "source_url")):
                continue
            for k in ("indicator", "target", "actual"):
                c.text(t[k], f"{w}.{k}")
            c.one_of(t["status"], f"{w}.status", {"achieved", "not_achieved"})
            c.url(t["source_url"], f"{w}.source_url")
            if t["status"] == "achieved":
                achieved += 1
                c.text(t["reason"], f"{w}.reason", nullable=True)
            else:
                c.text(t["reason"], f"{w}.reason")
        if len(rows) != p["targets_total"] or achieved != p["targets_achieved"]:
            c.err(".performance", "target rows do not match the stated totals")
        elif rows and round(100 * achieved / len(rows)) != p["achievement_percent"]:
            c.err(".performance", "achievement percentage does not match")
        cc = p["consular_cases"]
        if c.obj(cc, ".performance.consular_cases", ("page", "source_url", "total", "breakdown")):
            c.url(cc["source_url"], ".performance.consular_cases.source_url")
            total = 0
            for w, r in c.items(cc["breakdown"], ".performance.consular_cases.breakdown"):
                if c.obj(r, w, ("type", "count")) and c.num(r["count"], f"{w}.count"):
                    c.text(r["type"], f"{w}.type")
                    total += r["count"]
            if total != cc["total"]:
                c.err(".performance.consular_cases", "breakdown does not add up to the total")
    for w, a in c.items(doc["activities"], ".activities"):
        if c.obj(a, w, ("id", "title", "summary", "label", "quote", "page", "source_url")):
            for k in ("id", "title", "summary"):
                c.text(a[k], f"{w}.{k}")
            c.label(a["label"], f"{w}.label")
            c.url(a["source_url"], f"{w}.source_url")
            _quote(c, a["quote"], f"{w}.quote", nullable=True)
    return c.errors


def _period(c, block, where):
    c.date(block["period_start"], f"{where}.period_start")
    c.date(block["period_end"], f"{where}.period_end")
    return str(block["period_start"]), str(block["period_end"])


def validate_oversight(doc):
    c = Checker("oversight.json")
    if not c.head(doc, "dircowatch.oversight/v1", ("committee", "questions")):
        return c.errors
    urls = set()

    def common(item, w, start, end):
        c.date(item["date"], f"{w}.date")
        if isinstance(item["date"], str) and not start <= item["date"] <= end:
            c.err(w, "date outside the covered period")
        c.label(item["label"], f"{w}.label")
        c.url(item["source_url"], f"{w}.source_url")
        if item["source_url"] in urls:
            c.err(w, "duplicate source URL")
        urls.add(item["source_url"])

    com = doc["committee"]
    if c.obj(com, ".committee", ("name", "source_id", "source_url", "period_start", "period_end", "meetings")):
        c.text(com["name"], ".committee.name")
        c.url(com["source_url"], ".committee.source_url")
        start, end = _period(c, com, ".committee")
        for w, m in c.items(com["meetings"], ".committee.meetings"):
            if c.obj(m, w, ("date", "title", "label", "source_url")):
                c.text(m["title"], f"{w}.title")
                common(m, w, start, end)
    qs = doc["questions"]
    if c.obj(qs, ".questions", ("source_id", "source_url", "period_start", "period_end", "items")):
        c.url(qs["source_url"], ".questions.source_url")
        start, end = _period(c, qs, ".questions")
        codes = set()
        qkeys = ("code", "date", "type", "questioner", "addressed_to", "topic", "reply_summary", "label",
                 "source_url", "document_url")
        for w, q in c.items(qs["items"], ".questions.items"):
            if not c.obj(q, w, qkeys):
                continue
            for k in ("code", "type", "questioner", "addressed_to", "topic", "reply_summary"):
                c.text(q[k], f"{w}.{k}")
            if not isinstance(q["code"], str) or not QUESTION_RE.match(q["code"]):
                c.err(w, "bad question code")
            if q["code"] in codes:
                c.err(w, "duplicate question code")
            codes.add(q["code"])
            c.url(q["document_url"], f"{w}.document_url")
            common(q, w, start, end)
    return c.errors


def validate_leadership(doc):
    c = Checker("leadership.json")
    if not c.head(doc, "dircowatch.leadership/v1", ("source_id", "people")):
        return c.errors
    for w, p in c.items(doc["people"], ".people"):
        if c.obj(p, w, ("name", "role", "profile_url", "label", "source_url")):
            c.text(p["name"], f"{w}.name")
            c.text(p["role"], f"{w}.role")
            c.url(p["profile_url"], f"{w}.profile_url")
            c.url(p["source_url"], f"{w}.source_url")
            c.label(p["label"], f"{w}.label")
    return c.errors


def validate_missions(doc):
    c = Checker("missions.json")
    if not c.head(doc, "dircowatch.missions/v1", ("source_id", "note", "entries")):
        return c.errors
    c.text(doc["note"], ".note")
    mkeys = ("mission", "mission_type", "city", "head_title", "head_name", "head_status", "note")
    for w, e in c.items(doc["entries"], ".entries"):
        if not c.obj(e, w, ("country", "section", "accredited_from", "notes", "missions", "label", "source_url")):
            continue
        c.text(e["country"], f"{w}.country")
        c.one_of(e["section"], f"{w}.section", SECTIONS)
        c.label(e["label"], f"{w}.label")
        c.url(e["source_url"], f"{w}.source_url")
        for k in ("accredited_from", "notes"):
            for iw, s in c.items(e[k], f"{w}.{k}", allow_empty=True):
                c.text(s, iw)
        missions = c.items(e["missions"], f"{w}.missions", allow_empty=True)
        if not missions and not e["accredited_from"]:
            c.err(w, "entry has neither a mission nor an accreditation")
        for mw, m in missions:
            if not c.obj(m, mw, mkeys):
                continue
            c.text(m["mission"], f"{mw}.mission")
            c.one_of(m["mission_type"], f"{mw}.mission_type", MISSION_TYPES)
            c.one_of(m["head_status"], f"{mw}.head_status", HEAD_STATUSES)
            c.text(m["city"], f"{mw}.city", nullable=True)
            c.text(m["note"], f"{mw}.note", nullable=True)
            c.text(m["head_title"], f"{mw}.head_title", nullable=m["head_status"] == "not_listed")
            if m["head_status"] == "listed":
                c.text(m["head_name"], f"{mw}.head_name")
            elif m["head_name"] is not None:
                c.err(mw, "head name given for an unfilled post")
    return c.errors



STATEMENT_KINDS = {"Media statement", "Joint communiqué"}
VOTE_STAGES = {"Committee", "Plenary"}
SA_POSITIONS = {"In favour", "Against", "Abstaining", "Not listed"}
TALLY_RE = re.compile(r"^\d+-\d+-\d+$")
VOTE_ID_RE = re.compile(r"^V\d{3}$")


def validate_statements(doc):
    c = Checker("statements.json")
    if not c.head(doc, "dircowatch.statements/v1", ("source_id", "source_url", "period_start", "period_end", "coverage_note", "items")):
        return c.errors
    c.text(doc["source_id"], ".source_id")
    c.url(doc["source_url"], ".source_url")
    c.text(doc["coverage_note"], ".coverage_note")
    start, end = _period(c, doc, "")
    urls = set()
    prev = None
    for w, item in c.items(doc["items"], ".items"):
        if not c.obj(item, w, ("date", "title", "kind", "document_url", "label", "source_id", "source_url")):
            continue
        c.date(item["date"], f"{w}.date")
        if isinstance(item["date"], str) and not start <= item["date"] <= end:
            c.err(w, "date outside the covered period")
        if isinstance(item["date"], str) and prev is not None and item["date"] > prev:
            c.err(w, "items are not in newest-first order")
        if isinstance(item["date"], str):
            prev = item["date"]
        c.text(item["title"], f"{w}.title")
        c.one_of(item["kind"], f"{w}.kind", STATEMENT_KINDS)
        if item["document_url"] is not None:
            c.url(item["document_url"], f"{w}.document_url")
        c.label(item["label"], f"{w}.label")
        c.text(item["source_id"], f"{w}.source_id")
        c.url(item["source_url"], f"{w}.source_url")
        if item["source_url"] in urls:
            c.err(w, "duplicate source URL")
        urls.add(item["source_url"])
    return c.errors


def validate_unga_votes(doc):
    c = Checker("unga_votes.json")
    if not c.head(doc, "dircowatch.unga_votes/v1", ("coverage_note", "votes")):
        return c.errors
    c.text(doc["coverage_note"], ".coverage_note")
    ids = set()
    keys = ("id", "session", "body", "stage", "date", "meeting", "agenda_item", "proposal", "title",
            "vote_part", "outcome", "printed_tally", "listed_in_favour", "listed_against", "listed_abstaining",
            "south_africa", "note", "label", "source_id", "source_url")
    for w, v in c.items(doc["votes"], ".votes"):
        if not c.obj(v, w, keys):
            continue
        if not isinstance(v["id"], str) or not VOTE_ID_RE.match(v["id"]):
            c.err(w, "bad vote id")
        elif v["id"] in ids:
            c.err(w, "duplicate vote id")
        ids.add(v["id"])
        if isinstance(v["session"], bool) or not isinstance(v["session"], int) or v["session"] not in (80, 81):
            c.err(w, "session must be 80 or 81")
        c.text(v["body"], f"{w}.body")
        c.one_of(v["stage"], f"{w}.stage", VOTE_STAGES)
        c.date(v["date"], f"{w}.date")
        for k in ("meeting", "agenda_item", "note"):
            c.text(v[k], f"{w}.{k}", nullable=True)
        for k in ("proposal", "title", "vote_part", "outcome", "source_id"):
            c.text(v[k], f"{w}.{k}")
        if not isinstance(v["printed_tally"], str) or not TALLY_RE.match(v["printed_tally"]):
            c.err(w, "printed tally must be in favour-against-abstaining figures")
        for k in ("listed_in_favour", "listed_against", "listed_abstaining"):
            if isinstance(v[k], bool) or not isinstance(v[k], int) or v[k] < 0:
                c.err(f"{w}.{k}", "expected a non-negative whole number")
        c.one_of(v["south_africa"], f"{w}.south_africa", SA_POSITIONS)
        c.label(v["label"], f"{w}.label")
        c.url(v["source_url"], f"{w}.source_url")
        listed = (v["listed_in_favour"], v["listed_against"], v["listed_abstaining"])
        if isinstance(v["printed_tally"], str) and TALLY_RE.match(v["printed_tally"]) and all(isinstance(n, int) and not isinstance(n, bool) for n in listed):
            printed = tuple(int(n) for n in v["printed_tally"].split("-"))
            if printed != listed and printed != (listed[1], listed[0], listed[2]):
                c.err(w, "printed tally does not match the listed country counts")
            if printed != listed and not v["note"]:
                c.err(w, "tally difference needs a note")
    return c.errors



YEAR_RE = re.compile(r"^20\d{2}/\d{2}$")
SPENDING_TYPES = {"budget", "appropriated", "actual", "received", "receivable"}
SPENDING_UNITS = {"rand", "rand million", "rand billion", "R'000"}
ANNUAL_LINES = ("final_appropriation", "actual_expenditure", "travel_total", "travel_local", "travel_foreign",
                "operating_leases", "consultants", "catering", "venues", "transfers_intl")
ANNUAL_YEARS = ("2020/21", "2021/22", "2022/23", "2023/24", "2024/25", "2025/26")


def _amount(c, row, w, allowed_types=None):
    """Every spending row needs a source, an amount type, a year or period, a currency and an amount."""
    for k in ("source_id", "reference"):
        c.text(row[k], f"{w}.{k}")
    c.url(row["source_url"], f"{w}.source_url")
    c.one_of(row["amount_type"], f"{w}.amount_type", SPENDING_TYPES if allowed_types is None else allowed_types)
    c.one_of(row["source_unit"], f"{w}.source_unit", SPENDING_UNITS)
    if row["currency"] != "ZAR":
        c.err(f"{w}.currency", "currency must be ZAR")
    if not c.num(row["amount_rand"], f"{w}.amount_rand"):
        return
    if row["amount_rand"] < 0:
        c.err(f"{w}.amount_rand", "amount must not be negative")
    c.text(row["amount_as_published"], f"{w}.amount_as_published")
    c.text(row["note"], f"{w}.note", nullable=True)
    c.label(row["label"], f"{w}.label")


SPONSOR_TYPES = {"received", "in-kind", "pledged"}


def _sponsor_amount(c, r, w):
    """Check the published thousands figure against the rand amount."""
    if r["source_unit"] != "R'000":
        c.err(f"{w}.source_unit", "annual report sponsorships must use R'000")
    pub = r["amount_as_published"]
    if not isinstance(pub, str) or not re.fullmatch(r"[0-9]{1,3}(,[0-9]{3})*|[0-9]+", pub):
        c.err(f"{w}.amount_as_published", "expected a published thousands figure")
    elif isinstance(r["amount_rand"], (int, float)) and not isinstance(r["amount_rand"], bool):
        try:
            if Decimal(pub.replace(",", "")) * 1000 != Decimal(str(r["amount_rand"])):
                c.err(w, "amount does not match the published figure and unit")
        except InvalidOperation:
            c.err(w, "invalid amount")
    if r["period"] != "2025/26":
        c.err(f"{w}.period", "expected 2025/26")
    if r["source_id"] != "pmg-dirco-ar-2025-26":
        c.err(f"{w}.source_id", "expected the 2025/26 annual report")
    url = r["source_url"]
    m = re.fullmatch(r"https://static\.pmg\.org\.za/DIRCO_ANNUAL_REPORT_2025-2026\.pdf#page=(399|400|401|402)",
                     url) if isinstance(url, str) else None
    if not m:
        c.err(f"{w}.source_url", "expected Annexure 1H on PDF pages 399 to 402")
    elif r["reference"] != f"Annexure 1H, statement of gifts, donations and sponsorships received, PDF page {m.group(1)}":
        c.err(f"{w}.reference", "reference does not match the source page")
    elif "amount_type" in r:
        expected = "received" if m.group(1) == "399" else "in-kind"
        if r["amount_type"] != expected:
            c.err(f"{w}.amount_type", f"this page of Annexure 1H records {expected} sponsorships")


def _validate_g20_sponsors(c, doc, ident):
    g = doc["g20_sponsors"]
    keys = ("event", "comparison_id", "cash_total_id", "in_kind_total_id", "earlier_id", "receivable_id",
            "intro", "notes", "other_in_kind", "rows")
    if not c.obj(g, ".g20_sponsors", keys):
        return
    c.text(g["event"], ".g20_sponsors.event")
    c.text(g["intro"], ".g20_sponsors.intro")
    for w, n in c.items(g["notes"], ".g20_sponsors.notes"):
        c.text(n, w)
    summits = {r.get("id"): r for r in doc["summits"] if isinstance(r, dict) and isinstance(r.get("id"), str)} \
        if isinstance(doc["summits"], list) else {}
    required = {
        "comparison_id": ("g20-sponsorships", "received"),
        "cash_total_id": ("g20-sponsorship-cash-2025-26", "received"),
        "in_kind_total_id": ("g20-sponsorship-kind-2025-26", "received"),
        "earlier_id": ("g20-sponsorship-2024-25", "received"),
        "receivable_id": ("g20-sponsorship-receivable-2025-26", "receivable"),
    }
    refs = {}
    for k, (rid, typ) in required.items():
        r = summits.get(rid)
        if g[k] != rid or r is None or r.get("amount_type") != typ or r.get("event") != g["event"]:
            c.err(f".g20_sponsors.{k}", f"expected summit row {rid} of type {typ} for the same event")
        else:
            refs[k] = r

    row_keys = ("id", "sponsor", "purpose", "period", "amount_rand", "amount_as_published", "source_unit",
                "amount_type", "currency", "source_id", "source_url", "reference", "note", "label")
    seen = set()
    sums = {"received": [], "in-kind": []}
    for w, r in c.items(g["rows"], ".g20_sponsors.rows"):
        if not c.obj(r, w, row_keys):
            continue
        ident(r, w)
        for k in ("sponsor", "purpose", "period"):
            c.text(r[k], f"{w}.{k}")
        _amount(c, r, w, SPONSOR_TYPES)
        _sponsor_amount(c, r, w)
        key = tuple(str(r[k]).strip().casefold() for k in ("sponsor", "purpose", "period", "amount_type"))
        if key in seen:
            c.err(w, "duplicate sponsorship")
        seen.add(key)
        if isinstance(r["amount_type"], str) and r["amount_type"] in sums and c.num(r["amount_rand"], f"{w}.amount_rand"):
            sums[r["amount_type"]].append(r["amount_rand"])

    other_keys = ("name", "purpose", "period", "amount_rand", "amount_as_published", "source_unit",
                  "source_id", "source_url", "reference")
    for w, r in c.items(g["other_in_kind"], ".g20_sponsors.other_in_kind", allow_empty=True):
        if not c.obj(r, w, other_keys):
            continue
        for k in ("name", "purpose", "period", "source_id", "reference"):
            c.text(r[k], f"{w}.{k}")
        c.url(r["source_url"], f"{w}.source_url")
        _sponsor_amount(c, r, w)
        if c.num(r["amount_rand"], f"{w}.amount_rand"):
            if r["amount_rand"] < 0:
                c.err(f"{w}.amount_rand", "amount must not be negative")
            sums["in-kind"].append(r["amount_rand"])

    for typ, k in (("received", "cash_total_id"), ("in-kind", "in_kind_total_id")):
        total = refs.get(k, {}).get("amount_rand")
        if isinstance(total, (int, float)) and not isinstance(total, bool):
            if all(isinstance(v, (int, float)) for v in sums[typ]) and abs(sum(sums[typ]) - total) > 0.005:
                c.err(".g20_sponsors", f"{typ} sponsorships do not add up to the annual report total")


def validate_spending(doc):
    c = Checker("spending.json")
    if not c.head(doc, "dircowatch.spending/v1", ("nominal_note", "types_note", "annual", "summits", "travel", "g20_sponsors", "not_published")):
        return c.errors
    c.text(doc["nominal_note"], ".nominal_note")
    if isinstance(doc["nominal_note"], str) and "nominal" not in doc["nominal_note"]:
        c.err(".nominal_note", "must state that amounts are nominal")
    c.text(doc["types_note"], ".types_note")
    ids = set()

    def ident(row, w):
        c.text(row["id"], f"{w}.id")
        if row["id"] in ids:
            c.err(w, "duplicate id")
        ids.add(row["id"])

    annual_keys = ("id", "line", "item", "year", "amount_rand", "amount_as_published", "source_unit", "amount_type",
                   "currency", "source_id", "source_url", "reference", "note", "label")
    seen = set()
    values = {}
    for w, r in c.items(doc["annual"], ".annual"):
        if not c.obj(r, w, annual_keys):
            continue
        ident(r, w)
        c.one_of(r["line"], f"{w}.line", set(ANNUAL_LINES))
        c.text(r["item"], f"{w}.item")
        if not isinstance(r["year"], str) or not YEAR_RE.match(r["year"]):
            c.err(f"{w}.year", "expected a financial year such as 2024/25")
        _amount(c, r, w)
        if (r["line"], r["year"]) in seen:
            c.err(w, "duplicate line and year")
        seen.add((r["line"], r["year"]))
        values[(r["line"], r["year"])] = r["amount_rand"]
        expected = "appropriated" if r["line"] == "final_appropriation" else "actual"
        if r["amount_type"] != expected:
            c.err(f"{w}.amount_type", f"{r['line']} must be {expected}")
    for line in ANNUAL_LINES:
        for year in ANNUAL_YEARS:
            if (line, year) not in seen:
                c.err(".annual", f"missing {line} for {year}")
    for year in ANNUAL_YEARS:
        parts = [values.get((k, year)) for k in ("travel_local", "travel_foreign", "travel_total")]
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in parts):
            if abs(parts[0] + parts[1] - parts[2]) > 0.005:
                c.err(".annual", f"local and foreign travel do not add up to the total for {year}")

    summit_keys = ("id", "event", "item", "period", "amount_rand", "amount_as_published", "source_unit", "amount_type",
                   "currency", "scope", "source_id", "source_url", "reference", "note", "label")
    for w, r in c.items(doc["summits"], ".summits"):
        if not c.obj(r, w, summit_keys):
            continue
        ident(r, w)
        for k in ("event", "item", "period", "scope"):
            c.text(r[k], f"{w}.{k}")
        _amount(c, r, w)

    travel_keys = ("id", "traveller", "trip", "dates", "destination", "amount_rand", "amount_as_published", "source_unit",
                   "amount_type", "currency", "delegation", "source_id", "source_url", "reference", "note", "label")
    for w, r in c.items(doc["travel"], ".travel"):
        if not c.obj(r, w, travel_keys):
            continue
        ident(r, w)
        for k in ("traveller", "trip", "dates", "destination", "delegation"):
            c.text(r[k], f"{w}.{k}")
        _amount(c, r, w)
        if r["amount_type"] != "actual":
            c.err(f"{w}.amount_type", "travel rows must be actual")

    _validate_g20_sponsors(c, doc, ident)

    for w, r in c.items(doc["not_published"], ".not_published"):
        if c.obj(r, w, ("item", "detail", "looked_in")):
            for k in ("item", "detail", "looked_in"):
                c.text(r[k], f"{w}.{k}")
    return c.errors


VALIDATORS = {
    "sources.json": validate_sources,
    "audits_budget.json": validate_audits,
    "oversight.json": validate_oversight,
    "leadership.json": validate_leadership,
    "missions.json": validate_missions,
    "statements.json": validate_statements,
    "unga_votes.json": validate_unga_votes,
    "spending.json": validate_spending,
}


def source_ids_used(doc):
    if isinstance(doc, dict):
        for k, v in doc.items():
            if k == "source_id":
                yield v
            else:
                yield from source_ids_used(v)
    elif isinstance(doc, list):
        for v in doc:
            yield from source_ids_used(v)
