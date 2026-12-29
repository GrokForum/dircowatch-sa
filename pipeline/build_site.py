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
    ("/spending/", "Spending"),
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
    ("spending", "Spending on travel, summits and other expenditure"),
)
DESCRIPTION = ("A fact-first, zero-bias public record of South Africa's Department of International Relations "
               "and Cooperation (DIRCO) as an institution.")
ROBOTS_TXT = "User-agent: *\nDisallow: /\n"
CSP = "default-src 'none'; style-src 'self'; img-src 'self' https://grokforum.goatcounter.com; base-uri 'none'; form-action 'none'"
SECTION_TEXT = {"country": "Countries and territories", "international_organisation": "International organisations", "other": "Other"}
HEAD_TEXT = {"vacant": "Vacant", "not_listed": "Not listed"}
USE_TEXT = {"wave1": "Used in this build", "wave2": "Wave 2", "spending": "Spending", "reference": "Reference"}
WATCH_NETWORK_URL = "https://watch.grokforum.site/"
WATCH_NETWORK_TEXT = "Part of the Watch network — watch.grokforum.site"
LICENCE_LINE = "Software: AGPL-3.0. Data and text: CC BY-SA 4.0."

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



SHARED_PRIVACY_PATH = ROOT / "shared" / "watch-privacy-shared-section.html"

def gc_pixel(path: str) -> str:
    norm = "/404/" if path == "/404.html" else path
    if not norm.startswith("/"):
        norm = "/" + norm
    if not norm.endswith("/"):
        norm = norm + "/"
    return f'<img src="https://grokforum.goatcounter.com/count?p=/dircowatch{norm}" alt="" width="1" height="1">'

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
<p>{link(WATCH_NETWORK_URL, WATCH_NETWORK_TEXT)}</p>
<p>{e(LICENCE_LINE)}</p>
<p><abbr title="Errors and omissions excepted">E&amp;OE</abbr>. Findings are subject to the source data. Our methodology is published on the <a href="/method/">Method</a> page. Report errors to <a href="mailto:{PRIVACY_EMAIL}">{PRIVACY_EMAIL}</a>; confirmed errors will be retracted.</p>
{gc_pixel(path)}</footer>
</body>
</html>
"""


TYPE_TEXT = {"budget": "Budget", "appropriated": "Appropriated", "actual": "Actual", "received": "Received", "receivable": "Receivable"}


def money(value) -> str:
    if float(value).is_integer():
        return f"R{value:,.0f}"
    return f"R{value:,.2f}"


def published(row: dict) -> str:
    text = row["amount_as_published"]
    if row["source_unit"] == "R'000":
        return f"{text} (R'000)"
    return text


def amount_type(value: str) -> str:
    return f'<span class="label">{e(TYPE_TEXT[value])}</span>'


def source_cell(row: dict) -> str:
    cell = link(row["source_url"], row["reference"])
    if row["note"]:
        cell += f"<br>{e(row['note'])}"
    return cell


SPONSOR_TYPE_TEXT = {"received": "Received (cash)", "in-kind": "In-kind (received)", "pledged": "Pledged"}


def sponsors_section(s: dict) -> str:
    from decimal import Decimal

    g = s["g20_sponsors"]
    by = {r["id"]: r for r in s["summits"]}

    def dec(v):
        return Decimal(str(v))

    rows = []
    for r in g["rows"]:
        rows.append((e(r["sponsor"]), e(r["purpose"]), e(r["period"]),
                     f'<span class="num">{money(r["amount_rand"])}</span><br><span class="num">{e(published(r))}</span>',
                     f'<span class="label">{e(SPONSOR_TYPE_TEXT[r["amount_type"]])}</span>', source_cell(r)))
    cash = sum((dec(r["amount_rand"]) for r in g["rows"] if r["amount_type"] == "received"), Decimal(0))
    kind = sum((dec(r["amount_rand"]) for r in g["rows"] if r["amount_type"] == "in-kind"), Decimal(0))
    combined = cash + kind
    reported = by[g["comparison_id"]]
    difference = dec(reported["amount_rand"]) - combined
    earlier = by[g["earlier_id"]]
    receivable = by[g["receivable_id"]]
    other = sum((dec(r["amount_rand"]) for r in g["other_in_kind"]), Decimal(0))

    def m(v):
        n = int(v) if v == v.to_integral_value() else float(v)
        return money(n)

    comparison = [
        ("Named sponsors, cash received in 2025/26", cash),
        ("Named sponsors, in-kind received in 2025/26", kind),
        ("Named sponsors, cash and in-kind combined (calculated)", combined),
    ]
    comp_rows = [(e(name), f'<span class="num">{e(m(v))}</span>', "Sum of the sponsors table") for name, v in comparison]
    comp_rows.append((e(reported["item"]), f'<span class="num">{e(money(reported["amount_rand"]))}</span>',
                      link(reported["source_url"], reported["reference"])))
    diff_text = ("Reported sponsorships higher by" if difference > 0 else
                 "Named sponsors higher by" if difference < 0 else "No difference")
    comp_rows.append((e(diff_text), f'<span class="num">{e(m(abs(difference)))}</span>',
                      f"Difference between the two figures above (calculated). This difference includes the {e(m(other))} in excluded entries."))
    notes = "".join(f"<li>{e(n)}</li>" for n in g["notes"])
    excluded = "; ".join(
        f'{e(r["name"])}: {e(money(r["amount_rand"]))} ({link(r["source_url"], "PDF page " + r["source_url"].rsplit("#page=", 1)[-1])})'
        for r in g["other_in_kind"])
    return f"""<h3 id="g20-sponsors">G20 sponsors named by DIRCO</h3>
