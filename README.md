# Civic Transparency Kit

A configuration-driven static-site generator for local-government transparency. Point it at any US city, fill in one config file, and it builds a clean, fast, free-to-host website with:

- **Meetings & transcripts** — pulls the public meeting archive from the city's own video system (Granicus, Legistar, or a YouTube channel), with optional Whisper transcription.
- **Full-text transcript search** — search every meeting and agenda packet for a topic or a name, client-side, no server.
- **Agenda-packet watch** — downloads agenda PDFs, transcribes them, and counts dollar references as neutral review leads.
- **Follow the money** — ingests a check register / budget export and flags large, round-number, just-under-threshold, or keyword-matched transactions; charts spending by category and by year.
- **Vendors & contracts** — ranks who the city pays, with flags for frequent payees and payments clustering near bid thresholds.
- **Records-request generator** — produces a correct open-records request under the right statute for all 50 states + DC.
- **Records-request tracker** — logs every request with an auto-computed statutory due date, overdue flags, and an agency-responsiveness scoreboard.
- **Change alerts + RSS** — a feed of what changed (new meetings, packets, flagged transactions) that residents can subscribe to.
- **Court records search** — searches public federal appellate records (CourtListener) and links out to state trial-court systems.
- **Officials & accountability** — who holds office, with a scorecard built from real voting records, attendance, and campaign-finance filings — facts only.
- **Campaign finance** — imports contribution filings and shows top donors per official.
- **Corrections & tips** — a public corrections form with an open corrections log, plus a responsible tip-intake page.
- **City resources directory** — the useful links residents actually need.

It's the same toolkit behind sites like ExposeMiamiOK, rebuilt to be reusable, deployable in minutes, and built on a foundation that keeps you credible and out of court.

---

## The one rule that makes this work: facts, sourced, presumption-neutral

Government accountability is legitimate and valuable. Defamation and harassment are not, and they also *destroy* accountability projects — one reckless page discredits years of good work and invites lawsuits.

So this kit is deliberately built around a factual frame:

- **Every claim links to a primary source** — a recorded vote, a filed document, a published budget, a named news outlet.
- **Flags are review leads, not accusations.** "This packet mentions money 30 times" or "this payment is just under the $50k bid threshold" means *a human should look*, not that anyone did anything wrong.
- **No surveillance/"target"/"watchlist" framing, and no restating unverified allegations as fact.** Public officials are absolutely fair to scrutinize — but on the record, not on rumor.
- **A visible correction path.** Every deployment carries a disclaimer of independence and a contact address for corrections.

This isn't about being timid. Sourced facts are far more damaging to genuine wrongdoing — and far more durable — than a red "LIVE SURVEILLANCE" banner.

---

## Quickstart

```bash
pip install -r requirements.txt

# Build the example city
python build.py --config examples/miami-ok/city.config.json --out site --serve
# → open http://localhost:8000
```

To launch a new city:

```bash
cp -r examples/miami-ok examples/your-city
# edit examples/your-city/city.config.json
python build.py --config examples/your-city/city.config.json --out site --serve
```

That's it. Deploy to Vercel, GitHub Pages, Cloudflare Pages, or Netlify.

## Deploy on Vercel

`vercel.json` is already set up. Two ways:

1. **Dashboard** — import the GitHub repo at vercel.com. Vercel reads `vercel.json`, runs the Python build (`pip3 install -r requirements.txt && python3 build.py --config examples/miami-ok/city.config.json --out public`), and serves the `public/` output. Every push auto-deploys.
2. **CLI** — `npm i -g vercel`, then `vercel` (preview) or `vercel --prod`.

To point it at a different city, change the `--config` path in `vercel.json`.

Data stays fresh automatically: the workflow in `ci/deploy.yml` re-runs the collection pipelines on a daily schedule and commits any new data, which triggers a fresh Vercel deploy. (Move it to `.github/workflows/` to activate — see `ci/README.md`.)

> If a Vercel build ever can't find Python, use the `pages` job in `ci/deploy.yml` (set `if: true`) to build in GitHub Actions instead, or run `vercel --prod` locally where Python is available.

---

## Configure a city

Everything lives in one file: `city.config.json` (documented by `config.schema.json`). The important parts:

| Section | What it does |
|---|---|
| `site` | Name, tagline, operating org, **contact email for corrections** |
| `place` | City, state, county, coordinates, official gov website |
| `records_law.state_statute_key` | Two-letter key (e.g. `OK`, `CA`, `TX`) into the 50-state records-law dataset |
| `vendors.video` | `granicus` / `legistar` / `youtube` + the IDs, so meeting collection knows where to look |
| `vendors.agendas` | `civicplus` / `legistar` / etc. for agenda-packet collection |
| `court_records` | Provider + counties for the court search |
| `modules` | Turn each section on/off for this deployment |
| `officials` | People to track — with public-record data only |
| `disclaimer` | Site-wide independence notice (strongly recommended) |

Find your city's vendor by looking at its meeting-video URL: `*.granicus.com` → Granicus; `*.legistar.com` → Legistar; a `civicplus`/`AgendaCenter` path → CivicPlus.

