"""Ingest a campaign-contributions CSV and summarize per official.

Input: a CSV of public campaign-finance filings. Expected columns
(case-insensitive, extras ignored):
    recipient, donor, amount, date, employer

Rows are grouped by recipient (the official / candidate). For each official we
report total raised, contribution count, and the top donors by amount.

Everything here is a factual restatement of what public filings report; it
makes no claims about intent. Money is parsed the same way as ingest_budget.py.

Run:
    python pipelines/ingest_campaign_finance.py <config> contributions.csv

Writes data/campaign_finance.json. Never crashes on missing/empty input.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from common import data_dir_for, load_config, write_json

NOTE = ("Imported from public campaign-finance filings. Figures are a factual "
        "restatement of amounts reported to the relevant elections authority "
        "and are sourced to those filings; they imply nothing about intent.")


def money(v: str) -> float:
    v = (v or "").replace("$", "").replace(",", "").strip()
    try:
        return float(v)
    except ValueError:
        return 0.0


def fmt(v: float) -> str:
    return "${:,.2f}".format(v)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("csv", help="Campaign-contributions CSV")
    args = ap.parse_args()

    load_config(args.config)  # validate it parses
    ddir = data_dir_for(args.config)
    out_path = ddir / "campaign_finance.json"

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"CSV not found: {csv_path}. Writing empty campaign_finance.json.")
        write_json(out_path, {"officials": [], "note": NOTE})
        return

    try:
        raw = list(csv.DictReader(open(csv_path, newline="", encoding="utf-8-sig")))
    except Exception as exc:  # noqa: BLE001
        print(f"could not read CSV: {exc}. Writing empty campaign_finance.json.")
        write_json(out_path, {"officials": [], "note": NOTE})
        return

    rows = [{(k or "").lower().strip(): v for k, v in r.items()} for r in raw]

    # Group by recipient -> {"total": float, "count": int, "donors": {donor: amount}}
    officials: dict[str, dict] = {}
    for r in rows:
        recipient = (r.get("recipient") or "").strip()
        if not recipient:
            continue
        amt = money(r.get("amount", ""))
        donor = (r.get("donor") or "(unnamed)").strip() or "(unnamed)"
        rec = officials.setdefault(recipient, {"total": 0.0, "count": 0, "donors": {}})
        rec["total"] = round(rec["total"] + amt, 2)
        rec["count"] += 1
        rec["donors"][donor] = round(rec["donors"].get(donor, 0.0) + amt, 2)

    result = []
    for name, rec in officials.items():
        top = sorted(rec["donors"].items(), key=lambda kv: kv[1], reverse=True)[:10]
        result.append({
            "name": name,
            "total_raised": rec["total"],
            "total_raised_display": fmt(rec["total"]),
            "contribution_count": rec["count"],
            "top_donors": [
                {"donor": d, "amount": a, "amount_display": fmt(a)} for d, a in top
            ],
        })

    result.sort(key=lambda o: o["total_raised"], reverse=True)
    write_json(out_path, {"officials": result, "note": NOTE})
    print(f"  {len(rows)} contribution rows across {len(result)} official(s)")


if __name__ == "__main__":
    main()
