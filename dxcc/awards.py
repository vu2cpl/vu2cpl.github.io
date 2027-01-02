#!/usr/bin/env python3
"""Other awards held by Indian callsigns: VUCC, CQ WAZ and IOTA.

Writes awards.json for the "More awards" tab of the VU DXCC page. Each
award is one *section* with its own small table, because the lists are
short (a handful of Indian callsigns each).

Sources, all public lists:
  VUCC  ARRL VUCC standings, one PDF per band   https://www.arrl.org/vucc-standings
  WAZ   CQ WAZ standings, kept by the CQ WAZ
        Manager, Jose N4BAA                     https://www.n4baa.com/CURRENT_WAZ_STANDINGS.html
  IOTA  IOTA performance listings (yearly)      https://www.iota-world.org/islands-on-the-air/performance-listings.html

Not here, because nobody publishes a list: ARRL WAS, 5BWAS and Triple Play.

Usage:
    python3 awards.py                               # writes awards.json
    python3 awards.py --previous awards.previous.json
    python3 awards.py --cache-dir cache/awards      # keep downloads (testing)
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

import pdfplumber

USER_AGENT = "vudxcc-tool/1.0 (+https://vu2cpl.com/dxcc/)"

# India: VU, AT, AU and the 8T-8Y blocks. A "/P" style suffix is allowed.
INDIA_RE = re.compile(r"^\*?((?:VU|AT|AU|8[T-Y])\d+[A-Z]+)(?:/[A-Z0-9]+)?\*?$")

# ---------- VUCC (ARRL) ----------
VUCC_BASE = "https://www.arrl.org/system/vucc/view"
VUCC_URL_PAGE = "https://www.arrl.org/vucc-standings"
# (column key, ARRL URL token, label)
VUCC_BANDS: list[tuple[str, str, str]] = [
    ("6M", "6M", "6 m"),
    ("2M", "2M", "2 m"),
    ("1_25M", "1_25M", "1.25 m"),
    ("70CM", "70CM", "70 cm"),
    ("33CM", "33CM", "33 cm"),
    ("23CM", "23CM", "23 cm"),
    ("13CM", "13CM", "13 cm"),
    ("9CM", "9CM", "9 cm"),
    ("6CM", "6CM", "6 cm"),
    ("3CM", "3CM", "3 cm"),
    ("1_25CM", "1_25CM", "1.25 cm"),
    ("6MM", "6MM", "6 mm"),
    ("4MM", "4MM", "4 mm"),
    ("2_5MM", "2_5MM", "2.5 mm"),
    ("2MM", "2MM", "2 mm"),
    ("1MM", "1MM", "1 mm"),
    ("SUBMM", "SUBMM", "Sub-mm"),
    ("SAT", "SAT", "Satellite"),
]
# Left edge of each of the six columns in ARRL's standings PDFs. A count
# sits at the edge, the callsigns under it are indented by 3 points.
ARRL_COL_X = [54, 138, 222, 306, 390, 474]

# ---------- WAZ (CQ, lists kept by N4BAA) ----------
WAZ_BASE = "https://www.n4baa.com"
WAZ_URL_PAGE = f"{WAZ_BASE}/CURRENT_WAZ_STANDINGS.html"
# (section key, file, title, total zones, kind)
#   kind "zones":  Callsign  Award#  Date  Zones          (5 Band: zones out of 200)
#   kind "needed": Callsign  Award#  Date  Zones-needed   (single band: out of 40)
WAZ_LISTS: list[tuple[str, str, str, int, str]] = [
    ("waz_5band", "2_5_Band_Listing.pdf", "CQ WAZ: 5 Band", 200, "zones"),
    ("waz_160m", "4_160_Meter_Listing.pdf", "CQ WAZ: 160 m", 40, "needed"),
    ("waz_6m", "5_6_Meter_Listing.pdf", "CQ WAZ: 6 m", 40, "needed"),
    ("waz_sat", "6_Satellite_Listing.pdf", "CQ WAZ: Satellite", 40, "needed"),
    ("waz_eme", "7_EME_Listing.pdf", "CQ WAZ: EME", 40, "needed"),
]

# ---------- IOTA ----------
IOTA_BASE = "https://www.iota-world.org"
IOTA_URL_PAGE = f"{IOTA_BASE}/islands-on-the-air/performance-listings.html"
# The page slugs say 2017 but always carry the current year's listing.
IOTA_PAGES: list[tuple[str, str]] = [
    ("Honour Roll", "islands-on-the-air/performance-listings/honour-roll-2017.html"),
    ("Annual Listing", "islands-on-the-air/performance-listings/annual-listings-2017.html"),
    ("VHF/UHF Listing", "islands-on-the-air/performance-listings/uhf-vhf-listings-2017.html"),
    ("Club Listing", "islands-on-the-air/performance-listings/club-listings-2017.html"),
]


# ---------- network ----------

def fetch(url: str, cache: Path | None = None, attempts: int = 4, backoff: float = 3.0) -> bytes:
    """GET `url`, retrying on transient errors. Raises after the last try:
    a list that cannot be read must stop the run, not come out empty."""
    if cache is not None and cache.exists() and cache.stat().st_size > 512:
        return cache.read_bytes()
    req = Request(url, headers={"User-Agent": USER_AGENT})
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            with urlopen(req, timeout=60) as resp:
                data = resp.read()
            if cache is not None:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_bytes(data)
            return data
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < attempts:
                delay = backoff * (2 ** (attempt - 1))
                print(f" [retry {attempt}/{attempts - 1} after {exc}, sleeping {delay:.0f}s]",
                      end="", flush=True)
                time.sleep(delay)
    assert last is not None
    raise last


def fetch_pdf(url: str, cache: Path | None = None) -> bytes:
    data = fetch(url, cache)
    if not data.startswith(b"%PDF"):
        if cache is not None:
            cache.unlink(missing_ok=True)
        raise RuntimeError(f"{url} did not return a PDF")
    return data


def india_call(token: str) -> str | None:
    m = INDIA_RE.match(token.strip())
    return m.group(1) if m else None


# ---------- VUCC ----------

def parse_arrl_standings_pdf(data: bytes) -> tuple[dict[str, int], int]:
    """Parse an ARRL VUCC standings PDF.

    Six columns, read down each column and then across, and on over the
    pages. A number is a grid count; the callsigns after it hold that
    count until the next number. Returns ({indian_call: count}, number of
    callsign-like tokens seen) so the caller can tell "no Indian call"
    from "could not read the page".
    """
    result: dict[str, int] = {}
    seen = 0
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        current: int | None = None
        for page in pdf.pages:
            words = page.extract_words()
            has_intro = any(w["text"] == "ARRL" and w["top"] < 70 for w in words)
            y_min = 185 if has_intro else 30
            body = [w for w in words if y_min < w["top"] < 740]
            cols: list[list] = [[] for _ in ARRL_COL_X]
            for w in body:
                idx = 0
                for i, x in enumerate(ARRL_COL_X):
                    if w["x0"] >= x - 3:
                        idx = i
                cols[idx].append(w)
            for col in cols:
                col.sort(key=lambda w: (round(w["top"]), w["x0"]))
                for w in col:
                    t = w["text"].strip()
                    if t.isdigit():
                        current = int(t)
                        continue
                    if re.match(r"^\*?[A-Z0-9]+(/[A-Z0-9]+)?\*?$", t) and re.search(r"\d", t):
                        seen += 1
                    call = india_call(t)
                    if call and current is not None:
                        if call not in result or current > result[call]:
                            result[call] = current
    return result, seen


def build_vucc(date_str: str, cache_dir: Path | None) -> dict:
    per_band: dict[str, dict[str, int]] = {}
    for key, token, _label in VUCC_BANDS:
        url = f"{VUCC_BASE}/VUCC-{token}-{date_str}-USLetter.pdf"
        print(f"  VUCC {token:7s}", end="", flush=True)
        data = fetch_pdf(url, cache_dir / f"VUCC-{token}-{date_str}.pdf" if cache_dir else None)
        found, seen = parse_arrl_standings_pdf(data)
        if seen == 0 and key in ("6M", "2M", "SAT"):
            raise RuntimeError(f"VUCC {token}: no callsigns read; the PDF layout may have changed")
        per_band[key] = found
        print(f" {seen:5d} calls, {len(found)} Indian")
    used = [(k, lbl) for k, _t, lbl in VUCC_BANDS if per_band[k]]
    calls = sorted({c for d in per_band.values() for c in d})
    rows = [{"callsign": c, **{k: per_band[k].get(c) for k, _ in used}} for c in calls]
    rows.sort(key=lambda r: (-max(v for k, v in r.items() if k != "callsign" and v is not None),
                             r["callsign"]))
    return {
        "key": "vucc",
        "title": "VUCC: VHF/UHF Century Club",
        "about": "Grid squares confirmed on each band, from the ARRL VUCC standings. "
                 "A band with no Indian callsign is not shown.",
        "source_label": "ARRL VUCC Standings",
        "source_url": VUCC_URL_PAGE,
        "as_on": dt.datetime.strptime(date_str, "%Y%m%d").strftime("%d %b %Y"),
        "columns": [{"key": k, "label": lbl, "type": "num"} for k, lbl in used],
        "rows": rows,
        "empty_message": "No Indian callsign is in the ARRL VUCC standings.",
    }


# ---------- WAZ ----------

def _waz_date(raw: str) -> str:
    """N4BAA's lists carry US dates (m/d/yyyy) and some ISO ones. Show dd-mm-yyyy."""
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    return raw


