#!/usr/bin/env python3
"""
icesat2.py - ICESat-2 crossings of a point, compared with the AMSR2/AMSR3
pairs found by coincidence.py.  Two products (--product):
    ATL13  inland water surface, one value per along-track segment (default)
    ATL24  coastal/nearshore bathymetry, classified photons: water surface
           (class 41) and BOTTOM (class 40); n_bottom counts bottom photons

1. NASA's CMR catalogue (no account needed) lists the granules that have
   data in a small box around the point.
2. From each granule only latitude, longitude and delta_time of the six
   beams (plus the photon class for ATL24) are read over HTTPS; the file
   itself is NOT downloaded.
3. Crossing time = median time of the points inside the box (exact).
4. Each crossing is compared with every AMSR2/AMSR3 pair in the pairs CSV;
   the nearest pair and both time gaps are written to a CSV file.
   Crossings already read are kept in icesat2_cache.json, so a second run
   (other --max-gap, --all-pairs ...) reads nothing again and needs no login.
5. Future crossings are PREDICTED (--predict-days): each ICESat-2 track repeats
   every 90 d 19 h 39 min 56 s (measured over KBG, residuals < 30 s), the
   AMSR2/AMSR3 pairs every 48 days (AMSR3 drifts ~1 min earlier per 48 days).
   Tracks never seen in the observed period (e.g. always cloudy) are missed.

Usage (PowerShell):
    pip install earthaccess h5py
    python icesat2.py --lat 41.3 --lon 53.6 --pairs kbg_amsr2_amsr3_pairs.csv
    python icesat2.py --lat 41.3 --lon 53.6 --pairs kbg_amsr2_amsr3_pairs.csv --max-gap 60 --all-pairs
    python icesat2.py --lat 41.3 --lon 53.6 --pairs kbg_amsr2_amsr3_pairs.csv --product ATL24

A NASA Earthdata login (https://urs.earthdata.nasa.gov) is needed for step 2.
User name and password are asked at run time and not stored (they are taken
from EARTHDATA_USERNAME / EARTHDATA_PASSWORD or ~/_netrc if those exist).
The login token is sent only to https hosts under nasa.gov.
"""
import argparse
import csv
import json
import os
import posixpath
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone

import aiohttp
import earthaccess
import numpy as np
import h5py

import paths

BEAMS = ("gt1l", "gt1r", "gt2l", "gt2r", "gt3l", "gt3r")
PRODUCTS = {            # latitude, longitude, time variable; default version
    "ATL13": ("segment_lat", "segment_lon", "delta_time", "007"),
    "ATL24": ("lat_ph", "lon_ph", "delta_time", "003"),
}
BOTTOM = 40             # ATL24 class_ph: 40 = bathymetry (bottom), 41 = sea surface
# delta_time = GPS seconds since 2018-01-01T00:00:00 UTC; no leap second
# has been added since 2017, so adding it to that date gives UTC directly.
ATLAS_EPOCH = datetime(2018, 1, 1, tzinfo=timezone.utc)
SPLIT_MIN = 10.0        # in-box segments farther apart in time are separate crossings
BLOCK = 256 * 1024      # bytes fetched per remote read (small = less traffic, more requests)
MAX_BLOCKS = 4096       # blocks kept in memory per file, so that no block is fetched twice
BLOCK_TRIES = 3         # attempts per block
REPEAT_IS2 = timedelta(days=90, hours=19, minutes=39, seconds=56)  # ICESat-2 track repeat
REPEAT_AMSR = timedelta(days=48)    # AMSR2/AMSR3 pair pattern repeat
TRACK_TOL_S = 600       # same track if off the repeat by less than this, seconds
RUN_GAP = 1000          # in-band points farther apart in index are read separately
CACHE = paths.kept("icesat2_cache.json", "icesat2")  # crossings already read, per granule and box
TIMEOUT = aiohttp.ClientTimeout(total=60)   # per request (one block); library default is 300 s
TRIES = 2               # attempts per granule


