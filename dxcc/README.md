# VU DXCC Credits

Live VU DXCC standings page with three tabs:

- **LoTW** — from the [ARRL DXCC Standings](https://www.arrl.org/dxcc-standings),
  refreshed **monthly** (on the 1st, from 08:15 UTC / 13:45 IST, after
  ARRL publishes the new lists ~07:30 UTC).
- **Clublog** — Indian callsigns (VU / AT / AU) found in the
  [Clublog Asia Top-2000 Confirmed league](https://clublog.org/league.php),
  refreshed **daily** (02:30 UTC / 08:00 IST).
- **More awards** — other awards held by Indian callsigns, each as its own
  small table on one tab: **VUCC** (ARRL, grids per band), **CQ WAZ**
  (5 Band, and the 160 m / 6 m / Satellite / EME lists when an Indian call
  is in them) and **IOTA**. Added 02-01-2027; refreshed **monthly**
  (the 5th, 04:15 UTC).

Live at **[vu2cpl.com/dxcc/](https://vu2cpl.com/dxcc/)**.

## What's here

| File | Purpose |
| --- | --- |
| `index.html` | Sortable tabbed UI that fetches `data.json` (LoTW) or `clublog.json` (Clublog). Callsigns link to [qrz.com/db/](https://www.qrz.com/db/). Also carries the site-wide Cloudflare Web Analytics beacon in `<head>` (see top-level `HANDOVER.md`); the refresh workflows never touch this file. |
| `data.json` | Generated — current LoTW/ARRL data (one row per callsign) |
| `data.previous.json` | Generated — prior LoTW snapshot for diffs |
| `VUDXCC-latest.pdf` | Generated — printable LoTW PDF |
| `clublog.json` | Generated — current Clublog VU data |
| `clublog.previous.json` | Generated — prior Clublog snapshot for diffs |
| `VUDXCC-clublog-latest.pdf` | Generated — printable Clublog PDF |
| `vudxcc.py` | LoTW generator — parses ARRL PDFs via `pdfplumber` |
| `clublog.py` | Clublog generator — scrapes Clublog league via HTTP POST |
| `awards.py` | More-awards generator — reads the ARRL VUCC PDFs, the CQ WAZ listing PDFs and the IOTA listing PDFs |
| `awards.json` | Generated — the More awards tab: a list of `sections`, each with its own `columns` and `rows` |
| `awards.previous.json` | Generated — last month's awards list, for the red "changed" cells (appears with the first monthly run) |
| `requirements.txt` | Python dependencies (`pdfplumber`, `reportlab`) |

## Cell highlighting

| Colour | Meaning |
| --- | --- |
| Green | Leader (maximum value) in that band/mode column |
| Light red | Cell value changed vs the previous snapshot |
| Darker red (on callsign) | Brand-new callsign since the previous snapshot |

## What the numbers mean (current vs deleted entities)

- **Hon (Honor Roll)** — **current-only** DXCC count. The Honor Roll PDF
  groups callsigns under subsection headers keyed by the operator's
  current-entity total (340, 339, 338, …). The `/NNN` suffix on each
  entry is the operator's overall total including deleted entities;
  we deliberately ignore it and record the subsection header, so an
  op with 340 current + 4 deleted entities shows as 340 in Hon, not
  344.
- **Mix / Ph / CW / Dig / Sat / 160–6 m / Chal** — ARRL's per-band and
  per-mode standings PDFs list a single number per operator: the total
  credited entities (or slots for Chal), which **includes deleted-entity
  credits**. ARRL doesn't publish current-only per-band/mode
  breakdowns; the Honor Roll PDF publishes current-only for HR-listed
  ops (typically ≥ 331) but only for those ops, and applying an overlay
  to just those callsigns would make one op measured on a different
  definition than the rest of the column. To keep the columns
  comparable we take ARRL's published totals as-is here — same
  definition for every op — and reserve the current-only number for
  the Hon column, where "current DXCC total" is the column's whole
  point. Example: VU2PTT's Mix = 340 in the standings PDF includes 4
  deleted-entity credits; his current-only Mixed total (334) shows in
  Hon rather than getting silently subtracted from Mix.

The legend bar above the table shows the total number of changed cells and new
callsigns, plus the previous snapshot's date, whenever a diff baseline exists.

## How the refresh works

### LoTW (monthly)

`.github/workflows/refresh-vu-dxcc.yml` is scheduled **every hour from
08:15 UTC (13:45 IST) on the 1st of each month**, every 4 hours on the 2nd
and once a day until the 7th, and runs on manual dispatch. ARRL publishes
the new standings PDFs around 07:30 UTC on the 1st, so any earlier run would
re-fetch last month's lists.

Why so many runs: GitHub starts scheduled workflows late, often by hours
(the December 2026 run, scheduled for 07:45 UTC on the 1st, started at
04:58 UTC on the 2nd). The first scheduled run that publishes ends the
month: once `data.json` carries this month's date, later scheduled runs
stop at once. ARRL's lists keep changing during the month (two callsigns
gained credits between 2 and 21 December 2026), so without that stop every
retry would move the page's date. A manual dispatch still refreshes at any
time. A run that finds the same counts as the committed `data.json` puts
the files back and commits nothing.

The run that is on time comes from outside GitHub. A launchd job on the
shack Mac (`.github/mac-trigger/`, installed with its `install.sh`) starts
the workflow at 08:15 UTC on the 1st with `gh workflow run`, using that
Mac's own `gh` login, and only when the published list is not yet from the
current month. GitHub's cron lines above are the fallback for when the Mac
is off. `lotw-refresh-trigger.sh --check` says what it would do and starts
nothing; its log is `~/Library/Logs/lotw-refresh-trigger.log`.

The workflow:

1. Copies the current `data.json` → `data.previous.json` for diff baseline,
   but only on the first refresh of a month. A later run in the same month
   keeps `data.previous.json`, so changed cells still compare with last
   month's list.
2. Downloads the 17 ARRL DXCC Standings PDFs (Mixed, Phone, CW, Digital,
   Satellite, each band 160–6 m, Challenge, Honor Roll). Each download
   retries up to 4× with exponential backoff on transient timeouts.
3. Parses every PDF and collects every callsign starting with `VU`.
4. **Refuses to publish** if any cell would regress vs the previous
   snapshot — DXCC counts are monotonic per callsign; a decrease
   (or a value going to `null`) means an upstream fetch/parse failure,
   not real news. Pass `--allow-regression` for genuine ARRL corrections.
5. Flags cells that changed + newly-added callsigns vs the previous snapshot.
6. Writes `data.json` (with change flags) and `VUDXCC-latest.pdf`.
7. Commits the regenerated files back to the repo.

### Clublog (daily)

`.github/workflows/refresh-clublog.yml` runs **daily at 02:30 UTC**
(and on manual dispatch). It:

1. Copies the current `clublog.json` → `clublog.previous.json`.
2. POSTs to `clublog.org/league.php` 8 times (pages 1–8) to pull the
   full top-2000 Asian Confirmed league.
3. Filters for Indian prefixes (`VU` / `AT` / `AU`).
4. Flags changes vs the previous snapshot.
5. Writes `clublog.json` + `VUDXCC-clublog-latest.pdf`.
6. Commits back to the repo.

If a Clublog run fails with `0 rows` on every page ("No Indian callsigns
found — aborting"), Clublog has changed its league-table HTML. Adjust
`parse_league_page` in `clublog.py` to match. The abort leaves the last
good `clublog.json` in place. This last happened on 2026-10-08, when the
`Rank` header gained a `style` attribute.

Both workflows share a concurrency group (`dxcc-refresh`) so they never
collide on the same push.

To force a refresh before the 1st: **Actions → Refresh VU DXCC list →
Run workflow**.

### More awards (monthly)

`.github/workflows/refresh-awards.yml` runs on the **5th of each month at
04:15 UTC**, with retries on the 6th to the 10th. The 5th and not the 1st,
because the CQ WAZ listings are updated by hand early in the month and the
1st belongs to the LoTW refresh. GitHub starts scheduled runs hours late,
which does not matter here.

1. **Already refreshed this month?** A scheduled run stops if
   `awards.json` is already from the current month, so the retries do
   nothing once one run has published. A manual run always refreshes.
2. Copies `awards.json` to `awards.previous.json`, on the first refresh of
   a month only.
3. Runs `awards.py --previous awards.previous.json`.
4. Commits `awards.json` and `awards.previous.json`.

It is a workflow of its own, so a source site that is down cannot stop the
LoTW or Clublog refresh. If a list cannot be read the run fails, the page
keeps last month's list, and the next day's run tries again.

To refresh by hand: **Actions → Refresh VU awards list → Run workflow**.
Tick `allow_regression` only when a source list really dropped a count or
a callsign.

`awards.py` writes `awards.json`. It reads three public sources and keeps
only Indian callsigns (VU, AT, AU, 8T–8Y):

| Award | Source | What is shown |
| --- | --- | --- |
| VUCC | [ARRL VUCC Standings](https://www.arrl.org/vucc-standings), 18 band PDFs in the same layout as the DXCC ones | Grids per band; a band with no Indian call gets no column |
| CQ WAZ | [CQ WAZ standings](https://www.n4baa.com/CURRENT_WAZ_STANDINGS.html), PDFs kept by Jose N4BAA, CQ WAZ Manager, updated monthly | 5 Band (zones of 200), and 160 m / 6 m / Satellite / EME (zones of 40, zones needed); a list with no Indian call is hidden |
| IOTA | [IOTA performance listings](https://www.iota-world.org/islands-on-the-air/performance-listings.html), yearly PDFs (Honour Roll, Annual, VHF/UHF, Club) | Groups credited. The 2026 listings hold no Indian callsign, so the section says so |

Not possible: ARRL **WAS**, **5BWAS** and **Triple Play**. ARRL publishes
no list of holders (checked 02-01-2027), so there is nothing to read. The
tab says this in one line.

A list that cannot be read stops the run (nothing is written). With
`--previous awards.json` the changed cells are marked, and a count that
went down or a callsign that left the VUCC or WAZ lists stops the run
unless `--allow-regression` is given. WAZ dates arrive in US form
(m/d/yyyy) and are shown as dd-mm-yyyy.

The page draws this tab from `sections` (title, about, source, columns,
rows), so a new award is a new section in `awards.py` with no page change.
If a list grows long it can move to a tab of its own.

## Running locally

```bash
cd dxcc
pip install -r requirements.txt

# LoTW (ARRL) — pulls 17 PDFs, ~1 min
python vudxcc.py  --output VUDXCC-latest.pdf          --json data.json

# Clublog — scrapes 8 pages of the Asia Top-2000 league, ~15 s
python clublog.py --output VUDXCC-clublog-latest.pdf  --json clublog.json

# More awards (VUCC, CQ WAZ, IOTA): 27 small downloads, ~1 min
python awards.py

# Serve the page locally:
python -m http.server 8000
# then visit http://localhost:8000/
```

Options (`vudxcc.py`):
- `--date YYYYMMDD` — fetch a specific ARRL snapshot date.
- `--previous PATH` — diff against a prior `data.json` (enables red highlighting
  and the no-regression safety check).
- `--no-cache` — force re-download (default caches under `cache/`).
- `--allow-regression` — bypass the no-regression check; only use for a
  documented ARRL correction that genuinely removes credits.

Options (`clublog.py`):
- `--previous PATH` — diff against a prior `clublog.json`.
- `--pages N` — number of 250-row pages to pull (default 8 = top 2000).
- `--delay SEC` — politeness pause between page fetches (default 1 s).

## Credits

- Data sources: [ARRL DXCC Standings](https://www.arrl.org/dxcc-standings)
  (LoTW tab) and [Clublog DXCC League](https://clublog.org/league.php) (Clublog tab).
  More awards tab: [ARRL VUCC Standings](https://www.arrl.org/vucc-standings),
  the [CQ WAZ standings](https://www.n4baa.com/CURRENT_WAZ_STANDINGS.html)
  kept by Jose N4BAA (CQ WAZ Manager), and the
  [IOTA performance listings](https://www.iota-world.org/islands-on-the-air/performance-listings.html).
- Callsign links go to [QRZ.com](https://www.qrz.com/db/).
- Table layout adapted from the original VU DXCC list template by **VU2DCC**.