def parse_waz_pdf(data: bytes, total: int, kind: str) -> tuple[list[dict], str | None, int]:
    """Parse one of the WAZ listing PDFs (plain text lines).

    Returns (indian rows, "current through" text, number of data lines).
    """
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    through = None
    m = re.search(r"Current through\s+(.+)", text)
    if m:
        through = m.group(1).strip()
    rows: list[dict] = []
    n_lines = 0
    line_re = re.compile(r"^(\S+)\s+(\d+)\s+(\d{1,4}[/-]\d{1,2}[/-]\d{2,4})\s*(.*)$")
    for line in text.split("\n"):
        m = line_re.match(line.strip())
        if not m:
            continue
        n_lines += 1
        call = india_call(m.group(1))
        if not call:
            continue
        rest = m.group(4).strip()
        row: dict = {"callsign": call, "award_no": int(m.group(2)), "date": _waz_date(m.group(3))}
        if kind == "zones":
            row["zones"] = int(rest) if rest.isdigit() else None
        else:
            needed = [z for z in re.split(r"[,\s]+", rest) if z.isdigit()]
            if rest.upper().startswith("NONE") or rest == "":
                row["zones"], row["needed"] = total, ""
            elif needed and not re.search(r"[A-Za-z]", rest):
                row["zones"], row["needed"] = total - len(needed), ", ".join(needed)
            else:  # e.g. "35 ZONES CONFIRMED"
                mm = re.match(r"(\d+)\s+ZONES", rest.upper())
                row["zones"], row["needed"] = (int(mm.group(1)) if mm else None), ""
        rows.append(row)
    return rows, through, n_lines


