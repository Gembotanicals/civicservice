"""Shared helpers for the data-collection pipelines.

Pipelines read the same city.config.json the site builder uses, fetch public
data from the government's own systems, and write JSON into the deployment's
local /data folder. The site builder then renders that JSON into static pages.

Everything here talks only to official, public endpoints. Be a good citizen:
identify yourself in the User-Agent, cache, and don't hammer servers.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

USER_AGENT = "CivicTransparencyKit/1.0 (+https://github.com/ ; public-records aggregation)"

MONEY_RE = re.compile(r"\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?|\b\d{1,3}(?:,\d{3})+(?:\.\d{2})?\b")


def load_config(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def data_dir_for(config_path: str | Path) -> Path:
    d = Path(config_path).resolve().parent / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_json(path: Path, obj) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
    print(f"wrote {path}  ({_count(obj)} records)")


def _count(obj) -> int:
    if isinstance(obj, list):
        return len(obj)
    if isinstance(obj, dict):
        return len(obj)
    return 1


def fetch(url: str, retries: int = 2, pause: float = 1.0) -> bytes:
    last = None
    for attempt in range(retries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=30) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(pause * (attempt + 1))
    raise RuntimeError(f"failed to fetch {url}: {last}")


def count_money_refs(text: str) -> int:
    return len(MONEY_RE.findall(text or ""))


def require_config_arg() -> str:
    if len(sys.argv) < 2:
        sys.exit("usage: python <pipeline>.py path/to/city.config.json")
    return sys.argv[1]
