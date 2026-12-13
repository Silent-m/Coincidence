#!/usr/bin/env python3
"""
coincidence.py - dates on which AMSR2 (GCOM-W) and AMSR3 (GOSAT-GW)
observed the same point close in time.

The JAXA G-Portal catalogue is searched (no account needed for searching) for
L1B half-orbit granules of both sensors that cover the point.  Granules are
paired by pass direction, the overpass time of each is estimated, and every
pair is written to a CSV file with its time gap.

The point is given with --lat and --lon (e.g. 41.3 53.6 for Kara-Bogaz-Gol).

Usage (PowerShell):
    python coincidence.py --lat 41.3 --lon 53.6                # 2025-08-11 .. today, 0-10 min
    python coincidence.py --lat 41.3 --lon 53.6 --min-gap 5 --max-gap 20
    python coincidence.py --lat 41.3 --lon 53.6 --start 2026-01-01 --end 2026-03-31
    python coincidence.py --lat 41.3 --lon 53.6 --probe        # show raw catalogue records

Only the Python standard library is used.

Overpass time is ESTIMATED from the granule start/end times and the latitude
of the point (accuracy about 1-2 min).  The exact time is the Scan Time
stored in the downloaded files.
"""
import argparse
import csv
import gzip
import http.client
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime, timedelta, timezone

BASE = "https://csw.gportal.jaxa.jp"                # G-Portal catalogue (since Oct 2026)
AMSR2_ID = {"L1B": "11001001", "L1R": "11001002"}   # G-Portal dataset IDs
AMSR3_ID = {"L1B": "31001001", "L1R": "31001002"}
INCLINATION = {"AMSR2": 98.19, "AMSR3": 98.06}      # orbit inclination, deg
HALF_ORBIT_MIN = (45.0, 56.0)   # a full half-orbit scene lasts ~49-51 min
PAIR_WINDOW_MIN = 100.0         # same-direction passes farther apart are not a pair
RECEIVED = 0                    # bytes received from the catalogue in this run


# ----------------------------------------------------------------- HTTP

def get_json(path, params=None, tries=4):
    global RECEIVED
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "coincidence/1.0",
                                               "Accept-Encoding": "gzip"})   # less traffic
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read()
                RECEIVED += len(raw)
                if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8"))
        except (OSError, http.client.HTTPException, ValueError,
                EOFError, zlib.error) as exc:      # network, broken reply, bad JSON
            if attempt == tries:
                sys.exit(f"G-Portal request failed: {exc}\n  {url}")
            time.sleep(5 * attempt)


# -------------------------------------------------------------- search

def parse_time(text):
    """'2023-01-01T01:21:56.94Z' -> aware UTC datetime (fraction dropped)."""
    return datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def month_chunks(start, end):
    t = start
    while t < end:
        nxt = (t.replace(day=1) + timedelta(days=32)).replace(day=1)
        yield t, min(nxt, end)
        t = min(nxt, end)


def search(dataset_id, lon, lat, half_box, start, end, label):
    """All granules of a dataset whose footprint touches the small box."""
    bbox = "%.3f,%.3f,%.3f,%.3f" % (lon - half_box, lat - half_box,
                                    lon + half_box, lat + half_box)   # W,S,E,N
    feats = []
    for t0, t1 in month_chunks(start, end):
        index = 1
        while True:
            page = get_json("/csw", {
                "service": "CSW", "version": "3.0.0", "request": "GetRecords",
                "outputFormat": "application/json",
                "datasetId": dataset_id, "bbox": bbox,
                "startTime": t0.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "endTime": t1.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "count": 100, "startIndex": index})
            got = page.get("features") or []
            feats.extend(got)
            matched = int((page.get("properties") or {}).get("numberOfRecordsMatched") or 0)
            index += len(got)
            if not got or index > matched:
                break
        print(f"  {label} {t0:%Y-%m}: {len(feats)} granules so far", flush=True)
    return feats


# ------------------------------------------------------------- passes

def overpass_time(begin, end, direction, lat, incl):
    """Time at which a half-orbit scene (pole to pole) reaches latitude lat."""
    s = math.sin(math.radians(lat)) / math.sin(math.radians(incl))
    u = math.degrees(math.asin(max(-1.0, min(1.0, s))))      # argument of latitude
    frac = (u + 90.0) / 180.0 if direction == "A" else (90.0 - u) / 180.0
    return begin + (end - begin) * frac


def to_passes(feats, sensor, lat):
    """Catalogue records -> one pass per (direction, start minute)."""
    best = {}
    skipped = 0
    for f in feats:
        p = f.get("properties") or {}
        gpp = p.get("gpp") or {}
        gid = str(p.get("identifier") or "")
        try:
            begin, end = parse_time(p["beginPosition"]), parse_time(p["endPosition"])
        except (KeyError, ValueError, TypeError):
            skipped += 1
            continue
        m = re.search(r"_\d{3}([AD])_", gid)
        if m:
            direction = m.group(1)
        else:
            direction = str(gpp.get("orbitDirection") or "")[:1].upper()
        if direction not in ("A", "D"):
            skipped += 1
            continue
        minutes = (end - begin).total_seconds() / 60.0
        full = HALF_ORBIT_MIN[0] <= minutes <= HALF_ORBIT_MIN[1]
        rec = {
            "id": gid, "dir": direction, "begin": begin, "end": end,
            "t": overpass_time(begin, end, direction, lat, INCLINATION[sensor]),
            "full": full,
            "quality": str(gpp.get("totalQualityCode") or ""),
            "url": str((p.get("product") or {}).get("fileName") or ""),
        }
        key = (direction, begin.strftime("%Y%m%d%H%M"))
        if key not in best or gid > best[key]["id"]:      # keep the latest version
            best[key] = rec
    passes = sorted(best.values(), key=lambda r: r["t"])
    if skipped:
        print(f"  {sensor}: {skipped} records skipped (no time or pass direction)")
    if passes:
        days = max(1.0, (passes[-1]["t"] - passes[0]["t"]).total_seconds() / 86400.0)
        if len(passes) / days > 3.5:
            print(f"  WARNING {sensor}: {len(passes) / days:.1f} granules per day - the "
                  "catalogue area filter looks ineffective; results would be unreliable.")
    return passes