def build_waz(cache_dir: Path | None) -> list[dict]:
    sections = []
    for key, fname, title, total, kind in WAZ_LISTS:
        print(f"  WAZ  {fname:26s}", end="", flush=True)
        data = fetch_pdf(f"{WAZ_BASE}/{quote(fname)}", cache_dir / f"WAZ-{fname}" if cache_dir else None)
        rows, through, n_lines = parse_waz_pdf(data, total, kind)
        if n_lines == 0:
            raise RuntimeError(f"WAZ {fname}: no rows read; the list layout may have changed")
        print(f" {n_lines:5d} rows, {len(rows)} Indian")
        rows.sort(key=lambda r: (-(r["zones"] or 0), r["award_no"]))
        columns = [
            {"key": "zones", "label": f"Zones (of {total})", "type": "num"},
            {"key": "award_no", "label": "Award no.", "type": "num", "plain": True},
            {"key": "date", "label": "Award date", "type": "str"},
        ]
        if kind == "needed":
            columns.append({"key": "needed", "label": "Zones needed", "type": "str"})
        sections.append({
            "key": key,
            "title": title,
            "about": ("Zones confirmed on 80, 40, 20, 15 and 10 m, out of 200. "
                      "The award is issued at 150 zones." if kind == "zones" else
                      "Zones confirmed out of 40, and the zones still needed."),
            "source_label": "CQ WAZ standings (Jose N4BAA, CQ WAZ Manager)",
            "source_url": WAZ_URL_PAGE,
            "as_on": through,
            "columns": columns,
            "rows": rows,
            "hide_when_empty": True,
        })
    return sections


# ---------- IOTA ----------

