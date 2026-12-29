"""Build the DIRCO Watch SA static draft site.

Usage: python pipeline/build_site.py [out_dir]   (default: build/site)

Every page carries a visible DRAFT banner and a noindex, nofollow robots meta;
robots.txt disallows all crawling. The build writes nothing if the data gate fails.
"""
import hashlib
import html
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import data_schemas as ds
import popia_gate
from dw_common import DATA_DIR, LABELS, PRIVACY_EMAIL, PRIVACY_RULES, ROOT, SIBLINGS, SITE_NAME, SITE_URL

DEFAULT_OUT = ROOT / "build" / "site"
PAGES = (
    ("/", "Home"),
    ("/audits/", "Audits, budget and performance"),
    ("/oversight/", "Oversight"),
    ("/leadership/", "Leadership"),
    ("/missions/", "Missions abroad"),
    ("/statements/", "Statements"),
    ("/votes/", "UN votes"),
    ("/sources/", "Sources"),
    ("/method/", "Method"),
    ("/privacy/", "Privacy"),
)
DATASETS = (
    ("sources", "Source register"),
    ("audits_budget", "Audits, budget, property, vacancies and performance"),
    ("oversight", "Parliamentary oversight"),
    ("leadership", "Leadership"),
    ("missions", "Missions abroad"),
    ("statements", "Media statements timeline"),
    ("unga_votes", "UN General Assembly votes"),
)
DESCRIPTION = ("A fact-first, zero-bias public record of South Africa's Department of International Relations "
               "and Cooperation (DIRCO) as an institution.")
ROBOTS_TXT = "User-agent: *\nDisallow: /\n"
CSP = "default-src 'none'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'"
SECTION_TEXT = {"country": "Countries and territories", "international_organisation": "International organisations", "other": "Other"}
HEAD_TEXT = {"vacant": "Vacant", "not_listed": "Not listed"}
USE_TEXT = {"wave1": "Used in this build", "wave2": "Wave 2", "reference": "Reference"}

CSS = """body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;line-height:1.5;margin:0;color:#1b1b1b;background:#fff}
.skip{position:absolute;left:-9999px}
.draft{background:#fff4d6;border-bottom:2px solid #c98a00;padding:.5rem 1rem}
header,main,footer{max-width:64rem;margin:0 auto;padding:0 1rem}
.brand{font-weight:700;font-size:1.2rem}
nav ul{list-style:none;padding:0;display:flex;gap:1rem;flex-wrap:wrap}
table{border-collapse:collapse;width:100%;margin:1rem 0}
th,td{border:1px solid #ccc;padding:.35rem .5rem;text-align:left;vertical-align:top}
th{background:#f3f3f3}
.num{text-align:right;white-space:nowrap}
.label{display:inline-block;border:1px solid #888;border-radius:3px;padding:0 .35rem;font-size:.85rem}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(18rem,1fr));gap:1rem}
blockquote{margin:.5rem 0;padding-left:.75rem;border-left:3px solid #bbb}
footer{border-top:1px solid #ccc;margin-top:2rem;padding-top:1rem;font-size:.9rem}
"""


def e(text) -> str:
    return html.escape(str(text), quote=True)


def link(url: str, text: str) -> str:
    return f'<a href="{e(url)}" rel="noopener noreferrer">{e(text)}</a>'


def label(value: str) -> str:
    return f'<span class="label">{e(value)}</span>'


def rand(value) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}R{abs(value) / 1_000_000:,.3f} million"


def figure(g: dict) -> str:
    if g["unit"] == "ZAR":
        return rand(g["value"])
    if g["unit"] == "percent":
        return f"{g['value']}%"
    return f"{g['value']:,}"


def table(headers, rows) -> str:
    head = "".join(f'<th scope="col">{e(h)}</th>' for h in headers)
    body = "\n".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>\n{body}\n</tbody></table>"


def quote(q: dict, by: str) -> str:
    return (f"<blockquote><p>{e(q['text'])}</p></blockquote>"
            f"<p>{e(by)}, {link(q['source_url'], 'Annual Report page ' + str(q['page']))}</p>")