<p>{e(g["intro"])}</p>
{table(("Sponsor", "Purpose (as published)", "Period", "Amount (as published)", "Type", "Source"), rows)}
<h4 id="g20-sponsors-comparison">Named sponsors compared with the reported total</h4>
{table(("Figure", "Amount", "Basis"), comp_rows)}
<ul>{notes}</ul>
<p>Excluded 2025/26 entries described as "Various": {excluded}; total {e(m(other))}. Earlier unnamed G20 sponsorship: {e(money(earlier["amount_rand"]))} ({link(earlier["source_url"], earlier["reference"])}). G20 sponsorship receivable: {e(money(receivable["amount_rand"]))} ({link(receivable["source_url"], receivable["reference"])}).</p>"""


def spending_page(s: dict) -> str:
    years = ds.ANNUAL_YEARS
    by = {(r["line"], r["year"]): r for r in s["annual"]}

    def annual_table(lines) -> str:
        rows = []
        for line in lines:
            cells = [e(by[(line, years[0])]["item"])]
            for y in years:
                r = by[(line, y)]
                cells.append(f'<span class="num">{money(r["amount_rand"])}</span><br>{link(r["source_url"], r["reference"].split(", ")[-1] if "printed" not in r["reference"] else "PDF page " + r["source_url"].rsplit("#page=", 1)[-1])}')
            rows.append(tuple(cells))
        return table(("Line", *years), rows)

    chart = travel_chart(by, years)
    summit_rows = [(e(r["event"]), e(r["item"]), e(r["period"]), e(r["scope"]),
                    f'<span class="num">{money(r["amount_rand"])}</span><br><span class="num">{e(published(r))}</span>',
                    amount_type(r["amount_type"]), source_cell(r)) for r in s["summits"]]
    travel_rows = [(e(r["dates"]), e(r["trip"]), e(r["destination"]), e(r["traveller"]), e(r["delegation"]),
                    f'<span class="num">{money(r["amount_rand"])}</span><br><span class="num">{e(r["amount_as_published"])}</span>',
                    amount_type(r["amount_type"]), source_cell(r)) for r in s["travel"]]
    missing = [(e(r["item"]), e(r["detail"]), e(r["looked_in"])) for r in s["not_published"]]
    return f"""<h1>Spending: travel, summits and other expenditure</h1>
