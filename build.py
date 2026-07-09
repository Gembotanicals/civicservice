#!/usr/bin/env python3
"""
Civic Transparency Kit — static site generator.

Reads a single city.config.json and renders a complete static website into
an output directory. No server required; deploy the output to GitHub Pages,
Cloudflare Pages, Netlify, or any static host.

Usage:
    python build.py --config examples/miami-ok/city.config.json --out site
    python build.py --config path/to/city.config.json --out dist --serve

Only dependency: Jinja2  (pip install jinja2)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
except ImportError:
    sys.exit("Jinja2 is required. Install it with:  pip install jinja2")

ROOT = Path(__file__).resolve().parent
TEMPLATES_DIR = ROOT / "templates"
ASSETS_DIR = ROOT / "assets"
DATA_DIR = ROOT / "data"


def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_data_dir(config_dir: Path) -> dict:
    """Load any per-city collected data (meetings.json, budget.json, ...).

    Looks first next to the config file (a deployment's own /data folder),
    then falls back to the repo's /data for shared reference data.
    """
    data = {}
    candidates = {
        "meetings": "meetings.json",
        "agenda_packets": "agenda_packets.json",
        "budget": "budget.json",
        "news": "news.json",
    }
    local_data = config_dir / "data"
    for key, fname in candidates.items():
        for base in (local_data, DATA_DIR):
            fp = base / fname
            if fp.exists():
                data[key] = load_json(fp)
                break
        else:
            data[key] = [] if key != "budget" else {}
    return data


def build_context(config: dict, config_dir: Path) -> dict:
    records_laws = load_json(DATA_DIR / "records_laws.json")
    foia_targets = load_json(DATA_DIR / "foia_targets.json")
    key = config.get("records_law", {}).get("state_statute_key", "US")
    law = records_laws.get(key, records_laws["US"])
    collected = load_data_dir(config_dir)

    return {
        "config": config,
        "site": config.get("site", {}),
        "place": config.get("place", {}),
        "modules": config.get("modules", {}),
        "officials": config.get("officials", []),
        "resources": config.get("resources", {}),
        "vendors": config.get("vendors", {}),
        "court_records": config.get("court_records", {}),
        "disclaimer": config.get("disclaimer", ""),
        "law": law,
        "foia_targets": foia_targets,
        "meetings": collected.get("meetings", []),
        "agenda_packets": collected.get("agenda_packets", []),
        "budget": collected.get("budget", {}),
        "news": collected.get("news", []),
        "build_time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "year": datetime.now(timezone.utc).year,
    }


# Which templates map to which output file, and the module flag that gates them.
PAGES = [
    ("index.html", "index.html", None),
    ("officials.html", "officials.html", "officials"),
    ("meetings.html", "meetings.html", "meetings"),
    ("budget.html", "budget.html", "budget"),
    ("foia.html", "foia.html", "foia"),
    ("court-search.html", "court-search.html", "court_search"),
]


def render_site(config: dict, config_dir: Path, out_dir: Path) -> list[str]:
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

    # Copy static assets.
    if ASSETS_DIR.exists():
        shutil.copytree(ASSETS_DIR, out_dir / "assets")

    # Emit config as JS so client-side widgets (court search, FOIA) can read it.
    (out_dir / "assets").mkdir(exist_ok=True)
    with open(out_dir / "assets" / "site-config.js", "w", encoding="utf-8") as fh:
        fh.write("window.SITE_CONFIG = " + json.dumps({
            "place": ctx["place"],
            "court_records": ctx["court_records"],
            "law": ctx["law"],
            "foia_targets": ctx["foia_targets"],
        }) + ";\n")

    # News data consumed client-side by assets/js/app.js.
    with open(out_dir / "assets" / "news.json", "w", encoding="utf-8") as fh:
        json.dump(ctx["news"], fh)

    written = []
    for template_name, out_name, gate in PAGES:
        if gate is not None and not modules.get(gate, False):
            continue
        template = env.get_template(template_name)
        html = template.render(active_page=out_name, **ctx)
        (out_dir / out_name).write_text(html, encoding="utf-8")
        written.append(out_name)

    # robots + a minimal sitemap.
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
    ap.add_argument("--serve", action="store_true", help="Serve the output on http://localhost:8000 after building")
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
