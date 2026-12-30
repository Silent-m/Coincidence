#!/usr/bin/env python3
"""
gmi_search.py - GMI (GPM Core Observatory) passes over an area, and their time
gap to the AMSR2 / AMSR3 pairs found by coincidence.py.

Search only: no login, no download. The catalogue of JAXA (G-Portal, default) or
NASA (CMR, --source nasa) lists the GMI orbit files whose outline touches the
area. Each file holds one orbit (~93 min), starting at the southernmost point
(65 S). NASA gives the outline as a chain of small areas along the orbit; JAXA
gives one outline of the whole orbit, which is cut into such areas here. L1C
(--product 1C) is found only at NASA. From the areas that touch the area the script takes the
direction (northwards = ascending, southwards = descending) and the part of
the area covered (rough); the time over the area is ESTIMATED from the file's
start and end times and the latitude of the area centre (to be checked
against the scan times inside a file). GPM's orbit is not sun-synchronous, so
GMI passes at a different hour each day.

With --pairs, each pass is compared with the AMSR2 / AMSR3 pairs of a pairs CSV
(written by coincidence.py): the pair whose two times are both nearest, and
"match" if GMI is within --max-gap minutes of both.

Usage (PowerShell):
    python gmi_search.py --box 52.3 55.2 40.2 42.7 --start 2025-09-01 --end 2025-10-31
    python gmi_search.py --box 52.3 55.2 40.2 42.7 --start 2025-09-01 --end 2025-10-31 --pairs amsr2_amsr3_pairs.csv --all-pairs
    python gmi_search.py --circle 53.6 41.3 60 --min-cover 100 --product 1C --source nasa

Writes a CSV (default gmi_passes_<start>_<end>.csv in results/gmi_passes);
an existing file is never overwritten.
"""
import argparse
import csv
import math
from datetime import datetime, timedelta, timezone

import earthaccess

import coincidence
import paths
from coincidence import Area, free_name, inside_flags, make_grid, outline_rings, parse_time, unit
from icesat2 import nearest_pair, read_pairs
from ir_search import info

PRODUCTS = {"1B": "GPM_1BGMI", "1C": "GPM_1CGPMGMI"}  # NASA: L1B Tb; L1C common-calibrated Tc
JAXA_L1B = "12011000"           # G-Portal dataset ID of GMI L1B
BOOST = datetime(2023, 11, 8, tzinfo=timezone.utc)  # orbit raised: wider swath since then
WIDEN_KM = 35.0                 # JAXA's outline is about this much too narrow on each side since then
MAX_WIDTH_KM = 1500.0           # JAXA outline: the two edges are never farther apart (swath ~900 km)
INCLINATION = 65.0              # GPM Core Observatory orbit, deg
ORBIT_MIN = (90.0, 96.0)        # a full orbit file lasts ~93 min
NEAR_DEG = 30.0                 # only outline areas whose centre is closer than this are tested
MARGIN = timedelta(hours=2)     # longer than one orbit: finds files that run past midnight


def beyond(p, q, km):
    """Point km farther out than p, seen from the opposite point q (lon, lat)."""
    a, b = unit(*p), unit(*q)
    k = sum(x * y for x, y in zip(a, b))
    out = [k * x - y for x, y in zip(a, b)]          # direction away from q, at p
    r = math.sqrt(sum(x * x for x in out)) or 1.0
    d = km / coincidence.R_EARTH
    v = [math.cos(d) * x + math.sin(d) * y / r for x, y in zip(a, out)]
    return math.degrees(math.atan2(v[1], v[0])), math.degrees(math.asin(max(-1.0, min(1.0, v[2]))))


def cut_outline(ring, widen=0.0):
    """JAXA's outline of a whole orbit -> small areas along the orbit, in time order.
    The outline runs along one edge of the swath and back along the other, so point i
    lies opposite point s - i; s is the sum for which the edges are closest on average.
    Both edges are moved outwards by widen km. [] if the outline does not have this form."""
    v = [unit(x, y) for x, y in ring]
    if len(v) > 1 and v[0] == v[-1]:
        v, ring = v[:-1], ring[:-1]
    n = len(v)
    if n < 40:
        return []
    best = None
    for s in range(n - n // 10, n):
        half = (s - 1) // 2
        d = [math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(v[i], v[s - i])))))
             for i in range(s - n + 1, half)]
        if best is None or sum(d) / len(d) < best[0]:
            best = (sum(d) / len(d), max(d), s, half)
    _, widest, s, half = best
    if widest * coincidence.R_EARTH > MAX_WIDTH_KM:
        return []
    pairs = [(ring[i], ring[s - i]) for i in range(s - n + 1, half + 1)]
    if widen:
        pairs = [(beyond(p, q, widen), beyond(q, p, widen)) for p, q in pairs]
    return [[a, c, d, b] for (a, b), (c, d) in zip(pairs, pairs[1:])]


