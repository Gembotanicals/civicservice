"""Verify that primary-source links are still alive (CI source-link checker).

Collects URLs from the collected data (meetings, agenda packets, budget flags,
and any url/source_url fields across data/*.json) plus the resources links in
examples/*/city.config.json, then requests each one and reports which are dead.

Network sandboxes may block outbound requests; that is treated gracefully — a
blocked request is reported as an error string, not a crash.

Run:
    python pipelines/check_links.py examples/miami-ok/city.config.json
    python pipelines/check_links.py <config> --fail-on-broken   # for CI

Writes data/link_report.json. Exits nonzero with --fail-on-broken if any URL
is broken.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from common import USER_AGENT, data_dir_for, load_config, write_json

TIMEOUT = 15


def _add(urls: dict[str, str], url, source: str) -> None:
    if isinstance(url, str):
        u = url.strip()
        if u.startswith("http://") or u.startswith("https://"):
            urls.setdefault(u, source)


def _walk(obj, source: str, urls: dict[str, str]) -> None:
    """Recursively harvest any string that looks like a URL."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str):
                _add(urls, v, f"{source}:{k}")
            else:
                _walk(v, source, urls)
    elif isinstance(obj, list):
        for it in obj:
            _walk(it, source, urls)
    elif isinstance(obj, str):
        _add(urls, obj, source)


def collect_urls(cfg_path: str, ddir: Path) -> dict[str, str]:
    urls: dict[str, str] = {}

    # 1. Everything in this deployment's data/*.json
    for jf in sorted(ddir.glob("*.json")):
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        _walk(data, jf.name, urls)

    # 2. Resources links from every example config (config-level links).
    try:
        cfg = load_config(cfg_path)
        res = (cfg.get("resources") or {})
        for link in res.get("links", []) or []:
            _add(urls, link.get("url"), "config:resources.links")
        for util in res.get("utilities", []) or []:
            _add(urls, util.get("url"), "config:resources.utilities")
        _add(urls, (cfg.get("place") or {}).get("gov_website"), "config:place.gov_website")
    except Exception as exc:  # noqa: BLE001
        print(f"  could not read config for links: {exc}")

    # Also sweep sibling example configs if present.
    examples_dir = Path(cfg_path).resolve().parent.parent
    if examples_dir.name == "examples":
        for cfgf in examples_dir.glob("*/city.config.json"):
            try:
                other = json.loads(cfgf.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            for link in ((other.get("resources") or {}).get("links") or []):
                _add(urls, link.get("url"), f"config:{cfgf.parent.name}")

    return urls


def check(url: str) -> str:
    """Return 'ok' or a status/error string. Tries HEAD then GET."""
    for method in ("HEAD", "GET"):
        try:
            req = Request(url, method=method, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=TIMEOUT) as resp:
                code = getattr(resp, "status", None) or resp.getcode()
                if 200 <= code < 400:
                    return "ok"
                return str(code)
        except Exception as exc:  # noqa: BLE001
            # HEAD is often disallowed (405); fall through to GET before failing.
            if method == "HEAD":
                continue
            status = getattr(exc, "code", None)
            return str(status) if status else f"error: {exc}"
    return "error: unknown"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--fail-on-broken", action="store_true",
                    help="Exit nonzero if any link is broken (for CI)")
    args = ap.parse_args()

    ddir = data_dir_for(args.config)
    urls = collect_urls(args.config, ddir)

    broken = []
    ok = 0
    for url, source in urls.items():
        status = check(url)
        if status == "ok":
            ok += 1
        else:
            broken.append({"url": url, "status": status, "source": source})
            print(f"  BROKEN [{status}] {url}  ({source})")

    report = {
        "checked": len(urls),
        "ok": ok,
        "broken": broken,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    write_json(ddir / "link_report.json", report)
    print(f"  checked {len(urls)} link(s): {ok} ok, {len(broken)} broken")

    if args.fail_on_broken and broken:
        sys.exit(f"{len(broken)} broken link(s) found")


if __name__ == "__main__":
    main()