def page(path: str, title: str, body: str) -> str:
    nav = "".join(
        f'<li><a href="{href}"{" aria-current=\"page\"" if href == path else ""}>{e(name)}</a></li>'
        for href, name in PAGES
    )
    siblings = " · ".join(link(url, name) for name, url in SIBLINGS)
    return f"""<!doctype html>
<html lang="en-ZA">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="no-referrer">
<link rel="stylesheet" href="/assets/site.css">
<title>DRAFT · {e(title)} · {e(SITE_NAME)}</title>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="draft" role="note"><p><strong>DRAFT.</strong> This site is an unfinished draft and is not published. It is not indexed. Every fact carries a source and a label.</p></div>
<header><p class="brand"><a href="/">{e(SITE_NAME)}</a></p>
<nav aria-label="Site"><ul>{nav}</ul></nav></header>
<main id="main">
{body}
</main>
<footer><p>Fact labels: Proven, Established, Alleged, Disputed, Not established (<a href="/method/">Method</a>). <a href="/privacy/">Privacy notice</a>.</p>
<p>Privacy contact: <a href="mailto:{PRIVACY_EMAIL}">{PRIVACY_EMAIL}</a>.</p>
<p>Sister sites: {siblings}</p>
<p>E&amp;OE. Findings are subject to the source data. Report errors to <a href="mailto:{PRIVACY_EMAIL}">{PRIVACY_EMAIL}</a>; confirmed errors will be retracted.</p></footer>
</body>
</html>
"""


def home_page(d: dict) -> str:
    a, o, m = d["audits_budget"], d["oversight"], d["missions"]
    perf = a["performance"]
    missions = [x for en in m["entries"] for x in en["missions"]]
    vacant = sum(1 for x in missions if x["head_status"] == "vacant")
    unavailable = sum(1 for s in d["sources"]["sources"] if s["status"] == "unavailable")
    rows = [(f'<a href="/audits/#{e(f["id"])}">{e(f["title"])}</a>', e(f["summary"]), label(f["label"])) for f in a["findings"]]
    acts = [(e(x["title"]), e(x["summary"]), label(x["label"]), link(x["source_url"], f"Annual Report page {x['page']}")) for x in a["activities"]]
    return f"""<h1>{e(SITE_NAME)}</h1>
<p>{e(DESCRIPTION)}</p>
<p>Data checked on {e(a['as_of'])}. Problems and routine work from the same sources are shown together. See the <a href="/method/">method</a>.</p>
<h2>Performance in {e(a['period'])}</h2>
<p>{perf['targets_achieved']} of {perf['targets_total']} annual performance targets were achieved ({perf['achievement_percent']}%). {label(perf['label'])} {link(perf['overall_source_url'], 'Ministerial reply NW4747')}. <a href="/audits/#performance">All targets</a>.</p>
{table(("Activity", "Record", "Label", "Source"), acts)}
<h2>Audit, spending, property and staffing in {e(a['period'])}</h2>
{table(("Item", "Record", "Label"), rows)}
<h2>Budget</h2>
<p>The 2026/27 allocation for Vote 6 is R{a['budget']['total']['y2026_27']:,.1f} million. {label(a['budget']['label'])} {link(a['budget']['source_url'], 'National Treasury, Vote 6')}.</p>
<h2>Other records</h2>
<ul>
<li><a href="/oversight/">Oversight</a>: {len(o['committee']['meetings'])} committee meetings and {len(o['questions']['items'])} parliamentary questions.</li>
<li><a href="/leadership/">Leadership</a>: {len(d['leadership']['people'])} office holders.</li>
<li><a href="/missions/">Missions abroad</a>: {len(missions)} listings across {len(m['entries'])} entries; {vacant} head posts marked vacant.</li>
<li><a href="/statements/">Statements</a>: {len(d['statements']['items'])} DIRCO media statements and joint communiqués from {e(d['statements']['period_start'])} to {e(d['statements']['period_end'])}.</li>
<li><a href="/votes/">UN votes</a>: {len(d['unga_votes']['votes'])} recorded General Assembly votes with South Africa's position.</li>
<li><a href="/sources/">Sources</a>: {len(d['sources']['sources'])} registered, {unavailable} unavailable.</li>
</ul>"""


