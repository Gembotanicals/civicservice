"""Ingest a check register / expenditure export and flag items for review.

Input: a CSV of transactions (the format most cities can export or that you
build from their published check register / warrant list). Expected columns
(case-insensitive, extras ignored):
    date, payee, description, amount, category, source_url

Output: data/budget.json consumed by the budget page. Includes totals,
spending-by-category, and a list of FLAGGED transactions.

Flags are neutral review leads, not accusations. A flag means "a human should
look," and the vast majority of flagged items are routine.

Rules (all tunable with flags below):
    --large N       amount >= N                      -> "large"
    round numbers   amount is an exact multiple of 1000 and >= --round-min
    just-under      amount within --threshold-gap of a common approval
                    threshold (25000/50000) but under it -> "just-under-threshold"
    keyword hits    description matches watch words   -> "keyword:<word>"

Run:
    python pipelines/ingest_budget.py <config> transactions.csv
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from common import data_dir_for, load_config, write_json

WATCH_WORDS = ["consult", "legal", "settlement", "travel", "no-bid", "sole source",
               "emergency", "amendment", "transfer", "reimburse", "credit card", "p-card"]
THRESHOLDS = [25000, 50000, 100000]


def money(v: str) -> float:
    v = (v or "").replace("$", "").replace(",", "").strip()
    try:
        return float(v)
    except ValueError:
        return 0.0


def fmt(v: float) -> str:
    return "${:,.2f}".format(v)


def flags_for(amount: float, description: str, args) -> list[str]:
    f = []
    if amount >= args.large:
        f.append("large")
    if amount >= args.round_min and amount % 1000 == 0:
        f.append("round-number")
    for t in THRESHOLDS:
        if t - args.threshold_gap <= amount < t:
            f.append(f"just-under-{t}")
    d = (description or "").lower()
    for w in WATCH_WORDS:
        if w in d:
            f.append(f"keyword:{w}")
    return f


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("csv", help="Transactions CSV")
    ap.add_argument("--large", type=float, default=25000, help="Flag amounts >= this")
    ap.add_argument("--round-min", type=float, default=5000, help="Only flag round numbers at/above this")
    ap.add_argument("--threshold-gap", type=float, default=500, help="'just under' window below a threshold")
    args = ap.parse_args()

    load_config(args.config)  # validate it parses
    rows = list(csv.DictReader(open(args.csv, newline="", encoding="utf-8-sig")))
    # normalize keys to lowercase
    rows = [{(k or "").lower().strip(): v for k, v in r.items()} for r in rows]

    total = 0.0
    by_category: dict[str, float] = {}
    flagged = []
    for r in rows:
        amt = money(r.get("amount", ""))
        total += amt
        cat = (r.get("category") or "Uncategorized").strip()
        by_category[cat] = round(by_category.get(cat, 0.0) + amt, 2)
        fl = flags_for(amt, (r.get("description") or "") + " " + (r.get("payee") or ""), args)
        if fl:
            flagged.append({
                "date": r.get("date", ""),
                "payee": r.get("payee") or r.get("description") or "(unspecified)",
                "amount": amt,
                "amount_display": fmt(amt),
                "flags": fl,
                "source_url": r.get("source_url", ""),
            })

    flagged.sort(key=lambda x: x["amount"], reverse=True)
    budget = {
        "totals": {
            "Total transactions": str(len(rows)),
            "Total spending": fmt(total),
            "Flagged for review": str(len(flagged)),
        },
        "by_category": {k: v for k, v in sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)},
        "flagged": flagged,
    }
    write_json(data_dir_for(args.config) / "budget.json", budget)
    print(f"  {len(rows)} rows, {fmt(total)} total, {len(flagged)} flagged")


if __name__ == "__main__":
    main()
