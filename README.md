# Civic Transparency Kit

A configuration-driven static-site generator for local-government transparency. Point it at any US city, fill in one config file, and it builds a clean, fast, free-to-host website with:

- **Meetings & transcripts** — pulls the public meeting archive from the city's own video system (Granicus, Legistar, or a YouTube channel).
- **Agenda-packet watch** — downloads agenda PDFs, transcribes them, and counts dollar references as neutral review leads.
- **Follow the money** — ingests a check register / budget export and flags large, round-number, just-under-threshold, or keyword-matched transactions for human review.
- **Records-request generator** — produces a correct open-records request under the right statute for all 50 states + DC.
- **Court records search** — searches public federal appellate records (CourtListener) and links out to state trial-court systems.
- **Officials & accountability** — tracks who holds office with public-record data only.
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

That's it. Deploy the `site/` folder to GitHub Pages, Cloudflare Pages, or Netlify.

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
python collect_meetings.py ../examples/your-city/city.config.json
python collect_agendas.py  ../examples/your-city/city.config.json --seed agenda_urls.txt
python collect_news.py     ../examples/your-city/city.config.json
python ingest_budget.py    ../examples/your-city/city.config.json check_register.csv
```

Then rebuild. The included GitHub Action (`.github/workflows/deploy.yml`) runs collection + build + deploy on a daily schedule so a deployed site stays fresh with zero maintenance.

---

## Repo layout

```
build.py                 Static-site generator (Jinja2)
config.schema.json       Documented schema for city.config.json
requirements.txt
templates/               Page templates (base, index, officials, meetings, budget, foia, court)
assets/                  CSS + JS shipped to every build
data/
  records_laws.json      50-state + DC + federal records-law citations
  foia_targets.json      Records-request building blocks
pipelines/               collect_meetings / collect_agendas / collect_news / ingest_budget
examples/miami-ok/       A complete working deployment you can copy
.github/workflows/       Scheduled build + GitHub Pages deploy
```

---

## Roadmap — ideas worth adding

Grouped by how much they strengthen accountability vs. effort.

**High-value, low-lift**
- **Change-detection & alerts** — email/RSS when a new agenda posts, a budget doc changes, or a flagged transaction appears. This is the single most useful feature for engaged residents.
- **Meeting transcription + search** — run Whisper on meeting audio, then full-text search across every meeting ("every time 'water rate' was discussed").
- **Campaign-finance import** — pull state campaign-finance filings for tracked officials and chart donors vs. votes.
- **"Explain this packet" summaries** — an LLM summary of each agenda packet with links back to the exact page; clearly labeled as a machine summary.

**High-value, more effort**
- **Public records request tracker** — log requests, due dates (auto-computed from the state deadline), responses, and appeal status; publish a scoreboard of agency responsiveness.
- **Budget-over-time** — multi-year comparison, per-capita spending, department trend lines.
- **Contract/vendor graph** — who gets paid, how often, and whether awards cluster around bid thresholds.
- **Voting record extraction** — parse minutes into per-official vote records and an attendance/participation score.

**Trust & safety features (build these regardless)**
- **Correction workflow** — a public "request a correction" form and a visible corrections log.
- **Source-link checker** — CI job that flags dead primary-source links so nothing is ever unsupported.
- **Tip intake** — a form that routes tips to the operators (and reminds submitters to also report crimes to the proper authorities) — *without* publishing raw, unverified tips.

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