def audits_page(a: dict) -> str:
    parts = [f"<h1>Audits, budget and performance</h1><p>{e(a['coverage_note'])}</p>",
             f"<h2>Audit, spending, property and staffing, {e(a['period'])}</h2>"]
    for f in a["findings"]:
        figs = table(("Figure", "Value"), [(e(g["name"]), e(figure(g))) for g in f["figures"]]) if f["figures"] else ""
        fig_src = ""
        if f["figures"] and f["figures_page"] != f["page"]:
            base = f["source_url"].split("#")[0]
            fig_src = f"<p>Figures: {link(base + '#page=' + str(f['figures_page']), 'Annual Report page ' + str(f['figures_page']))}</p>"
        left = quote(f["finding_quote"], f["finding_by"]) if f["finding_quote"] else f"<p>{e(f['finding_by'])}</p>"
        note = f"<p>{e(f['note'])}</p>" if f["note"] else ""
        parts.append(
            f'<section id="{e(f["id"])}"><h3>{e(f["title"])} {label(f["label"])}</h3>'
            f"<p>{e(f['summary'])} {link(f['source_url'], 'Annual Report page ' + str(f['page']))}</p>{figs}{fig_src}"
            f'<div class="pair"><div><h4>Finding</h4>{left}</div><div><h4>Department\'s account</h4>'
            f"{quote(f['explanation_quote'], f['explanation_by'])}</div></div>{note}</section>"
        )
    x = a["expenditure"]
    rows = [(e(p["programme"]), e(rand(p["final_appropriation"])), e(rand(p["actual_expenditure"])), e(rand(p["variance"])), e(p["explanation"])) for p in x["programmes"]]
    rows.append(("<strong>Total</strong>", e(rand(x["final_appropriation"])), e(rand(x["actual_expenditure"])), e(rand(x["variance"])), ""))
    parts.append(f"<h2>Expenditure, {e(a['period'])} {label(x['label'])}</h2>"
                 f"<blockquote><p>{e(x['summary_quote'])}</p></blockquote><p>{link(x['source_url'], 'Annual Report page ' + str(x['page']))}. A negative variance is overspending.</p>"
                 + table(("Programme", "Final appropriation", "Actual expenditure", "Variance", "Department's explanation"), rows))
    b = a["budget"]
    ys = ("y2026_27", "y2027_28", "y2028_29")
    rows = [(e(p["programme"]), *(f"{p[y]:,.1f}" for y in ys)) for p in b["programmes"]]
    rows.append(("<strong>Total</strong>", *(f"{b['total'][y]:,.1f}" for y in ys)))
    parts.append(f"<h2>Budget allocation, Vote {b['vote']} {label(b['label'])}</h2><p>R million. {link(b['source_url'], 'National Treasury, 2026 Estimates of National Expenditure')}</p>"
                 + table(("Programme", "2026/27", "2027/28", "2028/29"), rows))
    p = a["performance"]
    rows = [(str(t["programme"]), e(t["indicator"]), e(t["target"]), e(t["actual"]),
             "Achieved" if t["status"] == "achieved" else f"Not achieved. Reason given: {e(t['reason'])}",
             link(t["source_url"], f"Page {t['page']}")) for t in p["targets"]]
    cc = p["consular_cases"]
    parts.append(f'<h2 id="performance">Performance targets, {e(a["period"])} {label(p["label"])}</h2>'
                 f"<p>{p['targets_achieved']} of {p['targets_total']} targets achieved ({p['achievement_percent']}%). {e(p['overall_note'])} {link(p['overall_source_url'], 'NW4747')}</p>"
                 + table(("Programme", "Indicator", "Target", "Actual", "Result", "Annual Report"), rows)
                 + f"<h3>Consular cases</h3><p>{cc['total']:,} cases. {link(cc['source_url'], 'Annual Report page ' + str(cc['page']))}</p>"
                 + table(("Type", "Cases"), [(e(r["type"]), f"{r['count']:,}") for r in cc["breakdown"]]))
    parts.append(f"<h2>Diplomatic and service activity, {e(a['period'])}</h2>")
    for act in a["activities"]:
        q = quote(act["quote"], "DIRCO") if act["quote"] else f"<p>{link(act['source_url'], 'Annual Report page ' + str(act['page']))}</p>"
        parts.append(f"<h3>{e(act['title'])} {label(act['label'])}</h3><p>{e(act['summary'])}</p>{q}")
    return "\n".join(parts)