# ---------------------------------------------------------- AMSR pairs

def read_pairs(path, all_pairs):
    """Pairs CSV of coincidence.py -> list of dicts with aware UTC times."""
    t = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    pairs = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            if all_pairs or row["close"] == "yes":
                row["t2"], row["t3"] = t(row["amsr2_utc"]), t(row["amsr3_utc"])
                pairs.append(row)
    return pairs


# ------------------------------------------------------------ crossings

def crossings_in_file(fobj, lat, lon, half_box, product="ATL13"):
    """Remote ATL13/ATL24 file -> (crossings of the box, one per pass; note).
    The note says where the file's points are when none is in the box."""
    v_lat, v_lon, v_time, _ = PRODUCTS[product]
    s, n, w, e = lat - half_box, lat + half_box, lon - half_box, lon + half_box
    t, la, bm, bot = [], [], [], []           # time, latitude, beam number, is bottom
    n_all, near = 0, None                     # points in the file; latitude nearest to the point
    with h5py.File(fobj, "r") as f:
        if not any(f"{beam}/{v_lat}" in f for beam in BEAMS):
            raise RuntimeError(f"no '{v_lat}' in any beam group; the file contains {list(f)}")
        for k, beam in enumerate(BEAMS):
            if f"{beam}/{v_lat}" not in f:
                continue
            lat_all = f[f"{beam}/{v_lat}"][:]
            if lat_all.size:
                n_all += lat_all.size
                c = float(lat_all[np.abs(lat_all - lat).argmin()])
                if near is None or abs(c - lat) < abs(near - lat):
                    near = c
            idx = np.nonzero((lat_all >= s) & (lat_all <= n))[0]
            if idx.size == 0:
                continue
            # A granule crosses the latitude band several times (once per half
            # orbit).  Each crossing is read separately: longitude first, time
            # (and photon class) only where the longitude is inside the box.
            for run in np.split(idx, np.nonzero(np.diff(idx) > RUN_GAP)[0] + 1):
                i0, i1 = run[0], run[-1] + 1
                lo = f[f"{beam}/{v_lon}"][i0:i1]
                ok = (lat_all[i0:i1] >= s) & (lat_all[i0:i1] <= n) & (lo >= w) & (lo <= e)
                if not ok.any():
                    continue
                t.append(f[f"{beam}/{v_time}"][i0:i1][ok])
                la.append(lat_all[i0:i1][ok])
                bm.append(np.full(t[-1].size, k))
                bot.append(f[beam + "/class_ph"][i0:i1][ok] == BOTTOM if product == "ATL24"
                           else np.zeros(t[-1].size, bool))
    if not t:
        return [], (f"; the file has {n_all} points, nearest latitude {near:.2f}" if n_all
                    else "; the file has no points")
    t, la, bm, bot = (np.concatenate(x) for x in (t, la, bm, bot))
    order = np.argsort(t, kind="stable")
    t, la, bm, bot = t[order], la[order], bm[order], bot[order]

    out = []
    for g in np.split(np.arange(t.size), np.nonzero(np.diff(t) > SPLIT_MIN * 60)[0] + 1):
        main = la[g][bm[g] == np.bincount(bm[g]).argmax()]      # beam with most points
        out.append({
            "t": ATLAS_EPOCH + timedelta(seconds=float(np.median(t[g]))),
            "dir": "asc" if main[-1] >= main[0] else "desc",
            "beams": " ".join(BEAMS[k] for k in np.unique(bm[g])),
            "n": int(g.size),
            "n_bottom": int(bot[g].sum()),
        })
    return out, ""


def data_url(granule):
    """HTTPS link of the .h5 file.  Only a NASA host is accepted, because the
    Earthdata login token is sent with every request to it."""
    for u in granule.data_links(access="external"):
        p = urllib.parse.urlsplit(u)
        if p.scheme == "https" and (p.hostname or "").endswith(".nasa.gov") and p.path.endswith(".h5"):
            return u
    return None