def pair_up(p2, p3):
    pairs = []
    for a in p2:
        for b in p3:
            if a["dir"] != b["dir"]:
                continue
            gap = (b["t"] - a["t"]).total_seconds() / 60.0
            if abs(gap) <= PAIR_WINDOW_MIN:
                pairs.append((a, b, gap))
    return sorted(pairs, key=lambda x: x[0]["t"])


# --------------------------------------------------------------- main

def free_name(path):
    """path, or name_2.ext, name_3.ext ... so that an existing file is never overwritten."""
    base, ext = os.path.splitext(path)
    p, i = path, 2
    while os.path.exists(p):
        p, i = f"{base}_{i}{ext}", i + 1
    return p


def main():
    ap = argparse.ArgumentParser(description="AMSR2/AMSR3 near-simultaneous overpasses of a point")
    ap.add_argument("--lat", type=float, required=True, help="latitude, deg N")
    ap.add_argument("--lon", type=float, required=True, help="longitude, deg E")
    ap.add_argument("--start", default="2025-08-11", help="first day, UTC (default 2025-08-11)")
    ap.add_argument("--end", default=None, help="last day, UTC (default today)")
    ap.add_argument("--min-gap", type=float, default=0.0, help="smallest wanted time gap, minutes (default 0)")
    ap.add_argument("--max-gap", type=float, default=10.0, help="largest wanted time gap, minutes (default 10)")
    ap.add_argument("--level", choices=["L1B", "L1R"], default="L1B")
    ap.add_argument("--half-box", type=float, default=0.1, help="half size of the search box, deg (default 0.1)")
    ap.add_argument("--amsr3-id", default=None, help="G-Portal dataset ID of AMSR3 (default: 31001001 / 31001002)")
    ap.add_argument("--out", default="amsr2_amsr3_pairs.csv")
    ap.add_argument("--probe", action="store_true", help="print raw catalogue records for 2 days and stop")
    args = ap.parse_args()

    day = lambda s: datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    start = day(args.start)
    end = (day(args.end) if args.end else
           datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)) + timedelta(days=1)

    amsr3_id = args.amsr3_id or AMSR3_ID[args.level]
    ids = {"AMSR2": AMSR2_ID[args.level], "AMSR3": amsr3_id}
    print(f"Datasets: AMSR2 {ids['AMSR2']}, AMSR3 {ids['AMSR3']}  ({args.level})")
    print(f"Point: {args.lat} N, {args.lon} E   Period: {start:%Y-%m-%d} .. {end - timedelta(days=1):%Y-%m-%d}")

    if args.probe:
        for sensor in ("AMSR2", "AMSR3"):
            feats = search(ids[sensor], args.lon, args.lat, args.half_box,
                           start, start + timedelta(days=2), sensor)
            print(f"\n=== {sensor}: {len(feats)} granules in 2 days ===")
            for f in feats:
                p = f.get("properties") or {}
                print("  ", p.get("identifier"), p.get("beginPosition"), p.get("endPosition"))
            if feats:
                print(json.dumps(feats[0], indent=1, ensure_ascii=False)[:6000])
        return

    passes = {}
    for sensor in ("AMSR2", "AMSR3"):
        feats = search(ids[sensor], args.lon, args.lat, args.half_box, start, end, sensor)
        passes[sensor] = to_passes(feats, sensor, args.lat)
        print(f"  {sensor}: {len(passes[sensor])} overpasses")

    pairs = pair_up(passes["AMSR2"], passes["AMSR3"])
    fmt = "%Y-%m-%d %H:%M"
    out = free_name(args.out)                # never overwrite an earlier result
    with open(out, "x", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["date_utc", "pass", "amsr2_utc", "amsr3_utc", "gap_min_amsr3_minus_amsr2",
                    "close", "note", "amsr2_quality", "amsr3_quality",
                    "amsr2_granule", "amsr3_granule", "amsr2_file", "amsr3_file"])
        close = []
        for a, b, gap in pairs:
            note = "" if (a["full"] and b["full"]) else "partial scene: time estimate unreliable"
            is_close = args.min_gap <= abs(gap) <= args.max_gap
            if is_close:
                close.append((a, b, gap, note))
            w.writerow([a["t"].strftime("%Y-%m-%d"),
                        "day (asc)" if a["dir"] == "A" else "night (desc)",
                        a["t"].strftime(fmt), b["t"].strftime(fmt), f"{gap:+.1f}",
                        "yes" if is_close else "no", note, a["quality"], b["quality"],
                        a["id"], b["id"], a["url"], b["url"]])

    print(f"\n{len(pairs)} same-direction pairs, {len(close)} with a gap of {args.min_gap:g}-{args.max_gap:g} min:")
    for a, b, gap, note in close:
        print(f"  {a['t']:%Y-%m-%d}  {'day  ' if a['dir'] == 'A' else 'night'}  "
              f"AMSR2 {a['t']:%H:%M}  AMSR3 {b['t']:%H:%M}  gap {gap:+5.1f} min  {note}")
    print(f"\nAll pairs written to {out}  (catalogue traffic {RECEIVED / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