def jaxa_files(area, d0, d1, check=lambda: None):
    """GMI L1B orbit files in JAXA's catalogue, newest version of each orbit:
    [(begin, end, name, version, size in MB, small areas)]; and the number skipped.
    check: see coincidence.get_json."""
    start = datetime(d0.year, d0.month, d0.day, tzinfo=timezone.utc)
    end = datetime(d1.year, d1.month, d1.day, tzinfo=timezone.utc) + timedelta(days=1)
    W, E, S, N = area.bbox
    feats, best, skipped = [], {}, 0
    for t0, t1 in coincidence.month_chunks(start, end):
        feats += coincidence.get_records(JAXA_L1B, "%.3f,%.3f,%.3f,%.3f" % (W, S, E, N),
                                         t0 - MARGIN, t1 + MARGIN, check)
        print(f"  GMI {t0:%Y-%m}: {len(feats)} granules so far", flush=True)
    for f in feats:
        p = f.get("properties") or {}
        orbit, _, version = str(p.get("identifier") or "").rpartition("_")
        if orbit and (orbit not in best or version > best[orbit][0]):
            best[orbit] = (version, f, p)
        elif not orbit:
            skipped += 1
    files = []
    for orbit, (version, f, p) in best.items():
        prod = p.get("product") or {}
        name = str(prod.get("fileName") or "").rsplit("/", 1)[-1] or f"{orbit}_{version}"
        try:
            begin, stop = parse_time(p["beginPosition"]), parse_time(p["endPosition"])
            mb = round(int(prod["size"]) / 1e6, 1) if prod.get("size") else ""
        except (KeyError, TypeError, ValueError):
            skipped += 1
            continue
        rings = outline_rings(f) or []
        areas = cut_outline(rings[0], WIDEN_KM if begin >= BOOST else 0.0) if len(rings) == 1 else []
        files.append((begin, stop, name, version, mb, areas))
    return files, skipped


def nasa_files(area, d0, d1, short, version):
    """The same list from NASA's catalogue."""
    W, E, S, N = area.bbox
    files, skipped = [], 0
    for gr in earthaccess.search_data(short_name=short, version=version, bounding_box=(W, S, E, N),
                                      temporal=(f"{d0}T00:00:00Z", f"{d1}T23:59:59Z")):
        r = gr["umm"].get("TemporalExtent", {}).get("RangeDateTime", {})
        try:
            begin, stop = parse_time(r["BeginningDateTime"]), parse_time(r["EndingDateTime"])
        except (KeyError, ValueError):
            skipped += 1
            continue
        _, _, mb, ver, name = info(gr)
        files.append((begin, stop, name.split(":")[-1], ver, mb, outline_areas(gr)))
    return files, skipped


def outline_areas(granule):
    """NASA: the small areas along the orbit, in time order: list of rings [(lon, lat), ...]."""
    geo = (granule["umm"].get("SpatialExtent", {}).get("HorizontalSpatialDomain", {})
           .get("Geometry", {}))
    out = []
    for poly in geo.get("GPolygons", []):
        pts = [(float(p["Longitude"]), float(p["Latitude"]))
               for p in poly.get("Boundary", {}).get("Points", [])]
        if len(pts) >= 3:
            out.append(pts)
    return out


def centre_of(ring):
    """Middle of a ring on the globe (unit vector); works across the date line."""
    v = [sum(c) for c in zip(*(unit(x, y) for x, y in ring))]
    r = math.sqrt(sum(c * c for c in v)) or 1.0
    return [c / r for c in v]


def gmi_time(begin, end, lat, ascending):
    """Time over latitude lat of an orbit file that starts at the southernmost point."""
    s = math.sin(math.radians(lat)) / math.sin(math.radians(INCLINATION))
    u = math.degrees(math.asin(max(-1.0, min(1.0, s))))    # orbit angle from the equator
    if not ascending:
        u = 180.0 - u
    return begin + (end - begin) * ((u + 90.0) / 360.0)


