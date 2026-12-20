#!/usr/bin/env python3
"""Build a Markdown report of yesterday's site visits from GoatCounter.

Env: GOATCOUNTER_CODE (the part before .goatcounter.com), GOATCOUNTER_TOKEN (API key),
REPORT_TZ_OFFSET (hours, default 5.5 for India), OUT (output path, default report.md).
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

CODE = os.environ["GOATCOUNTER_CODE"].strip()
# Accept the bare code, or a pasted URL / script tag such as https://jamabandi7.goatcounter.com/count
m = re.search(r"([a-z0-9-]+)\.goatcounter\.com", CODE, re.I)
CODE = (m.group(1) if m else CODE).strip().strip("/").lower()
TOKEN = os.environ["GOATCOUNTER_TOKEN"].strip()
OFFSET = timedelta(hours=float(os.environ.get("REPORT_TZ_OFFSET", "5.5")))
OUT = os.environ.get("OUT", "report.md")
BASE = f"https://{CODE}.goatcounter.com/api/v0"

local_now = datetime.now(timezone.utc) + OFFSET
day = (local_now - timedelta(days=1)).date()


def window(d0, days=1):
    start = datetime(d0.year, d0.month, d0.day, tzinfo=timezone.utc) - OFFSET
    end = start + timedelta(days=days) - timedelta(seconds=1)
    f = lambda x: x.strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"start": f(start), "end": f(end)}


def get(path, **params):
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace")
        sys.exit(f"GoatCounter API error {e.code} for {BASE}{path} (code length {len(CODE)}): {body}")


def table(rows, head):
    if not rows:
        return "_None recorded._\n"
    out = "| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n"
    for r in rows:
        out += "| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |\n"
    return out


w1 = window(day)
w7 = window(day - timedelta(days=6), 7)
total = get("/stats/total", **w1)
week = get("/stats/total", **w7)
hits_all = get("/stats/hits", limit=100, **w1).get("hits", [])
pages = [h for h in hits_all if not h.get("event")][:10]
events = [h for h in hits_all if h.get("event")]
sections = {}
for page, title in [("toprefs", "Where visitors came from"), ("locations", "Countries"),
                    ("browsers", "Browsers"), ("systems", "Devices / systems"), ("sizes", "Screen sizes")]:
    try:
        sections[title] = get(f"/stats/{page}", limit=8, **w1).get("stats", [])
    except Exception as e:  # keep the report going if one panel fails
        print(f"warning: {page}: {e}", file=sys.stderr)
        sections[title] = []

# States / regions inside the top countries (for example Punjab, Himachal Pradesh, Delhi).
regions = []
for c in sections.get("Countries", [])[:3]:
    if not c.get("id"):
        continue
    try:
        for r in get(f"/stats/locations/{urllib.parse.quote(str(c['id']))}", limit=10, **w1).get("stats", []):
            regions.append((c.get("name", ""), r.get("name") or "(unknown)", r.get("count", 0)))
    except Exception as e:
        print(f"warning: regions {c.get('id')}: {e}", file=sys.stderr)


def ev(prefix):
    rows = [(h.get("title") or h.get("path", ""), h.get("count", 0)) for h in events if h.get("path", "").lstrip("/").startswith(prefix)]
    return sorted(rows, key=lambda r: -r[1])

visitors = total.get("total", 0)
week_total = week.get("total", 0)
md = [f"# Jamabandi.Legal visits for {day:%A, %d %B %Y}\n",
      f"**Visitors yesterday: {visitors}**  ",
      f"Last 7 days: {week_total} (daily average {week_total / 7:.1f})\n",
      "## Last 7 days\n",
      table([(s.get('day', ''), s.get('daily', 0)) for s in week.get("stats", [])], ["Day", "Visitors"]),
      "## Buying interest\n",
      "### Plots buyers asked about\n", table(ev("plot-enquire/"), ["Plot", "Visitors"]),
      "### WhatsApp enquiries sent (size and use)\n", table(ev("enquiry-sent/"), ["Enquiry", "Visitors"]),
      "### Sizes buyers looked for (size filter)\n", table(ev("size-filter/"), ["Filter", "Visitors"]),
      "### Sizes worked out in the calculator\n", table(ev("calculator/"), ["Size", "Visitors"]),
      "## Where visitors are from\n",
      "### States and regions\n", table(regions, ["Country", "State / region", "Visitors"]),
      "## Top pages\n",
      table([(h.get('path', ''), h.get('title', '') or '', h.get('count', 0)) for h in pages], ["Path", "Title", "Visitors"])]
for title, rows in sections.items():
    md += [f"## {title}\n", table([(r.get('name') or '(direct / unknown)', r.get('count', 0)) for r in rows], ["", "Visitors"])]
md.append(f"\n_Source: GoatCounter ({CODE}.goatcounter.com). Times are UTC{OFFSET.total_seconds() / 3600:+g}._\n")

open(OUT, "w").write("\n".join(md))
with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as g:
    g.write(f"day={day:%d %b %Y}\nvisitors={visitors}\n")
print("\n".join(md))