def oversight_page(o: dict) -> str:
    c, q = o["committee"], o["questions"]
    mrows = [(e(m["date"]), e(m["title"]), label(m["label"]), link(m["source_url"], f"PMG, {m['date']}")) for m in c["meetings"]]
    qrows = [(e(i["code"]), e(i["date"]), e(i["type"]), e(i["questioner"]), e(i["topic"]), e(i["reply_summary"]), label(i["label"]),
              link(i["source_url"], f"PMG, {i['date']}")) for i in q["items"]]
    return f"""<h1>Parliamentary oversight</h1>
<h2>Committee meetings</h2>
<p>All meetings of the {link(c['source_url'], c['name'] + ' committee')} listed by PMG from {e(c['period_start'])} to {e(c['period_end'])}. Titles are as published by PMG.</p>
{table(("Date", "Meeting", "Label", "Source"), mrows)}
<h2>Questions to the Minister</h2>
<p>All {link(q['source_url'], 'questions to the Minister of International Relations and Cooperation')} listed by PMG from {e(q['period_start'])} to {e(q['period_end'])}. Topics and reply summaries are ours; the full question and reply are at the source. The label applies to the record of what was asked and answered.</p>
{table(("Question", "Date", "Type", "Asked by", "Topic", "Reply summary", "Label", "Source"), qrows)}"""


def leadership_page(l: dict) -> str:
    rows = [(e(p["role"]), e(p["name"]), label(p["label"]), link(p["profile_url"], "DIRCO profile")) for p in l["people"]]
    src = l["people"][0]["source_url"]
    return (f"<h1>Leadership</h1><p>Office holders listed on {link(src, 'DIRCO leadership page')}, checked {e(l['as_of'])}.</p>"
            + table(("Role", "Name", "Label", "Source"), rows))


def missions_page(m: dict) -> str:
    missions = [x for en in m["entries"] for x in en["missions"]]
    counts = Counter(x["mission_type"] for x in missions)
    parts = [f"<h1>Missions abroad</h1><p>{e(m['note'])} Checked {e(m['as_of'])}. Only the head of each mission is recorded. Contact details and street addresses are left out.</p>",
             table(("Type", "Listings"), [(e(k), str(v)) for k, v in counts.most_common()])]
    for section, heading in SECTION_TEXT.items():
        rows = []
        for en in (x for x in m["entries"] if x["section"] == section):
            src = link(en["source_url"], "DIRCO list")
            extra = " ".join(en["accredited_from"] + en["notes"])
            if not en["missions"]:
                rows.append((e(en["country"]), e(extra), "", "", "", label(en["label"]), src))
                continue
            for i, x in enumerate(en["missions"]):
                name = e(x["mission"]) + (f" ({e(x['note'])})" if x["note"] else "")
                if i == 0 and extra:
                    name += f"<br>{e(extra)}"
                head = e(x["head_name"]) if x["head_name"] else e(HEAD_TEXT[x["head_status"]])
                rows.append((e(en["country"]), name, e(x["city"] or "Not stated"), e(x["head_title"] or "Not listed"), head, label(en["label"]), src))
        if rows:
            parts.append(f"<h2>{e(heading)}</h2>" + table(("Country or organisation", "Mission", "City", "Head title", "Head", "Label", "Source"), rows))
    return "\n".join(parts)



def statements_page(s: dict) -> str:
    rows = []
    for item in s["items"]:
        src = link(item["source_url"], "DIRCO statement")
        if item["document_url"]:
            src += " · " + link(item["document_url"], "Attached PDF")
        rows.append((e(item["date"]), e(item["title"]), e(item["kind"]), label(item["label"]), src))
    return (f"<h1>Statements</h1><p>{e(s['coverage_note'])}</p>"
            f"<p>{len(s['items'])} statements from {e(s['period_start'])} to {e(s['period_end'])}. "
            f"Archive: {link(s['source_url'], 'DIRCO Media Statement category')}.</p>"
            + table(("Date", "Title", "Type", "Label", "Source"), rows))


def votes_page(v: dict) -> str:
    counts = Counter(x["south_africa"] for x in v["votes"])
    summary = table(("South Africa", "Recorded votes"), [(e(k), str(counts[k])) for k in ("In favour", "Against", "Abstaining", "Not listed") if counts[k]])
    rows = []
    for x in v["votes"]:
        listed = f"{x['listed_in_favour']}-{x['listed_against']}-{x['listed_abstaining']}"
        note = f"<br>{e(x['note'])}" if x["note"] else ""
        part = "" if x["vote_part"] == "Whole proposal" else f"<br>{e(x['vote_part'])}"
        rows.append((
            e(x["date"]),
            e(f"{x['session']} · {x['body']}"),
            e(x["proposal"]) + part,
            e(x["title"]),
            e(x["outcome"]),
            e(x["printed_tally"]),
            e(listed),
            e(x["south_africa"]),
            label(x["label"]),
            link(x["source_url"], x["source_id"]) + note,
        ))
    return (f"<h1>UN General Assembly votes</h1><p>{e(v['coverage_note'])}</p>"
            f"<p>{len(v['votes'])} recorded votes. Tallies are shown as printed by the source, in the order in favour, against, abstaining, except where a note says the printed or stated figures are reversed. The listed counts are the countries named in the source lists.</p>"
            + summary
            + table(("Date", "Session and body", "Proposal", "Title", "Outcome", "Printed tally", "Listed counts", "South Africa", "Label", "Source"), rows))