<p>{e(s["nominal_note"])}</p>
<p>{e(s["types_note"])}</p>
<p>Amounts are shown in rand, converted from the source unit where needed. The amount as published is shown under the rand amount. Annual Report figures are published in thousands of rand.</p>
<h2 id="annual">DIRCO spending by financial year</h2>
<p>Final appropriation and actual expenditure are the totals in each year&#x27;s appropriation statement. Travel and subsistence, operating leases, consultants, catering, and venues and facilities are actual expenditure from the goods and services note. Transfers to foreign governments and international organisations are actual expenditure from the appropriation statement by economic classification. The 2025/26 figures come from the copy of the Annual Report published by PMG, which includes the financial statements.</p>
{annual_table(("final_appropriation", "actual_expenditure"))}
<h3 id="travel-subsistence">Travel and subsistence</h3>
{annual_table(("travel_total", "travel_local", "travel_foreign"))}
{chart}
<h3 id="other-lines">Other expenditure lines</h3>
{annual_table(("operating_leases", "consultants", "catering", "venues", "transfers_intl"))}
<p>Operating leases: the notes to the 2020/21, 2021/22 and 2022/23 financial statements say operating leases are rental payments made in missions abroad for office space and accommodation for officials transferred abroad, paid in foreign currency.</p>
<h2 id="summits">Summits hosted</h2>
<p>Budgeted, appropriated, reported actual and sponsorship figures are listed separately and are not added together. They cover different scopes: the Leaders&#x27; Summit only, DIRCO&#x27;s part of the presidency, or all national departments.</p>
<h3 id="g20">{e(s["g20_sponsors"]["event"])}</h3>
{table(("Event", "Figure", "Period", "Scope", "Amount (as published)", "Type", "Source"), [row for row, r in zip(summit_rows, s["summits"]) if r["event"] == s["g20_sponsors"]["event"]])}
{sponsors_section(s)}
<h3 id="other-summits">Other summits hosted</h3>
{table(("Event", "Figure", "Period", "Scope", "Amount (as published)", "Type", "Source"), [row for row, r in zip(summit_rows, s["summits"]) if r["event"] != s["g20_sponsors"]["event"]])}
<h2 id="travel">Travel to summits and missions abroad</h2>
<p>Trip costs as reported in parliamentary replies. A trip that combined a summit with other engagements is shown as one cost, as the reply gives it. Delegation descriptions count the people listed in the reply and do not name support staff.</p>
{table(("Dates", "Trip", "Destination", "Traveller", "Delegation", "Amount (as published)", "Type", "Source"), travel_rows)}
<h2 id="not-published">Not published</h2>
{table(("Item", "What was found", "Where we looked"), missing)}
<p>Data checked on {e(s["as_of"])}.</p>"""


def travel_chart(by: dict, years) -> str:
    series = (("travel_local", "Local", "#4c78a8"), ("travel_foreign", "Foreign", "#f58518"))
    top = max(by[("travel_total", y)]["amount_rand"] for y in years)
    width, height, left, bottom, top_pad = 640, 260, 70, 40, 20
    plot_h = height - bottom - top_pad
    group = (width - left - 20) / len(years)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
             f'aria-labelledby="travel-chart-title" width="100%">',
             '<title id="travel-chart-title">Travel and subsistence, local and foreign, by financial year, nominal rand</title>']
    for frac in (0, 0.5, 1):
        y = top_pad + plot_h * (1 - frac)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - 20}" y2="{y:.1f}" stroke="#ccc"/>')
        parts.append(f'<text x="{left - 6}" y="{y + 4:.1f}" font-size="11" text-anchor="end">{top * frac / 1_000_000:,.0f}</text>')
    parts.append(f'<text x="8" y="12" font-size="11">R million</text>')
    for i, yr in enumerate(years):
        for j, (line, name, colour) in enumerate(series):
            v = by[(line, yr)]["amount_rand"]
            h = plot_h * v / top
            x = left + i * group + group * (0.15 + 0.35 * j)
            parts.append(f'<rect x="{x:.1f}" y="{top_pad + plot_h - h:.1f}" width="{group * 0.32:.1f}" height="{h:.1f}" fill="{colour}"><title>{e(yr)} {name}: {money(v)}</title></rect>')
        parts.append(f'<text x="{left + i * group + group / 2:.1f}" y="{height - bottom + 18}" font-size="12" text-anchor="middle">{e(yr)}</text>')
    for j, (line, name, colour) in enumerate(series):
        parts.append(f'<rect x="{left + j * 90}" y="{height - 14}" width="12" height="10" fill="{colour}"/>')
        parts.append(f'<text x="{left + j * 90 + 16}" y="{height - 5}" font-size="12">{name}</text>')
    parts.append("</svg>")
    return ('<figure>' + "".join(parts) + '<figcaption>Travel and subsistence, local and foreign, by financial year. '
            'Nominal rand, not adjusted for inflation. The figures are in the table above.</figcaption></figure>')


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
<li><a href="/spending/">Spending</a>: DIRCO spending by year from 2020/21 to 2025/26, including travel and subsistence, the cost of summits hosted, and reported costs of travel to summits.</li>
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
<li>Spending: for each financial year from 2020/21 to 2025/26, the final appropriation, actual expenditure, travel and subsistence (total, local and foreign), operating leases, consultants, catering, venues and facilities, and transfers to foreign governments and international organisations, from the annual reports. Summit and travel figures are those published in the National Treasury Vote 6 estimates and adjusted estimates and in parliamentary replies to the Minister on PMG that give a cost. Budgeted, appropriated and reported actual figures are kept apart and never added together. Named G20 sponsors and their cash and in-kind contributions are taken from Annexure 1H of DIRCO&#x27;s Annual Report 2025/26.</li>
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
    shared_html = SHARED_PRIVACY_PATH.read_text(encoding="utf-8")
    per_site_html = """<section id="about-this-site">
