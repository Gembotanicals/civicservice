"""Aggregate third-party coverage (YouTube RSS) filtered to the locality.

This is aggregation only: it collects titles and links to other people's
content and filters them for local relevance. It never restates claims as
fact and never authors coverage.

Run:
    python pipelines/collect_news.py examples/miami-ok/city.config.json

Writes data/news.json next to the config.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

from common import data_dir_for, fetch, load_config, require_config_arg, write_json


def parse_feed(url: str, source_label: str) -> list[dict]:
    try:
        xml = fetch(url)
    except Exception as exc:  # noqa: BLE001
        print(f"  feed unreachable ({url}): {exc}")
        return []
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return []
    items = []
    for entry in root.findall("a:entry", ns):
        vid = entry.findtext("yt:videoId", default="", namespaces=ns)
        items.append({
            "title": entry.findtext("a:title", default="", namespaces=ns),
            "url": f"https://www.youtube.com/watch?v={vid}" if vid else "",
            "date": (entry.findtext("a:published", default="", namespaces=ns) or "")[:10],
            "source": source_label,
        })
    return items


def main() -> None:
    cfg_path = require_config_arg()
    cfg = load_config(cfg_path)
    nf = cfg.get("news_feed") or {}
    feeds = nf.get("youtube_rss") or []
    keywords = [k.lower() for k in (nf.get("keyword_filter") or [])]

    collected = []
    for feed in feeds:
        url = feed if isinstance(feed, str) else feed.get("url", "")
        label = feed.get("label", "YouTube") if isinstance(feed, dict) else "YouTube"
        collected += parse_feed(url, label)

    if keywords:
        collected = [it for it in collected if any(k in (it["title"] or "").lower() for k in keywords)]

    collected.sort(key=lambda x: x.get("date", ""), reverse=True)
    write_json(data_dir_for(cfg_path) / "news.json", collected)


if __name__ == "__main__":
    main()
