"""Transcribe agenda packets and flag them for review.

Downloads agenda-packet PDFs (from a seed list or the CivicPlus AgendaCenter),
extracts text, counts pages and dollar references, and writes:
  - data/agenda_packets.json   (index rendered on the site)
  - data/text/<slug>.txt        (plain-text transcript of each packet)

The "money_refs" count is a neutral review lead: it says "this document
mentions money N times," not that anything is wrong.

Run:
    python pipelines/collect_agendas.py examples/miami-ok/city.config.json
    python pipelines/collect_agendas.py <config> --seed my_agenda_urls.txt

Needs: pip install pdfminer.six
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import count_money_refs, data_dir_for, fetch, load_config, write_json


def extract_pdf_text(pdf_bytes: bytes) -> tuple[str, int]:
    from io import BytesIO
    try:
        from pdfminer.high_level import extract_text
        from pdfminer.pdfpage import PDFPage
    except ImportError:
        raise SystemExit("Install the PDF reader:  pip install pdfminer.six")
    text = extract_text(BytesIO(pdf_bytes)) or ""
    pages = sum(1 for _ in PDFPage.get_pages(BytesIO(pdf_bytes)))
    return text, pages


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:80]


def load_seed(seed_path: str | None, cfg: dict) -> list[str]:
    if seed_path and Path(seed_path).exists():
        return [ln.strip() for ln in Path(seed_path).read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    # If no seed provided, look for a data/agenda_seed.txt next to the config.
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--seed", help="Text file with one agenda PDF URL per line")
    args = ap.parse_args()

    cfg = load_config(args.config)
    ddir = data_dir_for(args.config)
    (ddir / "text").mkdir(exist_ok=True)

    urls = load_seed(args.seed, cfg)
    seed_default = ddir / "agenda_seed.txt"
    if not urls and seed_default.exists():
        urls = [ln.strip() for ln in seed_default.read_text().splitlines() if ln.strip() and not ln.startswith("#")]

    if not urls:
        print("No agenda URLs. Provide --seed file.txt or create data/agenda_seed.txt")
        print("(one PDF URL per line, e.g. the city's AgendaCenter/ViewFile links).")
        write_json(ddir / "agenda_packets.json", [])
        return

    index = []
    for url in urls:
        title = Path(url).name or url
        slug = slugify(title) or slugify(url)
        try:
            pdf = fetch(url)
            text, pages = extract_pdf_text(pdf)
        except Exception as exc:  # noqa: BLE001
            print(f"  skip {url}: {exc}")
            continue
        (ddir / "text" / f"{slug}.txt").write_text(text, encoding="utf-8")
        m = re.search(r"(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})", title)
        index.append({
            "title": title,
            "slug": slug,
            "date": m.group(1) if m else "",
            "pages": pages,
            "money_refs": count_money_refs(text),
            "source_url": url,
            "transcript_file": f"text/{slug}.txt",
        })
        print(f"  {title}: {pages} pages, {index[-1]['money_refs']} money refs")

    index.sort(key=lambda x: x.get("date", ""), reverse=True)
    write_json(ddir / "agenda_packets.json", index)


if __name__ == "__main__":
    main()
