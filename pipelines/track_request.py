"""Log and update public-records requests for the tracker/scoreboard.

Requests live in data/requests.json. The site build computes each request's
statutory due date and overdue status from the state records law, so you only
record the facts here.

Add a request:
    python pipelines/track_request.py <config> add \
        --id req-2026-001 --agency "City Clerk" \
        --summary "All check registers, FY2026" --filed 2026-07-01

Update one (e.g. when the agency responds):
    python pipelines/track_request.py <config> update \
        --id req-2026-001 --status fulfilled \
        --response-url https://example.org/docs/req-001 --response-note "Provided as PDF"

Statuses: open | fulfilled | partially_fulfilled | denied | appealed
"""
from __future__ import annotations

import argparse

from common import data_dir_for, write_json

STATUSES = ["open", "fulfilled", "partially_fulfilled", "denied", "appealed"]


def load_requests(path):
    import json
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("action", choices=["add", "update", "list"])
    ap.add_argument("--id", dest="rid")
    ap.add_argument("--agency")
    ap.add_argument("--summary")
    ap.add_argument("--filed", help="YYYY-MM-DD the request was sent")
    ap.add_argument("--status", choices=STATUSES)
    ap.add_argument("--response-url", dest="response_url")
    ap.add_argument("--response-note", dest="response_note")
    args = ap.parse_args()

    path = data_dir_for(args.config) / "requests.json"
    requests = load_requests(path)
    idx = {r.get("id"): r for r in requests}

    if args.action == "list":
        for r in requests:
            print(f"{r.get('id'):20} {r.get('status','open'):18} {r.get('filed',''):12} {r.get('summary','')}")
        return

    if not args.rid:
        raise SystemExit("--id is required for add/update")

    if args.action == "add":
        if args.rid in idx:
            raise SystemExit(f"id {args.rid} already exists; use 'update'")
        rec = {
            "id": args.rid,
            "agency": args.agency or "",
            "summary": args.summary or "",
            "filed": args.filed or "",
            "status": args.status or "open",
            "response_url": args.response_url or "",
            "response_note": args.response_note or "",
        }
        requests.append(rec)
    else:  # update
        if args.rid not in idx:
            raise SystemExit(f"id {args.rid} not found")
        rec = idx[args.rid]
        for k, v in {
            "agency": args.agency, "summary": args.summary, "filed": args.filed,
            "status": args.status, "response_url": args.response_url,
            "response_note": args.response_note,
        }.items():
            if v is not None:
                rec[k] = v

    requests.sort(key=lambda r: r.get("filed", ""), reverse=True)
    write_json(path, requests)


if __name__ == "__main__":
    main()
