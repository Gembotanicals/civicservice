"""Build a client-side full-text search index over collected text.

Gathers plain-text transcripts the other pipelines produced:
  - data/text/*.txt         (agenda-packet transcripts)
  - data/transcripts/*.txt  (meeting transcripts)
plus the titles/metadata from meetings.json and agenda_packets.json, and
emits one flat JSON array the site's client-side search can load and scan.

Each document's text is capped (~20000 chars) so the shipped index stays
a reasonable size for the browser.

Run:
    python pipelines/build_search_index.py examples/miami-ok/city.config.json

Writes data/search_index.json. Never crashes on missing inputs.
"""
from __future__ import annotations

import json
from pathlib import Path

from common import data_dir_for, require_config_arg, write_json

MAX_CHARS = 20000


def load_list(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"  could not read {path.name}: {exc}")
        return []
    return data if isinstance(data, list) else []


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")[:MAX_CHARS]
    except Exception as exc:  # noqa: BLE001
        print(f"  could not read {path.name}: {exc}")
        return ""


def main() -> None:
    cfg_path = require_config_arg()
    ddir = data_dir_for(cfg_path)

    # Map transcript files -> their owning metadata (title/date/url) when we can.
    packets = load_list(ddir / "agenda_packets.json")
    meetings = load_list(ddir / "meetings.json")

    # Index by transcript filename so a .txt on disk can inherit metadata.
    packet_by_file = {(p.get("transcript_file") or "").split("/")[-1]: p for p in packets}
    meeting_by_file = {(m.get("transcript_file") or "").split("/")[-1]: m for m in meetings}

    docs: list[dict] = []
    used_packet_files: set[str] = set()
    used_meeting_files: set[str] = set()

    # Agenda-packet transcripts in data/text/
    text_dir = ddir / "text"
    if text_dir.is_dir():
        for txt in sorted(text_dir.glob("*.txt")):
            meta = packet_by_file.get(txt.name, {})
            used_packet_files.add(txt.name)
            docs.append({
                "title": meta.get("title") or txt.stem,
                "date": meta.get("date") or "",
                "url": meta.get("source_url") or "",
                "type": "agenda_packet",
                "text": read_text_file(txt),
            })

    # Meeting transcripts in data/transcripts/
    tr_dir = ddir / "transcripts"
    if tr_dir.is_dir():
        for txt in sorted(tr_dir.glob("*.txt")):
            meta = meeting_by_file.get(txt.name, {})
            used_meeting_files.add(txt.name)
            docs.append({
                "title": meta.get("title") or txt.stem,
                "date": meta.get("date") or "",
                "url": meta.get("source_url") or meta.get("video_url") or "",
                "type": "meeting",
                "text": read_text_file(txt),
            })

    # Include title-only entries for items that have no transcript on disk yet,
    # so search still surfaces them by title/date.
    for p in packets:
        fname = (p.get("transcript_file") or "").split("/")[-1]
        if fname and fname in used_packet_files:
            continue
        docs.append({
            "title": p.get("title") or p.get("slug") or "Agenda packet",
            "date": p.get("date") or "",
            "url": p.get("source_url") or "",
            "type": "agenda_packet",
            "text": p.get("title") or "",
        })

    for m in meetings:
        fname = (m.get("transcript_file") or "").split("/")[-1]
        if fname and fname in used_meeting_files:
            continue
        docs.append({
            "title": m.get("title") or "Meeting",
            "date": m.get("date") or "",
            "url": m.get("source_url") or m.get("video_url") or "",
            "type": "meeting",
            "text": m.get("title") or "",
        })

    out_path = ddir / "search_index.json"
    write_json(out_path, docs)

    approx = len(json.dumps(docs, ensure_ascii=False).encode("utf-8"))
    print(f"  indexed {len(docs)} document(s), approx index size {approx / 1024:.1f} KB")


if __name__ == "__main__":
    main()