def open_remote(fs, url, block_kb):
    """Open a remote file for partial reading.  A block that fails (e.g. a
    timeout) is asked for again alone, instead of reading the whole file again."""
    fobj = fs.open(url, "rb", cache_type="blockcache", block_size=block_kb * 1024,
                   cache_options={"maxblocks": MAX_BLOCKS})
    fetch = fobj.cache.fetcher

    def patient(start, end):
        for attempt in range(1, BLOCK_TRIES + 1):
            try:
                return fetch(start, end)
            except Exception as exc:
                if attempt == BLOCK_TRIES:
                    raise
                print(f"    block asked again ({type(exc).__name__})", flush=True)

    fobj.cache.fetcher = patient
    return fobj


def free_name(path):
    """path, or name_2.ext, name_3.ext ... so that an existing file is never overwritten."""
    base, ext = os.path.splitext(path)
    p, i = path, 2
    while os.path.exists(p):
        p, i = f"{base}_{i}{ext}", i + 1
    return p


def load_cache():
    """Crossings already read; {} only if there is no cache file yet. A file that is there
    but cannot be read stops the run: going on would replace it with an empty one."""
    try:
        with open(CACHE, encoding="utf-8") as fh:
            cache = json.load(fh)
        if not isinstance(cache, dict):
            raise ValueError("not a cache file")
        return cache
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        sys.exit(f"The cache file cannot be read ({type(exc).__name__}: {exc}):\n  {CACHE}\n"
                 "Close the program that uses it and try again. If it is damaged, rename it.")


def save_cache(cache):
    """Write the cache to a temporary file, then swap it in: a run stopped in
    the middle of writing cannot leave a broken (and so lost) cache."""
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(cache, fh, indent=1)
    os.replace(CACHE + ".tmp", CACHE)


def nearest_pair(t, pairs):
    """Pair whose AMSR2 and AMSR3 times are both closest to t (minimax gap)."""
    best = None
    for p in pairs:
        g2 = (t - p["t2"]).total_seconds() / 60.0
        g3 = (t - p["t3"]).total_seconds() / 60.0
        if best is None or max(abs(g2), abs(g3)) < best[0]:
            best = (max(abs(g2), abs(g3)), p, g2, g3)
    return best


# ------------------------------------------------------------ prediction

def predict_crossings(crossings, until):
    """Observed crossings -> future ones, by the repeat of each track."""
    tracks = []                               # latest observed crossing of each track
    for c in sorted(crossings, key=lambda c: c["t"]):
        for i, last in enumerate(tracks):
            k = round((c["t"] - last["t"]) / REPEAT_IS2)
            if k > 0 and abs((c["t"] - last["t"] - k * REPEAT_IS2).total_seconds()) < TRACK_TOL_S:
                tracks[i] = c
                break
        else:
            tracks.append(c)
    newest = max(c["t"] for c in crossings)   # before it, a missing crossing was not measured
    out = []
    for last in tracks:
        t = last["t"] + REPEAT_IS2
        while t <= until:
            if t > newest:
                out.append({"t": t, "dir": last["dir"]})
            t += REPEAT_IS2
    return sorted(out, key=lambda c: c["t"])


def predict_pairs(pairs, until):
    """Pairs of the last 48 observed days, shifted forward by 48-day steps."""
    last = max(p["t2"] for p in pairs)
    base = [p for p in pairs if p["t2"] > last - REPEAT_AMSR]
    out, k = [], 1
    while last + (k - 1) * REPEAT_AMSR <= until:
        for p in base:
            q = dict(p, t2=p["t2"] + k * REPEAT_AMSR, t3=p["t3"] + k * REPEAT_AMSR,
                     amsr2_granule="predicted", amsr3_granule="predicted")
            q["amsr2_utc"] = q["t2"].strftime("%Y-%m-%d %H:%M")
            q["amsr3_utc"] = q["t3"].strftime("%Y-%m-%d %H:%M")
            out.append(q)
        k += 1
    return out