def build_iota(cache_dir: Path | None) -> dict:
    rows: list[dict] = []
    year = None
    for listing, page in IOTA_PAGES:
        print(f"  IOTA {listing:16s}", end="", flush=True)
        html = fetch(f"{IOTA_BASE}/{page}", None).decode("utf-8", "replace")
        m = re.search(r"file=(/info/listings/[^\"&]+\.pdf)", html)
        if not m:
            raise RuntimeError(f"IOTA {listing}: no listing PDF linked from {page}")
        pdf_path = m.group(1)
        y = re.search(r"(20\d\d)", pdf_path)
        year = year or (y.group(1) if y else None)
        data = fetch_pdf(f"{IOTA_BASE}{pdf_path}",
                         cache_dir / f"IOTA-{Path(pdf_path).name}" if cache_dir else None)
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        entries = re.findall(r"(\d+)\s+([A-Z0-9]+(?:/[A-Z0-9]+)?)\s+(\d+)(?=\s|$)", text)
        if not entries:
            raise RuntimeError(f"IOTA {listing}: no rows read; the list layout may have changed")
        found = 0
        for pos, token, total in entries:
            call = india_call(token)
            if call:
                rows.append({"callsign": call, "listing": listing,
                             "position": int(pos), "groups": int(total)})
                found += 1
        print(f" {len(entries):5d} rows, {found} Indian")
    rows.sort(key=lambda r: (-r["groups"], r["callsign"]))
    yr = year or "current"
    return {
        "key": "iota",
        "title": "IOTA: Islands on the Air",
        "about": f"IOTA groups credited, from the {yr} IOTA performance listings. A station is "
                 "listed from 100 groups, if the score was updated in the last five years and "
                 "the holder agreed to publish it.",
        "source_label": f"IOTA Performance Listings {yr}",
        "source_url": IOTA_URL_PAGE,
        "as_on": yr,
        "columns": [
            {"key": "groups", "label": "Groups", "type": "num"},
            {"key": "listing", "label": "Listing", "type": "str"},
            {"key": "position", "label": "Position", "type": "num", "plain": True},
        ],
        "rows": rows,
        "empty_message": f"No Indian callsign is in the {yr} IOTA listings.",
    }


# ---------- diff against the previous list ----------

def load_previous(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"  (previous list unreadable: {exc}; no change marks)", file=sys.stderr)
        return {}


def annotate(sections: list[dict], previous: dict) -> list[str]:
    """Mark changed cells and new callsigns; return regressions.

    Counts and zones only grow, and a holder does not leave a list. A lower
    number or a missing callsign means a list was read wrongly.
    """
    prev_sections = {s["key"]: s for s in previous.get("sections", [])}
    problems: list[str] = []
    for sec in sections:
        prev = prev_sections.get(sec["key"])
        prev_rows = {r["callsign"]: r for r in prev["rows"]} if prev else {}
        num_cols = [c["key"] for c in sec["columns"] if c["type"] == "num" and not c.get("plain")]
        for r in sec["rows"]:
            old = prev_rows.get(r["callsign"])
            r["is_new"] = bool(prev) and old is None
            r["changes"] = []
            if old is None:
                continue
            for k in num_cols:
                a, b = old.get(k), r.get(k)
                if a != b:
                    r["changes"].append(k)
                if a is not None and (b is None or b < a):
                    problems.append(f"{sec['key']} {r['callsign']} {k}: {a} -> {b}")
        if sec["key"] != "iota":  # IOTA drops scores not updated in five years
            for call in prev_rows:
                if call not in {r["callsign"] for r in sec["rows"]}:
                    problems.append(f"{sec['key']} {call}: no longer listed")
    return problems


# ---------- CLI ----------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", default="awards.json", help="output file (default awards.json)")
    ap.add_argument("--previous", help="earlier awards.json, to mark what changed")
    ap.add_argument("--date", help="ARRL date token YYYYMMDD (default today, UTC)")
    ap.add_argument("--cache-dir", help="keep downloaded files here and reuse them (testing)")
    ap.add_argument("--allow-regression", action="store_true",
                    help="publish even if a count went down or a callsign left a list")
    args = ap.parse_args(argv)

    script_dir = Path(__file__).resolve().parent
    out = Path(args.json) if Path(args.json).is_absolute() else script_dir / args.json
    date_str = args.date or dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
    cache_dir = Path(args.cache_dir) if args.cache_dir else None

    print("Reading the award lists:")
    sections = [build_vucc(date_str, cache_dir), *build_waz(cache_dir), build_iota(cache_dir)]

    previous: dict = {}
    if args.previous:
        prev_path = Path(args.previous) if Path(args.previous).is_absolute() else script_dir / args.previous
        if prev_path.exists():
            previous = load_previous(prev_path)
    problems = annotate(sections, previous)
    if problems and not args.allow_regression:
        print("\nRefusing to write: these went backwards against the previous list:", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        print("Pass --allow-regression if the source really changed.", file=sys.stderr)
        return 2

    for sec in sections:
        for i, r in enumerate(sec["rows"], 1):
            r["sno"] = i
    payload = {
        "as_on": dt.datetime.strptime(date_str, "%Y%m%d").strftime("%d %b %Y"),
        "previous_as_on": previous.get("as_on"),
        "date_token": date_str,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "not_published": "ARRL publishes no list of WAS, 5BWAS or Triple Play holders, "
                         "so those awards cannot be shown here.",
        "sections": sections,
    }
    out.write_text(json.dumps(payload, indent=2) + "\n")
    n = sum(len(s["rows"]) for s in sections)
    print(f"\nWrote {out} ({n} rows in {len(sections)} sections)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
