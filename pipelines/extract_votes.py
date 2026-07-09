"""Best-effort extraction of roll-call votes, plus a manual overrides file.

Two sources are merged, manual first:
  1. data/votes_manual.json  — hand-curated votes (same schema as the output).
     Always trusted; use this for anything important.
  2. Heuristic scan of data/text/*.txt and data/transcripts/*.txt for obvious
     roll-call patterns (AYES:/NAYS: tallies, "Motion by X, seconded by Y",
     "Councilmember NAME - Yea/Nay/Absent").

The heuristic is deliberately conservative. We never fabricate a vote: when the
result or the individual votes are unclear we record result "unknown" with an
empty votes list rather than guessing.

Run:
    python pipelines/extract_votes.py examples/miami-ok/city.config.json

Writes data/votes.json. Never crashes on missing inputs.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from common import data_dir_for, require_config_arg, write_json

DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b|\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b")
AYES_RE = re.compile(r"\bAYES?\b\s*[:\-]?\s*(.+)", re.IGNORECASE)
NAYS_RE = re.compile(r"\bNAYS?\b\s*[:\-]?\s*(.+)", re.IGNORECASE)
ABSENT_RE = re.compile(r"\bABSENT\b\s*[:\-]?\s*(.+)", re.IGNORECASE)
MOTION_RE = re.compile(r"motion\s+by\s+([A-Z][A-Za-z.\-']+(?:\s+[A-Z][A-Za-z.\-']+)?)"
                       r"(?:,?\s+seconded?\s+by\s+([A-Z][A-Za-z.\-']+(?:\s+[A-Z][A-Za-z.\-']+)?))?",
                       re.IGNORECASE)
# "Councilmember Smith - Yea"  /  "Smith: Nay"
MEMBER_VOTE_RE = re.compile(
    r"(?:councilmember|council member|member|mayor|commissioner)?\s*"
    r"([A-Z][A-Za-z.\-']+(?:\s+[A-Z][A-Za-z.\-']+)?)\s*[:\-]\s*"
    r"(yea|aye|nay|no|absent|abstain(?:ed)?)\b",
    re.IGNORECASE,
)

VOTE_NORMAL = {
    "yea": "yea", "aye": "yea",
    "nay": "nay", "no": "nay",
    "absent": "absent",
    "abstain": "abstain", "abstained": "abstain",
}


def load_list(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"  could not read {path.name}: {exc}")
        return []
    return data if isinstance(data, list) else []


def split_names(blob: str) -> list[str]:
    """Split a tally line like 'Smith, Jones and Lee' into names."""
    blob = re.split(r"\bNAYS?\b|\bABSENT\b|\bABSTAIN", blob, flags=re.IGNORECASE)[0]
    blob = blob.strip().rstrip(".")
    # numeric-only tallies ("AYES: 5") carry no names — skip them.
    if re.fullmatch(r"[\d\s]+", blob or ""):
        return []
    parts = re.split(r",|\band\b|;|/", blob, flags=re.IGNORECASE)
    names = [p.strip(" .").strip() for p in parts if p.strip(" .").strip()]
    # keep only plausible name-ish tokens, drop stray words
    return [n for n in names if re.match(r"^[A-Z][A-Za-z.\-' ]{1,40}$", n)]


def scan_text(text: str, source_url: str) -> list[dict]:
    """Very conservative pass over a single transcript."""
    events: list[dict] = []
    lines = text.splitlines()
    n = len(lines)

    # Track a rough "current date" from any date token seen so far.
    current_date = ""

    for i, line in enumerate(lines):
        dm = DATE_RE.search(line)
        if dm:
            current_date = dm.group(1) or dm.group(2) or current_date

        motion = MOTION_RE.search(line)
        ayes = AYES_RE.search(line)
        # Only treat a line as a vote anchor if it clearly carries a tally
        # or an explicit motion.
        if not (motion or ayes):
            continue

        # Look at a small window around the anchor for the surrounding context.
        window = " ".join(lines[max(0, i - 2): min(n, i + 4)])

        votes: list[dict] = []
        seen_names: set[str] = set()

        for m in MEMBER_VOTE_RE.finditer(window):
            name = m.group(1).strip()
            v = VOTE_NORMAL.get(m.group(2).lower())
            key = name.lower()
            if v and key not in seen_names:
                seen_names.add(key)
                votes.append({"official": name, "vote": v})

        # Fall back to AYES:/NAYS:/ABSENT: name lists if no per-member lines.
        if not votes:
            for rx, vote in ((AYES_RE, "yea"), (NAYS_RE, "nay"), (ABSENT_RE, "absent")):
                mm = rx.search(window)
                if mm:
                    for name in split_names(mm.group(1)):
                        if name.lower() not in seen_names:
                            seen_names.add(name.lower())
                            votes.append({"official": name, "vote": vote})

        # Decide result conservatively.
        yeas = sum(1 for v in votes if v["vote"] == "yea")
        nays = sum(1 for v in votes if v["vote"] == "nay")
        if votes and yeas > nays:
            result = "passed"
        elif votes and nays >= yeas and nays > 0:
            result = "failed"
        else:
            result = "unknown"

        item = "Motion"
        if motion:
            who = motion.group(1)
            item = f"Motion by {who}" if who else "Motion"

        events.append({
            "date": current_date if re.match(r"\d{4}-\d{2}-\d{2}", current_date or "") else "",
            "item": item,
            "result": result,
            "votes": votes,
            "source_url": source_url,
        })

    return events


def main() -> None:
    cfg_path = require_config_arg()
    ddir = data_dir_for(cfg_path)

    events: list[dict] = []

    # 1. Manual overrides come first and are trusted verbatim.
    manual = load_list(ddir / "votes_manual.json")
    if manual:
        print(f"  loaded {len(manual)} manual vote event(s) from votes_manual.json")
        events.extend(manual)

    # 2. Heuristic scan of any available text.
    for sub in ("text", "transcripts"):
        d = ddir / sub
        if not d.is_dir():
            continue
        for txt in sorted(d.glob("*.txt")):
            try:
                content = txt.read_text(encoding="utf-8", errors="ignore")
            except Exception as exc:  # noqa: BLE001
                print(f"  could not read {txt.name}: {exc}")
                continue
            found = scan_text(content, source_url=f"{sub}/{txt.name}")
            if found:
                print(f"  {txt.name}: {len(found)} candidate vote event(s)")
            events.extend(found)

    write_json(ddir / "votes.json", events)
    print(f"  {len(events)} vote event(s) total "
          f"({len(manual)} manual, {len(events) - len(manual)} heuristic)")


if __name__ == "__main__":
    main()