def half_near(rings, area, ascending):
    """The small areas of one half of the orbit (going north or south) near the area."""
    c0, n = unit(*area.centre), len(rings)
    return [r for i, r in enumerate(rings) if ((i + 0.5) / n < 0.5) == ascending
            and sum(a * b for a, b in zip(c0, centre_of(r))) > math.cos(math.radians(NEAR_DEG))]


def passes_in(rings, area, grid):
    """One pass per direction in which the orbit covers part of the area:
    [(ascending, part of the area covered 0..1)]; [] if it touches only the area's box
    outside the area; None if the catalogue gives no outline."""
    if not rings:
        return None
    c0 = unit(*area.centre)
    dist = [math.degrees(math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(c0, centre_of(r)))))))
            for r in rings]
    n = len(rings)
    flags_by_dir = {}                     # True = ascending -> union of covered test points
    for i, ring in enumerate(rings):
        if dist[i] > NEAR_DEG:
            continue
        flags = inside_flags([ring], grid)
        if not flags or not any(flags):
            continue
        asc = (i + 0.5) / n < 0.5         # first half of the orbit: going north
        old = flags_by_dir.get(asc)
        flags_by_dir[asc] = flags if old is None else [a or b for a, b in zip(old, flags)]
    return [(asc, sum(f) / len(f)) for asc, f in flags_by_dir.items()]


def main():
    ap = argparse.ArgumentParser(description="GMI passes over an area, matched to AMSR2/AMSR3 pairs")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--box", nargs=4, type=float, metavar=("W", "E", "S", "N"), help="area box, degrees")
    g.add_argument("--circle", nargs=3, type=float, metavar=("LON", "LAT", "KM"),
                   help="area circle: centre (degrees) and radius (km)")
    ap.add_argument("--start", default="2025-08-11", help="first day, UTC (default 2025-08-11)")
    ap.add_argument("--end", default=None, help="last day, UTC (default today)")
    ap.add_argument("--source", choices=["jaxa", "nasa"], default="jaxa",
                    help="catalogue to search: jaxa = G-Portal (default), nasa = CMR")
    ap.add_argument("--product", choices=list(PRODUCTS), default="1B",
                    help="1B = L1B brightness temperature (default), 1C = L1C common calibration")
    ap.add_argument("--version", default="08",
                    help="NASA only: product version (default 08); JAXA: always the newest")
    ap.add_argument("--min-cover", type=float, default=0.0,
                    help="smallest part of the area inside the orbit outline, %% (0-100, default 0)")
    ap.add_argument("--pairs", default=None, help="pairs CSV written by coincidence.py (optional)")
    ap.add_argument("--all-pairs", action="store_true",
                    help="use all pairs in the CSV, not only those marked close=yes")
    ap.add_argument("--max-gap", type=float, default=90.0,
                    help="largest gap between GMI and EACH AMSR for a match, minutes (default 90)")
    ap.add_argument("--out", default=None, help="CSV (default gmi_passes_<start>_<end>.csv)")
    args = ap.parse_args()
    if not 0 <= args.min_cover <= 100:
        ap.error("--min-cover must be 0-100")
    if args.source == "jaxa" and args.product == "1C":
        ap.error("no GMI L1C found in JAXA's catalogue: add --source nasa")
    try:
        area = Area(circle=args.circle) if args.circle else Area(box=args.box)
        if not area.one_box():
            raise ValueError(coincidence.NO_BOX)
    except ValueError as e:
        ap.error(str(e))

    try:
        d0 = datetime.strptime(args.start, "%Y-%m-%d").date()
        d1 = (datetime.strptime(args.end, "%Y-%m-%d").date() if args.end
              else datetime.now(timezone.utc).date())
    except ValueError:
        ap.error("dates must look like 2025-09-18")
    if d1 < d0:
        ap.error("the last day (--end, default today) is before the first day (--start)")
    pairs = []
    if args.pairs:
        pairs = read_pairs(paths.find(args.pairs, "pairs"), args.all_pairs)
        print(f"{len(pairs)} AMSR2/AMSR3 pairs read from {args.pairs}"
              f" ({'all' if args.all_pairs else 'close=yes only'})")

    rows = find_passes(area, d0, d1, args.source, args.product, args.version, args.min_cover,
                       pairs, args.max_gap)
    out = write_passes(args.out or f"gmi_passes_{d0:%Y%m%d}_{d1:%Y%m%d}.csv", rows)
    n_match = sum(r["match"] == "yes" for r in rows)
    print(f"\n{len(rows)} GMI pass(es)"
          + (f", {n_match} within {args.max_gap:g} min of both AMSR2 and AMSR3" if pairs else "")
          + f".\nWritten to {out}\nTimes are estimates from the orbit file times (about 1-2 min).")