def sources_page(s: dict) -> str:
    rows = []
    for src in s["sources"]:
        status = "Reachable" if src["status"] == "ok" else f"Unavailable: {src['unavailable_reason']}"
        extra = f" and {len(src['extra_urls'])} further pages" if src["extra_urls"] else ""
        rows.append((link(src["url"], src["name"]) + e(extra), e(status), str(src["http_status"]), e(src["last_checked"]),
                     e(USE_TEXT[src["used_in"]]), e(src["notes"])))
    return ("<h1>Sources</h1><p>Every source checked for this site, with the result of the check.</p>"
            + table(("Source", "Status", "HTTP", "Checked", "Use", "Notes"), rows))


def method_page(d: dict) -> str:
    a, o = d["audits_budget"], d["oversight"]
    labels = table(("Label", "Meaning"), [(label(k), e(v)) for k, v in LABELS.items()])
    return f"""<h1>Method</h1>
<h2>Stance</h2>
<p>This site records what DIRCO does as an institution. It does not editorialise. Views of critics and defenders are attributed to whoever holds them.</p>
<h2>Fact labels</h2>
{labels}
<p>Proven means the record itself was checked against the primary source. Where the source is the department's own report, the label shows that the department reported it.</p>
<h2>Sources</h2>
<ol>
<li>Primary official records: the department's reports and pages, National Treasury, the Auditor-General and parliamentary records.</li>
<li>Independent parliamentary monitors that publish the official record, such as PMG.</li>
<li>Media reports, used only as leads and marked as secondary.</li>
</ol>
<h2>Selection rule</h2>
<p>For each covered category and period, every item in the source is included. Items are not chosen for being favourable or unfavourable.</p>
<ul>
<li>Performance: all {a['performance']['targets_total']} annual performance targets for {e(a['period'])}.</li>
<li>Spending: all programmes in the {e(a['period'])} expenditure table and the 2026/27 budget, and the unauthorised, irregular and fruitless and wasteful expenditure reconciliations.</li>
<li>Committee meetings: all listed from {e(o['committee']['period_start'])} to {e(o['committee']['period_end'])}.</li>
<li>Parliamentary questions: all listed from {e(o['questions']['period_start'])} to {e(o['questions']['period_end'])}.</li>
<li>Leadership and missions: every entry on the department's leadership page and missions list on the date checked.</li>
<li>Statements: every post in the DIRCO Media Statement category archive dated in 2026, including joint communiqués in that archive. Media invites, media advisories and media alerts are not included.</li>
<li>UN votes: every recorded vote in the official UN documents named on the <a href="/votes/">UN votes</a> page. Votes whose country lists could not be read are left out, not estimated.</li>
</ul>
<p>Audit and governance findings are the audit opinion, material irregularity and compliance matters stated in the Annual Report. The diplomatic and service activity list is a set of examples from the same report and is not exhaustive.</p>
<h2>Findings and explanations</h2>
<p>Each finding is shown beside the department's own account from the same source. Quotations are reproduced as published.</p>
<h2>Unavailable sources</h2>
<p>A source that cannot be read is kept in the <a href="/sources/">source register</a> with the technical reason and the date checked. No data is taken from it.</p>
<h2>Scope</h2>
<p>This site covers the department as an institution. Profiles of individual politicians and procurement records are held by sister sites.</p>"""


def privacy_page() -> str:
    rules = "\n".join(f"<li>{e(r)}</li>" for r in PRIVACY_RULES)
    return f"""<h1>Privacy notice</h1>
<p>{e(SITE_NAME)} is a draft site about the Department of International Relations and Cooperation as an institution. It does not ask visitors for personal information, set cookies or run scripts.</p>
<h2>Privacy rules</h2>
<p>These ten rules apply on every watch site.</p>
<ol>
{rules}
</ol>
<h2>Contact</h2>
<p>Corrections, privacy questions and removal requests go to <a href="mailto:{PRIVACY_EMAIL}">{PRIVACY_EMAIL}</a>.</p>"""