# --------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="ICESat-2 ATL13/ATL24 crossings matched to AMSR2/AMSR3 pairs")
    ap.add_argument("--lat", type=float, required=True, help="latitude, deg N")
    ap.add_argument("--lon", type=float, required=True, help="longitude, deg E")
    ap.add_argument("--pairs", required=True, help="pairs CSV written by coincidence.py")
    ap.add_argument("--start", default="2025-08-11", help="first day, UTC (default 2025-08-11)")
    ap.add_argument("--end", default=None, help="last day, UTC (default today)")
    ap.add_argument("--max-gap", type=float, default=90.0,
                    help="largest gap between ICESat-2 and EACH AMSR, minutes (default 90)")
    ap.add_argument("--all-pairs", action="store_true",
                    help="use all pairs in the CSV, not only those marked close=yes")
    ap.add_argument("--half-box", type=float, default=0.1, help="half size of the box, deg (default 0.1)")
    ap.add_argument("--product", choices=list(PRODUCTS), default="ATL13",
                    help="ATL13 = inland water surface (default), ATL24 = bathymetry photons")
    ap.add_argument("--version", default=None, help="product version (default 007 for ATL13, 003 for ATL24)")
    ap.add_argument("--predict-days", type=int, default=365,
                    help="predict crossings up to this many days after today (default 365, 0 = off)")
    ap.add_argument("--block-kb", type=int, default=BLOCK // 1024,
                    help="size of one remote read, KiB (default 256); smaller = less over-reading, more requests")
    ap.add_argument("--out", default=None,
                    help="CSV (default icesat2_crossings.csv for ATL13, icesat2_atl24_crossings.csv for ATL24)")
    args = ap.parse_args()
    atl24 = args.product == "ATL24"
    version = args.version or PRODUCTS[args.product][3]
    out = paths.new(args.out or ("icesat2_atl24_crossings.csv" if atl24 else "icesat2_crossings.csv"),
                    "icesat2")

    pairs = read_pairs(paths.find(args.pairs, "pairs"), args.all_pairs)
    print(f"{len(pairs)} AMSR2/AMSR3 pairs read from {args.pairs}"
          f" ({'all' if args.all_pairs else 'close=yes only'})")
    if not pairs:
        sys.exit("No pairs to compare with - check the CSV or use --all-pairs.")

    end = args.end or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    b = args.half_box
    granules = earthaccess.search_data(
        short_name=args.product, version=version,
        bounding_box=(args.lon - b, args.lat - b, args.lon + b, args.lat + b),
        temporal=(args.start + "T00:00:00Z", end + "T23:59:59Z"))
    print(f"{len(granules)} {args.product} v{version} granules with data near {args.lat} N, {args.lon} E")
    if not granules:
        return

    links = [u for u in map(data_url, granules) if u]
    if len(links) < len(granules):
        print(f"  {len(granules) - len(links)} granules skipped: no https link on a NASA host")
    cache = load_cache()
    box = f"|{args.lat}|{args.lon}|{args.half_box}"
    names = [posixpath.basename(urllib.parse.urlsplit(u).path) for u in links]
    fs = None
    if any(name + box not in cache for name in names):
        earthaccess.login(persist=False)      # asks for user name / password; nothing is stored
        fs = earthaccess.get_fsspec_https_session()
        fs.client_kwargs["timeout"] = TIMEOUT

    rows, observed = [], []
    for name, url in zip(names, links):
        if name + box in cache:
            found = [dict(c, t=datetime.fromisoformat(c["t"])) for c in cache[name + box]]
            info, note = "  (cached)", ""
        else:
            for attempt in range(1, TRIES + 1):
                try:
                    with open_remote(fs, url, args.block_kb) as fobj:
                        found, note = crossings_in_file(fobj, args.lat, args.lon, args.half_box,
                                                        args.product)
                        read_mb = getattr(fobj.cache, "total_requested_bytes", 0) / 1e6
                    break
                except Exception as exc:           # network / login / file problems
                    print(f"  {name}: attempt {attempt} of {TRIES} FAILED ({type(exc).__name__}: {exc})")
            else:
                continue                           # not cached, so the next run tries it again
            info = f"  ({read_mb:.1f} MB read)" if read_mb else ""
            cache[name + box] = [dict(c, t=c["t"].isoformat()) for c in found]
            save_cache(cache)      # after every granule: an interrupted run keeps its work
        if not found:
            print(f"  {name}: no data inside the box{note}{info}")
        observed += found
        for c in found:
            worst, p, g2, g3 = nearest_pair(c["t"], pairs)
            match = worst <= args.max_gap
            bottom = f" ({c['n_bottom']} bottom)" if atl24 else ""
            print(f"  {name}: {c['t']:%Y-%m-%d %H:%M} {c['dir']:4s} {c['n']:6d} points{bottom}"
                  f"  nearest pair {p['amsr2_utc']}  gaps {g2:+.0f} / {g3:+.0f} min"
                  f"{'  MATCH' if match else ''}{info}")
            rows.append(["observed", c["t"].strftime("%Y-%m-%d %H:%M:%S"), c["dir"], c["beams"], c["n"],
                         c["n_bottom"] if atl24 else "", "yes" if match else "no", p["amsr2_utc"], p["amsr3_utc"],
                         f"{g2:+.1f}", f"{g3:+.1f}", p["gap_min_amsr3_minus_amsr2"],
                         name, p["amsr2_granule"], p["amsr3_granule"]])

    n_obs = len(rows)
    if args.predict_days > 0 and observed:
        until = datetime.now(timezone.utc) + timedelta(days=args.predict_days)
        all_pairs = pairs + predict_pairs(pairs, until)
        print(f"\nPredicted crossings up to {until:%Y-%m-%d}:")
        for c in predict_crossings(observed, until):
            worst, p, g2, g3 = nearest_pair(c["t"], all_pairs)
            match = worst <= args.max_gap
            if match:
                print(f"  {c['t']:%Y-%m-%d %H:%M} {c['dir']:4s}  AMSR2 {p['amsr2_utc'][11:]}"
                      f"  AMSR3 {p['amsr3_utc'][11:]}  gaps {g2:+.0f} / {g3:+.0f} min  MATCH")
            rows.append(["predicted", c["t"].strftime("%Y-%m-%d %H:%M:%S"), c["dir"], "", "", "",
                         "yes" if match else "no", p["amsr2_utc"], p["amsr3_utc"],
                         f"{g2:+.1f}", f"{g3:+.1f}", p["gap_min_amsr3_minus_amsr2"],
                         "", p["amsr2_granule"], p["amsr3_granule"]])

    out = free_name(out)                     # never overwrite an earlier result
    with open(out, "x", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["status", "icesat2_utc", "icesat2_dir", "beams", "n_points", "n_bottom", "match",
                    "amsr2_utc", "amsr3_utc", "gap_min_icesat2_minus_amsr2",
                    "gap_min_icesat2_minus_amsr3", "gap_min_amsr3_minus_amsr2",
                    "icesat2_granule", "amsr2_granule", "amsr3_granule"])
        w.writerows(rows)

    n_match = sum(r[6] == "yes" for r in rows[:n_obs])
    n_pred = sum(r[6] == "yes" for r in rows[n_obs:])
    print(f"\n{n_obs} observed crossings, {n_match} within {args.max_gap:g} min of both AMSR2 and AMSR3;"
          f"\n{len(rows) - n_obs} predicted crossings, {n_pred} within {args.max_gap:g} min."
          f"\nWritten to {out}")


if __name__ == "__main__":
    main()