def find_passes(area, d0, d1, source="jaxa", product="1B", version="08", min_cover=0.0,
                pairs=(), max_gap=90.0):
    """Search the catalogue and list the passes over the area on the days d0 .. d1 (dates):
    one dict per pass (the columns of the CSV), in time order. pairs: from read_pairs.
    Stops (SystemExit) if JAXA's catalogue fails; NASA's library raises its own errors."""
    if source == "jaxa":
        short = "GMI L1B (JAXA)"
        print(f"Area: {area.text()}   Period: {d0} .. {d1}   {short}, newest version", flush=True)
        files, skipped = jaxa_files(area, d0, d1)
    else:
        short = PRODUCTS[product]
        print(f"Area: {area.text()}   Period: {d0} .. {d1}   {short} v{version} (NASA)", flush=True)
        files, skipped = nasa_files(area, d0, d1, short, version)
    print(f"{len(files)} orbit file(s) touch the area's box")

    grid = make_grid(area)
    rows, outside, low, other_day = [], 0, 0, 0
    for begin, end, name, ver, mb, rings in files:
        found = passes_in(rings, area, grid)
        if found is None:
            skipped += 1
            continue
        if not found:
            outside += 1
            continue
        minutes = (end - begin).total_seconds() / 60.0
        note = "" if ORBIT_MIN[0] <= minutes <= ORBIT_MIN[1] else "partial orbit: time estimate unreliable"
        for asc, cover in found:
            t = gmi_time(begin, end, area.centre[1], asc)
            if not d0 <= t.date() <= d1:
                other_day += 1
                continue
            if cover * 100 < min_cover:
                low += 1
                continue
            row = {"gmi_utc": t.strftime("%Y-%m-%d %H:%M"), "gmi_dir": "asc" if asc else "desc",
                   "cover_pct": f"{cover * 100:.0f}", "match": "", "amsr2_utc": "", "amsr3_utc": "",
                   "gap_min_gmi_minus_amsr2": "", "gap_min_gmi_minus_amsr3": "",
                   "gap_min_amsr3_minus_amsr2": "", "note": note, "product": short, "version": ver,
                   "size_mb": mb, "gmi_granule": name, "amsr2_granule": "", "amsr3_granule": "",
                   "area": area.text()}
            if pairs:
                worst, p, g2, g3 = nearest_pair(t, pairs)
                row.update(match="yes" if worst <= max_gap else "no",
                           amsr2_utc=p["amsr2_utc"], amsr3_utc=p["amsr3_utc"],
                           gap_min_gmi_minus_amsr2=f"{g2:+.1f}", gap_min_gmi_minus_amsr3=f"{g3:+.1f}",
                           gap_min_amsr3_minus_amsr2=p["gap_min_amsr3_minus_amsr2"],
                           amsr2_granule=p["amsr2_granule"], amsr3_granule=p["amsr3_granule"])
            rows.append((t, row))
    rows.sort(key=lambda x: x[0])
    if skipped:
        print(f"  {skipped} file(s) skipped (no time or no usable outline in the catalogue)")
    if outside:
        print(f"  {outside} file(s) touch only the area's box, not the area itself")
    if other_day:
        print(f"  {other_day} pass(es) left out: before the first or after the last day")
    if low:
        print(f"  {low} pass(es) left out: less than {min_cover:g} % of the area inside the outline")

    for t, r in rows:
        line = f"  {r['gmi_utc']}  {r['gmi_dir']:4s}  cover {r['cover_pct']:>3s} %"
        if pairs:
            line += (f"  nearest pair {r['amsr2_utc']}  gaps {float(r['gap_min_gmi_minus_amsr2']):+.0f}"
                     f" / {float(r['gap_min_gmi_minus_amsr3']):+.0f} min"
                     f"{'  MATCH' if r['match'] == 'yes' else ''}")
        print(line + (f"  ({r['note']})" if r["note"] else ""))

    return [r for _, r in rows]


def write_passes(name, rows):
    """Write the passes to a new CSV (name, or name with _2, _3 ...). Returns its path."""
    out = free_name(paths.new(name, "gmi_passes"))
    with open(out, "x", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["gmi_utc"])
        w.writeheader()
        w.writerows(rows)
    return out


if __name__ == "__main__":
    main()