<h2>About this site</h2>

<h3>What this site is</h3>
<p>DIRCO Watch SA is a draft site about the Department of International Relations and Cooperation as an institution. It records what DIRCO does as an institution. It does not editorialise. Views of critics and defenders are attributed to whoever holds them. Our methodology is published on the <a href="/method/">Method</a> page.</p>

<h3>Sources</h3>
<ul>
<li>Primary official records: the department's reports and pages, National Treasury, the Auditor-General and parliamentary records.</li>
<li>Independent parliamentary monitors that publish the official record, such as PMG.</li>
<li>Media reports, used only as leads and marked as secondary.</li>
</ul>
<p>For each covered category and period, every item in the source is included. Items are not chosen for being favourable or unfavourable.</p>

<h3>What this site publishes and holds</h3>
<p>Audits, budget and performance, oversight, leadership, missions abroad, statements, UN votes and spending of the department.</p>

<h3>Names and masking on this site</h3>
<p>The shared privacy rules above apply. The site's pages state no further masking rule specific to this site.</p>

<h3>Scores, ratings and replies</h3>
<p>This site does not publish scores or ratings.</p>

<h3>Visitor counter on this site</h3>
<p>This site uses the GoatCounter visitor counter on every page. No view count is shown on the pages.</p>

<h3>How long information stays</h3>
<p>Each build replaces the published pages. Earlier versions stay in the site's public repository history. E-mail sent to <a href="mailto:privacy@grokforum.site">privacy@grokforum.site</a> is kept in that mailbox while the request is handled.</p>

<h3>Corrections on this site</h3>
<p>Requests to correct or remove content, and privacy questions, go to <a href="mailto:privacy@grokforum.site">privacy@grokforum.site</a>.</p>
</section>
"""
    return f"""<h1>Privacy notice</h1>
{shared_html}
{per_site_html}"""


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
        "/spending/": spending_page(d["spending"]),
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
