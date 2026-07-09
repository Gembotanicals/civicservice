"""Snapshot the deployment's collected data and surface what changed.

Reads whatever the other pipelines have produced (meetings, agenda packets,
flagged budget transactions), builds a stable "signature" for every item, and
diffs that against the previous run's snapshot. Anything new becomes a change
event so the site can render a "what changed" feed / RSS.

The snapshot lives at data/.changes_snapshot.json (a plain set of signatures).
On the very first run everything looks "new," so we seed the snapshot without
emitting a flood of events unless there is nothing to compare against yet.

Run:
    python pipelines/detect_changes.py examples/miami-ok/city.config.json

Writes data/changes.json (newest first). Never crashes on missing inputs.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from common import data_dir_for, require_config_arg, write_json

SNAPSHOT_NAME = ".changes_snapshot.json"


def load_list(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"  could not read {path.name}: {exc}")
        return []
    return data if isinstance(data, list) else []


def load_obj(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"  could not read {path.name}: {exc}")
        return {}
    return data if isinstance(data, dict) else {}


def today() -> str:
    return date.today().isoformat()


def build_events(ddir: Path) -> list[dict]:
    """Return one change-candidate per collected item, each with a signature."""
    events = []

    for mt in load_list(ddir / "meetings.json"):
        d = (mt.get("date") or "").strip()
        title = (mt.get("title") or "Meeting").strip()
        sig = f"meeting|{d}|{title}"
        events.append({
            "sig": sig,
            "date": d or today(),
            "type": "meeting",
            "title": title,
            "detail": f"Meeting archived{(' for ' + d) if d else ''}.",
            "url": mt.get("source_url") or mt.get("video_url") or "",
        })

    for pk in load_list(ddir / "agenda_packets.json"):
        slug = (pk.get("slug") or "").strip()
        title = (pk.get("title") or slug or "Agenda packet").strip()
        d = (pk.get("date") or "").strip()
        sig = f"agenda_packet|{slug or title}"
        events.append({
            "sig": sig,
            "date": d or today(),
            "type": "agenda_packet",
            "title": title,
            "detail": f"Agenda packet posted ({pk.get('pages', '?')} pages, "
                      f"{pk.get('money_refs', 0)} money references).",
            "url": pk.get("source_url") or "",
        })

    budget = load_obj(ddir / "budget.json")
    for tx in budget.get("flagged", []) if isinstance(budget, dict) else []:
        payee = (tx.get("payee") or "(unspecified)").strip()
        amt = tx.get("amount", 0)
        d = (tx.get("date") or "").strip()
        sig = f"budget_flag|{payee}|{amt}|{d}"
        flags = ", ".join(tx.get("flags", []) or []) or "flagged"
        events.append({
            "sig": sig,
            "date": d or today(),
            "type": "budget_flag",
            "title": f"{payee} — {tx.get('amount_display') or amt}",
            "detail": f"Transaction flagged for review ({flags}).",
            "url": tx.get("source_url") or "",
        })

    return events


def main() -> None:
    cfg_path = require_config_arg()
    ddir = data_dir_for(cfg_path)
    snap_path = ddir / SNAPSHOT_NAME

    events = build_events(ddir)
    current_sigs = {e["sig"] for e in events}

    first_run = not snap_path.exists()
    previous_sigs: set[str] = set()
    if not first_run:
        try:
            previous_sigs = set(json.loads(snap_path.read_text(encoding="utf-8")))
        except Exception as exc:  # noqa: BLE001
            print(f"  snapshot unreadable, treating as first run: {exc}")
            first_run = True

    if first_run:
        # Seed the snapshot; don't emit a flood of "new" events on first run.
        new_events: list[dict] = []
        print("  first run: seeding snapshot (no change events emitted)")
    else:
        new_sigs = current_sigs - previous_sigs
        new_events = [e for e in events if e["sig"] in new_sigs]

    # Keep any previously-recorded change events so the feed is cumulative.
    existing_changes = load_list(ddir / "changes.json")
    existing_keys = {(c.get("type"), c.get("title"), c.get("date")) for c in existing_changes}

    out = list(existing_changes)
    for e in new_events:
        key = (e["type"], e["title"], e["date"])
        if key in existing_keys:
            continue
        existing_keys.add(key)
        out.append({
            "date": e["date"],
            "type": e["type"],
            "title": e["title"],
            "detail": e["detail"],
            "url": e["url"],
        })

    out.sort(key=lambda c: c.get("date", ""), reverse=True)
    write_json(ddir / "changes.json", out)

    # Save the new snapshot (sorted for stable diffs).
    snap_path.write_text(json.dumps(sorted(current_sigs), indent=2), encoding="utf-8")

    print(f"  {len(new_events)} new change event(s) this run, "
          f"{len(out)} total in feed, {len(current_sigs)} items tracked")


if __name__ == "__main__":
    main()
