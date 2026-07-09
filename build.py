#!/usr/bin/env python3
"""
Civic Transparency Kit — static site generator.

Reads a single city.config.json and renders a complete static website into
an output directory. No server required; deploy the output to Vercel,
GitHub Pages, Cloudflare Pages, or any static host.

Usage:
    python build.py --config examples/miami-ok/city.config.json --out site
    python build.py --config examples/miami-ok/city.config.json --out public --serve

Only dependency: Jinja2  (pip install jinja2)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
except ImportError:
    sys.exit("Jinja2 is required. Install it with:  pip install jinja2")

ROOT = Path(__file__).resolve().parent
TEMPLATES_DIR = ROOT / "templates"
ASSETS_DIR = ROOT / "assets"
DATA_DIR = ROOT / "data"


def load_json(path: Path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# Collected per-city data files. default_empty is used when a file is absent.
COLLECTED = {
    "meetings": ("meetings.json", []),
    "agenda_packets": ("agenda_packets.json", []),
    "budget": ("budget.json", {}),
    "news": ("news.json", []),
    "changes": ("changes.json", []),
    "search_index": ("search_index.json", []),
    "campaign_finance": ("campaign_finance.json", {}),
    "votes": ("votes.json", []),
    "link_report": ("link_report.json", {}),
    "requests": ("requests.json", []),
    "corrections": ("corrections.json", []),
}


def load_data_dir(config_dir: Path) -> dict:
    """Load collected data, preferring a deployment's own /data folder."""
    local_data = config_dir / "data"
    out = {}
    for key, (fname, default) in COLLECTED.items():
        for base in (local_data, DATA_DIR):
            fp = base / fname
            if fp.exists():
                try:
                    out[key] = load_json(fp)
                except Exception:  # noqa: BLE001
                    out[key] = default
                break
        else:
            out[key] = default
    return out


def compute_officials(officials: list, votes: list, finance: dict) -> list:
    """Attach factual, public-record scorecard numbers to each official."""
    fin_by_name = {o.get("name"): o for o in (finance.get("officials") or [])}
    enriched = []
    for o in officials:
        name = o.get("name", "")
        votes_recorded = 0
        for ev in votes:
            for v in ev.get("votes", []):
                if v.get("official") == name and v.get("vote") in ("yea", "nay", "abstain"):
                    votes_recorded += 1
        present = sum(
            1 for ev in votes for v in ev.get("votes", [])
            if v.get("official") == name and v.get("vote") != "absent"
        )
        total = sum(1 for ev in votes for v in ev.get("votes", []) if v.get("official") == name)
        fin = fin_by_name.get(name, {})
        enriched.append({
            **o,
            "votes_recorded": votes_recorded,
            "attendance": (f"{round(100*present/total)}%" if total else "—"),
            "total_raised_display": fin.get("total_raised_display", "—"),
            "top_donors": fin.get("top_donors", []),
        })
    return enriched


def business_days_after(date_str: str, days: int | None) -> str:
    """Best-effort due date = start + N business days (skip Sat/Sun)."""
    if not date_str or not days:
        return ""
    try:
        d = datetime.strptime(date_str[:10], "%Y-%m-%d")
    except ValueError:
        return ""
    added = 0
    while added < days:
        d += timedelta(days=1)
        if d.weekday() < 5:
            added += 1
    return d.strftime("%Y-%m-%d")


def compute_requests(requests: list, law: dict) -> list:
    """Compute due dates + status for the FOIA tracker."""
    today = datetime.now(timezone.utc).date()
    out = []
    for r in requests:
        due = business_days_after(r.get("filed", ""), law.get("deadline_days"))
        status = r.get("status", "open")
        overdue = False
        if status == "open" and due:
            try:
                overdue = datetime.strptime(due, "%Y-%m-%d").date() < today
            except ValueError:
                overdue = False
        out.append({**r, "due": due, "overdue": overdue})
    return out


def build_context(config: dict, config_dir: Path) -> dict:
    records_laws = load_json(DATA_DIR / "records_laws.json")
    foia_targets = load_json(DATA_DIR / "foia_targets.json")
    key = config.get("records_law", {}).get("state_statute_key", "US")
    law = records_laws.get(key, records_laws["US"])
    d = load_data_dir(config_dir)

    return {
        "config": config,
        "site": config.get("site", {}),
        "place": config.get("place", {}),
        "modules": config.get("modules", {}),
        "officials": compute_officials(config.get("officials", []), d["votes"], d["campaign_finance"]),
        "resources": config.get("resources", {}),
        "vendors": config.get("vendors", {}),
        "court_records": config.get("court_records", {}),
        "disclaimer": config.get("disclaimer", ""),
        "law": law,
        "foia_targets": foia_targets,
        "meetings": d["meetings"],
        "agenda_packets": d["agenda_packets"],
        "budget": d["budget"],
        "news": d["news"],
        "changes": d["changes"],
        "campaign_finance": d["campaign_finance"],
        "votes": d["votes"],
        "link_report": d["link_report"],
        "requests": compute_requests(d["requests"], law),
        "corrections": d["corrections"],
        "search_index": d["search_index"],
        "build_time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "year": datetime.now(timezone.utc).year,
    }