def not_found_page() -> str:
    """Custom 404 page: same head, DRAFT banner, navigation and footer as every other page."""
    body = '<h1>Page not found</h1>\n<p>The page you asked for does not exist on this site. <a href="/">Back to the home page</a>.</p>'
    return page("/404.html", "Page not found", body)


def sitemap(as_of: str) -> str:
    urls = "".join(f"  <url>\n    <loc>{SITE_URL}{p}</loc>\n    <lastmod>{as_of}</lastmod>\n  </url>\n" for p, _ in PAGES)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'


def llms() -> str:
    pages = "\n".join(f"- [{n}]({SITE_URL}{p})" for p, n in PAGES)
    return (f"# {SITE_NAME}\n\n> {DESCRIPTION}\n\n"
            "Status: DRAFT (not indexed; robots.txt Disallow: /; noindex, nofollow)\n"
            "Software: AGPL-3.0. Data and text: CC BY-SA 4.0. Closed or proprietary use requires a written agreement (see COMMERCIAL.md). "
            "Official and third-party source material remains under its own terms.\n"
            f"Static HTML with no JavaScript. Drafts are labelled.\nContact: {PRIVACY_EMAIL}\n\n## Pages\n\n{pages}\n\n"
            f"## Machine-readable\n\n- [Sitemap]({SITE_URL}/sitemap.xml)\n- [Site manifest]({SITE_URL}/manifest.json)\n")


def manifest(data_dir: Path, as_of: str) -> dict:
    return {
        "schema": "dircowatch.manifest/v1",
        "site_id": "dircowatch-sa",
        "name": SITE_NAME,
        "status": "DRAFT",
        "data_as_of": as_of,
        "cadence_days": None,
        "indexable": False,
        "methodology_url": f"{SITE_URL}/method/",
        "privacy_url": f"{SITE_URL}/privacy/",
        "sitemap_url": f"{SITE_URL}/sitemap.xml",
        "llms_url": f"{SITE_URL}/llms.txt",
        "licence_code": "AGPL-3.0",
        "licence_data": "CC BY-SA 4.0",
        "contact": PRIVACY_EMAIL,
        "pages": [p for p, _ in PAGES],
        "datasets": [
            {"id": i, "title": t, "file": f"data/{i}.json",
             "sha256": hashlib.sha256((data_dir / f"{i}.json").read_bytes()).hexdigest(),
             "published_in_site": False}
            for i, t in DATASETS
        ],
    }


def build(out: Path = DEFAULT_OUT, data_dir: Path = DATA_DIR) -> Path:
    out, data_dir = Path(out), Path(data_dir)
    failures = popia_gate.check_tree(data_dir)
    if failures:
        raise SystemExit("data gate failed:\n" + "\n".join(failures))
    d = {name[:-5]: json.loads((data_dir / name).read_text(encoding="utf-8")) for name in ds.VALIDATORS}
    as_of = max(doc["as_of"] for doc in d.values())
    bodies = {
        "/": home_page(d),
        "/audits/": audits_page(d["audits_budget"]),
        "/oversight/": oversight_page(d["oversight"]),
        "/leadership/": leadership_page(d["leadership"]),
        "/missions/": missions_page(d["missions"]),
        "/statements/": statements_page(d["statements"]),
        "/votes/": votes_page(d["unga_votes"]),
        "/sources/": sources_page(d["sources"]),
        "/method/": method_page(d),
        "/privacy/": privacy_page(),
    }
    files = {f"{p.lstrip('/')}index.html": page(p, n, bodies[p]) for p, n in PAGES}
    files.update({
        "assets/site.css": CSS,
        "robots.txt": ROBOTS_TXT,
        "sitemap.xml": sitemap(as_of),
        "llms.txt": llms(),
        "manifest.json": json.dumps(manifest(data_dir, as_of), indent=2) + "\n",
        "404.html": not_found_page(),
    })
    if out.exists():
        if not (out / "robots.txt").is_file() and any(out.iterdir()):
            raise SystemExit("output directory exists and does not look like a previous build")
        shutil.rmtree(out)
    for rel, text in files.items():
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return out


def main(argv) -> int:
    out = build(Path(argv[1]) if len(argv) > 1 else DEFAULT_OUT)
    print(f"built {len(PAGES)} pages and 404.html in {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