---

## Collect data (optional automation)

The site renders fine with empty data. To populate it, run the pipelines — each reads your config and writes JSON into that deployment's `data/` folder:

```bash
cd pipelines
python collect_meetings.py       ../examples/your-city/city.config.json
python collect_agendas.py        ../examples/your-city/city.config.json --seed agenda_urls.txt
python collect_news.py           ../examples/your-city/city.config.json
python ingest_budget.py          ../examples/your-city/city.config.json check_register.csv
python ingest_campaign_finance.py ../examples/your-city/city.config.json contributions.csv
python transcribe_meetings.py    ../examples/your-city/city.config.json --limit 3   # optional, needs whisper + yt-dlp
python build_search_index.py     ../examples/your-city/city.config.json
python extract_votes.py          ../examples/your-city/city.config.json
python detect_changes.py         ../examples/your-city/city.config.json
python check_links.py            ../examples/your-city/city.config.json --fail-on-broken
python track_request.py          ../examples/your-city/city.config.json add --id req-001 --agency "City Clerk" --summary "..." --filed 2026-07-01
```

Then rebuild. `ci/deploy.yml` runs the collection pipelines on a daily schedule and commits fresh data, so a deployed site stays current with zero maintenance.

### What each pipeline writes

| Pipeline | Output | Feeds |
|---|---|---|
| `collect_meetings.py` | `meetings.json` | Meetings page |
| `collect_agendas.py` | `agenda_packets.json`, `text/*.txt` | Home, search |
| `transcribe_meetings.py` | `transcripts/*.txt` | Search |
| `build_search_index.py` | `search_index.json` | Transcript search |
| `ingest_budget.py` | `budget.json` (totals, by-category, by-year, by-vendor, flagged) | Budget, vendors |
| `ingest_campaign_finance.py` | `campaign_finance.json` | Finance, officials |
| `extract_votes.py` | `votes.json` (from `votes_manual.json` + heuristics) | Officials scorecard |
| `detect_changes.py` | `changes.json` | Alerts, RSS |
| `check_links.py` | `link_report.json` | CI source-link integrity |
| `track_request.py` | `requests.json` | Request tracker |
| `collect_news.py` | `news.json` | Home media feed |

---

## Repo layout

```
build.py                 Static-site generator (Jinja2)
config.schema.json       Documented schema for city.config.json
vercel.json              Vercel build + security headers
requirements.txt
templates/               13 page templates (index, officials, meetings, budget, vendors,
                         finance, foia, tracker, court-search, alerts, search,
                         corrections, tips) + base layout
assets/                  CSS + JS shipped to every build
data/
  records_laws.json      50-state + DC + federal records-law citations
  foia_targets.json      Records-request building blocks
pipelines/               collect_meetings / collect_agendas / collect_news / ingest_budget
                         ingest_campaign_finance / transcribe_meetings / build_search_index
                         extract_votes / detect_changes / check_links / track_request
examples/miami-ok/       A complete working deployment you can copy (with sample data)
ci/deploy.yml            Scheduled data-refresh workflow (+ optional Pages deploy)
```

---

## Roadmap — ideas worth adding

**Shipped in v2** (all of the below are built):
change-detection + alerts with RSS; Whisper meeting transcription + full-text transcript search; campaign-finance import; records-request tracker with auto due-dates and a responsiveness scoreboard; budget-over-time charts; vendor/contract graph with threshold-clustering flags; voting-record scorecards (manual + heuristic extraction); public corrections form + open log; CI source-link checker; responsible tip intake.

**Still on the table**
- **"Explain this packet" summaries** — an LLM summary of each agenda packet with links back to the exact page, clearly labeled as machine-generated (needs a bring-your-own-key LLM step, so it's kept optional).
- **Donors-vs-votes correlation** — cross-reference the finance and voting datasets to surface where a large donor had business before the council.
- **Per-capita + department trend lines** — richer budget analytics once multiple years are loaded.
- **Email alert delivery** — a Vercel serverless function on top of the existing RSS feed (needs an email provider + secret).
- **Multi-city index** — one deployment covering several towns from multiple config files.

**Deliberately out of scope**
- Surveillance/"target"/"watchlist" framing of named individuals.
- Publishing home addresses, family details, or other doxxing material.
- Restating unverified allegations as fact.

These aren't just ethics; they're what keeps a transparency site from becoming the story instead of the government it's covering.

---

## Legal & good-citizen notes

This kit aggregates public information and links to primary sources. It is not legal advice. Before publishing about named individuals, understand that **false statements of fact that damage reputation can be defamation even for public officials** (who must show "actual malice" — knowledge of falsity or reckless disregard for the truth). Staying sourced and neutral is your best protection. The 50-state records-law data in `data/records_laws.json` should be verified against your state's current statute before you rely on it — see the sources noted in that file.

Pipelines talk only to official public endpoints and identify themselves. Respect robots.txt and rate limits; you're a guest on those servers.

MIT licensed. Go hold your local government accountable — carefully.
