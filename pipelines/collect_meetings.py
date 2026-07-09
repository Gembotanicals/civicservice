"""Collect the public meeting archive for a city.

Supports the three most common municipal video/agenda vendors:
  - granicus   (miamiok.granicus.com/ViewPublisher.php?view_id=N)
  - legistar   (<client>.legistar.com  web API)
  - youtube    (a public channel RSS feed)

Run:
    python pipelines/collect_meetings.py examples/miami-ok/city.config.json

Writes data/meetings.json next to the config. Falls back gracefully if a
vendor endpoint is unreachable so a build never breaks.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET

from common import (
    data_dir_for,
    fetch,
    load_config,
    require_config_arg,
    write_json,
)


def from_granicus(sub: str, view_id: int) -> list[dict]:
    """Scrape the public ViewPublisher listing page for clip links."""
    url = f"https://{sub}.granicus.com/ViewPublisher.php?view_id={view_id}"
    try:
        html = fetch(url).decode("utf-8", "ignore")
    except Exception as exc:  # noqa: BLE001
        print(f"  granicus unreachable: {exc}")
        return []
    meetings = []
    # Clip player links look like MediaPlayer.php?view_id=1&clip_id=675
    for m in re.finditer(r'clip_id=(\d+)[^>]*>([^<]{3,120})', html):
        clip_id, label = m.group(1), m.group(2).strip()
        meetings.append({
            "title": re.sub(r"\s+", " ", label),
            "date": "",
            "video_url": f"https://{sub}.granicus.com/MediaPlayer.php?view_id={view_id}&clip_id={clip_id}",
            "source_url": f"https://{sub}.granicus.com/MediaPlayer.php?view_id={view_id}&clip_id={clip_id}",
            "transcript_url": "",
            "clip_id": clip_id,
        })
    # de-dup by clip_id, newest first (granicus lists newest at top)
    seen, out = set(), []
    for mt in meetings:
        if mt["clip_id"] in seen:
            continue
        seen.add(mt["clip_id"])
        out.append(mt)
    return out


def from_legistar(client: str) -> list[dict]:
    """Use the public Legistar web API (no key required for public events)."""
    url = f"https://webapi.legistar.com/v1/{client}/events?$top=100&$orderby=EventDate desc"
    try:
        data = json.loads(fetch(url).decode("utf-8", "ignore"))
    except Exception as exc:  # noqa: BLE001
        print(f"  legistar unreachable: {exc}")
        return []
    out = []
    for e in data:
        out.append({
            "title": e.get("EventBodyName", "Meeting"),
            "date": (e.get("EventDate") or "")[:10],
            "video_url": e.get("EventInSiteURL", ""),
            "source_url": e.get("EventAgendaFile") or e.get("EventInSiteURL", ""),
            "transcript_url": "",
        })
    return out


def from_youtube(channel_id: str) -> list[dict]:
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    try:
        xml = fetch(url)
    except Exception as exc:  # noqa: BLE001
        print(f"  youtube unreachable: {exc}")
        return []
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(xml)
    out = []
    for entry in root.findall("a:entry", ns):
        vid = entry.findtext("yt:videoId", default="", namespaces=ns)
        out.append({
            "title": entry.findtext("a:title", default="", namespaces=ns),
            "date": (entry.findtext("a:published", default="", namespaces=ns) or "")[:10],
            "video_url": f"https://www.youtube.com/watch?v={vid}",
            "source_url": f"https://www.youtube.com/watch?v={vid}",
            "transcript_url": "",
        })
    return out


def main() -> None:
    cfg_path = require_config_arg()
    cfg = load_config(cfg_path)
    video = (cfg.get("vendors") or {}).get("video") or {}
    platform = video.get("platform", "none")

    if platform == "granicus":
        meetings = from_granicus(video.get("granicus_subdomain", ""), video.get("granicus_view_id", 1))
    elif platform == "legistar":
        meetings = from_legistar(video.get("legistar_client", ""))
    elif platform == "youtube":
        meetings = from_youtube(video.get("youtube_channel_id", ""))
    else:
        print(f"  no video vendor configured (platform={platform}); nothing to collect")
        meetings = []

    write_json(data_dir_for(cfg_path) / "meetings.json", meetings)


if __name__ == "__main__":
    main()
