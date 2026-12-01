"""Copy of receiverbook.de's public OpenWebRX list, small and in a shape the
VU2CPL knob dial can read (its TLS speaks only 1.3; receiverbook only 1.2).

Writes owrx/list.json:
  {"count": N, "source": "receiverbook.de", "updated": "...",
   "instances": [{"callsign", "location", "public_url", "lat", "lon"}, ...]}
Standard library only. Run daily by .github/workflows/refresh-owrx.yml.
"""

import datetime, json, re, sys, unicodedata, urllib.request

SRC = "https://www.receiverbook.de/map?type=openwebrx"
OUT = sys.argv[1] if len(sys.argv) > 1 else "owrx/list.json"
# A callsign: prefix (1-2 letters, digit+letter or letter+digit), a digit,
# a 1-4 letter suffix. "20M", "70CM" or "96MHZ" do not match.
CALL = re.compile(r"\b(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}\b")


def ascii(s):
    s = re.sub(r"<[^>]*>", " ", s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[\[\]|]+", " ", s)
    return re.sub(r"\s+", " ", s).strip(" -,")


def main():
    req = urllib.request.Request(SRC, headers={"User-Agent": "vu2cpl.com owrx list (knob dial)"})
    page = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    m = re.search(r"var\s+receivers\s*=\s*", page)
    if not m:
        sys.exit("receivers list not found on the page")
    entries, _ = json.JSONDecoder().raw_decode(page[m.end():])
    out = []
    for e in entries:
        lon, lat = e["location"]["coordinates"]
        label = ascii(e.get("label", ""))
        for r in e.get("receivers", []):
            if r.get("type") != "OpenWebRX":
                continue
            url = r.get("url", "").rstrip("/")
            if not url.startswith(("http://", "https://")) or len(url) > 64:
                continue
            text = label + " " + ascii(r.get("label", ""))
            c = CALL.search(text.upper())
            call = c.group(0) if c else (label.split(" ")[0] if label else url.split("//")[1].split(".")[0])
            loc = label.replace(call, "").strip(" -,") if c else label
            if not loc:
                loc = ascii(r.get("label", "")).replace(call, "").strip(" -,")
            call = call.strip("*,.;:/-_")
            out.append({"callsign": call[:12], "location": loc[:40], "public_url": url,
                        "lat": round(lat, 3), "lon": round(lon, 3)})
    if len(out) < 50:
        sys.exit(f"only {len(out)} receivers: page changed? not writing")
    try:
        with open(OUT) as f:
            if json.load(f).get("instances") == out:
                print(f"{len(out)} receivers, unchanged")
                return
    except (OSError, ValueError):
        pass
    doc = {"count": len(out), "source": "receiverbook.de",
           "updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "instances": out}
    with open(OUT, "w") as f:
        json.dump(doc, f, separators=(",", ":"))
        f.write("\n")
    print(f"{len(out)} receivers -> {OUT}")


main()