# template, output filename, module gate (None = always render)
PAGES = [
    ("index.html", "index.html", None),
    ("officials.html", "officials.html", "officials"),
    ("meetings.html", "meetings.html", "meetings"),
    ("budget.html", "budget.html", "budget"),
    ("vendors.html", "vendors.html", "budget"),
    ("finance.html", "finance.html", "finance"),
    ("foia.html", "foia.html", "foia"),
    ("tracker.html", "tracker.html", "tracker"),
    ("court-search.html", "court-search.html", "court_search"),
    ("alerts.html", "alerts.html", "alerts"),
    ("search.html", "search.html", "search"),
    ("corrections.html", "corrections.html", "corrections"),
    ("tips.html", "tips.html", "tips"),
]


def render_rss(ctx: dict, out_dir: Path) -> None:
    domain = ctx["site"].get("domain", "").rstrip("/")
    items = []
    for c in ctx["changes"][:50]:
        title = f"[{c.get('type','update')}] {c.get('title','')}"
        link = c.get("url") or domain
        items.append(
            "<item>"
            f"<title>{_xml(title)}</title>"
            f"<link>{_xml(link)}</link>"
            f"<description>{_xml(c.get('detail',''))}</description>"
            f"<pubDate>{c.get('date','')}</pubDate>"
            "</item>"
        )
    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        f"<title>{_xml(ctx['site'].get('name',''))} — updates</title>"
        f"<link>{domain}</link>"
        f"<description>Changes to public records for {_xml(ctx['place'].get('city',''))}</description>"
        + "".join(items)
        + "</channel></rss>\n"
    )
    (out_dir / "rss.xml").write_text(rss, encoding="utf-8")


def _xml(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def render_site(config: dict, config_dir: Path, out_dir: Path) -> list:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    ctx = build_context(config, config_dir)
    modules = ctx["modules"]

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if ASSETS_DIR.exists():
        shutil.copytree(ASSETS_DIR, out_dir / "assets")
    (out_dir / "assets").mkdir(exist_ok=True)

    # Config for client-side widgets (court search, FOIA generator).
    with open(out_dir / "assets" / "site-config.js", "w", encoding="utf-8") as fh:
        fh.write("window.SITE_CONFIG = " + json.dumps({
            "place": ctx["place"],
            "court_records": ctx["court_records"],
            "law": ctx["law"],
            "foia_targets": ctx["foia_targets"],
        }) + ";\n")

    # Larger client-side data sets go to their own files (kept out of the HTML).
    with open(out_dir / "assets" / "news.json", "w", encoding="utf-8") as fh:
        json.dump(ctx["news"], fh)
    with open(out_dir / "assets" / "search_index.json", "w", encoding="utf-8") as fh:
        json.dump(ctx["search_index"], fh)

    written = []
    for template_name, out_name, gate in PAGES:
        if gate is not None and not modules.get(gate, False):
            continue
        template = env.get_template(template_name)
        html = template.render(active_page=out_name, **ctx)
        (out_dir / out_name).write_text(html, encoding="utf-8")
        written.append(out_name)

    render_rss(ctx, out_dir)

    domain = ctx["site"].get("domain", "").rstrip("/")
    if domain:
        urls = "\n".join(f"  <url><loc>{domain}/{p}</loc></url>" for p in written)
        (out_dir / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}\n</urlset>\n",
            encoding="utf-8",
        )
    (out_dir / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description="Build a civic transparency site from a city config.")
    ap.add_argument("--config", required=True, help="Path to city.config.json")
    ap.add_argument("--out", default="site", help="Output directory (default: site)")
    ap.add_argument("--serve", action="store_true", help="Serve output on http://localhost:8000 after building")
    args = ap.parse_args()

    config_path = Path(args.config).resolve()
    if not config_path.exists():
        sys.exit(f"Config not found: {config_path}")
    config = load_json(config_path)
    out_dir = Path(args.out).resolve()

    written = render_site(config, config_path.parent, out_dir)
    print(f"Built {len(written)} page(s) into {out_dir}")
    for p in written:
        print(f"  - {p}")

    if args.serve:
        import http.server
        import socketserver

        os.chdir(out_dir)
        port = 8000
        print(f"\nServing at http://localhost:{port}  (Ctrl+C to stop)")
        with socketserver.TCPServer(("", port), http.server.SimpleHTTPRequestHandler) as httpd:
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
