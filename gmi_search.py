#!/usr/bin/env python3
"""
gmi_search.py - GMI (GPM Core Observatory) passes over an area, and their time
gap to the AMSR2 / AMSR3 pairs found by coincidence.py.

Search only: no login, no download. NASA's catalogue (CMR) lists the GMI orbit
files whose outline touches the area. Each file holds one orbit (~93 min),
starting at the southernmost point (65 S); its outline is a chain of small
areas along the orbit. From the areas that touch the area the script takes the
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
    python gmi_search.py --circle 53.6 41.3 60 --min-cover 100 --product 1C

Writes a CSV (default gmi_passes_<start>_<end>.csv in results/gmi_passes);
an existing file is never overwritten.
"""
import argparse
import csv
import math
from datetime import datetime, timedelta, timezone

import earthaccess

import paths
from coincidence import Area, free_name, inside_flags, make_grid, unit
from icesat2 import nearest_pair, read_pairs
from ir_search import info

PRODUCTS = {"1B": "GPM_1BGMI", "1C": "GPM_1CGPMGMI"}  # L1B Tb; L1C common-calibrated Tc
INCLINATION = 65.0              # GPM Core Observatory orbit, deg
ORBIT_MIN = (90.0, 96.0)        # a full orbit file lasts ~93 min
NEAR_DEG = 30.0                 # only outline areas whose centre is closer than this are tested


def outline_areas(granule):
    """The small areas along the orbit, in time order: list of rings [(lon, lat), ...]."""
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


def passes_in(granule, area, grid):
    """One pass per direction in which the orbit covers part of the area:
    [(ascending, part of the area covered 0..1)]; [] if it touches only the area's box
    outside the area; None if the catalogue gives no outline."""
    rings = outline_areas(granule)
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
    ap.add_argument("--product", choices=list(PRODUCTS), default="1B",
                    help="1B = L1B brightness temperature (default), 1C = L1C common calibration")
    ap.add_argument("--version", default="08", help="product version (default 08)")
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
    try:
        area = Area(circle=args.circle) if args.circle else Area(box=args.box)
    except ValueError as e:
        ap.error(str(e))

    d0 = datetime.strptime(args.start, "%Y-%m-%d").date()
    d1 = (datetime.strptime(args.end, "%Y-%m-%d").date() if args.end
          else datetime.now(timezone.utc).date())
    pairs = []
    if args.pairs:
        pairs = read_pairs(paths.find(args.pairs, "pairs"), args.all_pairs)
        print(f"{len(pairs)} AMSR2/AMSR3 pairs read from {args.pairs}"
              f" ({'all' if args.all_pairs else 'close=yes only'})")

    short = PRODUCTS[args.product]
    W, E, S, N = area.bbox
    print(f"Area: {area.text()}   Period: {d0} .. {d1}   {short} v{args.version}", flush=True)
    granules = earthaccess.search_data(short_name=short, version=args.version,
                                       bounding_box=(W, S, E, N),
                                       temporal=(f"{d0}T00:00:00Z", f"{d1}T23:59:59Z"))
    print(f"{len(granules)} orbit file(s) touch the area's box")

    grid = make_grid(area)
    rows, skipped, outside, low = [], 0, 0, 0
    for gr in granules:
        r = gr["umm"].get("TemporalExtent", {}).get("RangeDateTime", {})
        try:
            begin = datetime.fromisoformat(r["BeginningDateTime"][:19]).replace(tzinfo=timezone.utc)
            end = datetime.fromisoformat(r["EndingDateTime"][:19]).replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            skipped += 1
            continue
        _, _, mb, ver, name = info(gr)
        name = name.split(":")[-1]
        found = passes_in(gr, area, grid)
        if found is None:
            skipped += 1
            continue
        if not found:
            outside += 1
            continue
        minutes = (end - begin).total_seconds() / 60.0
        note = "" if ORBIT_MIN[0] <= minutes <= ORBIT_MIN[1] else "partial orbit: time estimate unreliable"
        for asc, cover in found:
            if cover * 100 < args.min_cover:
                low += 1
                continue
            t = gmi_time(begin, end, area.centre[1], asc)
            row = {"gmi_utc": t.strftime("%Y-%m-%d %H:%M"), "gmi_dir": "asc" if asc else "desc",
                   "cover_pct": f"{cover * 100:.0f}", "match": "", "amsr2_utc": "", "amsr3_utc": "",
                   "gap_min_gmi_minus_amsr2": "", "gap_min_gmi_minus_amsr3": "",
                   "gap_min_amsr3_minus_amsr2": "", "note": note, "product": short, "version": ver,
                   "size_mb": mb, "gmi_granule": name, "amsr2_granule": "", "amsr3_granule": "",
                   "area": area.text()}
            if pairs:
                worst, p, g2, g3 = nearest_pair(t, pairs)
                row.update(match="yes" if worst <= args.max_gap else "no",
                           amsr2_utc=p["amsr2_utc"], amsr3_utc=p["amsr3_utc"],
                           gap_min_gmi_minus_amsr2=f"{g2:+.1f}", gap_min_gmi_minus_amsr3=f"{g3:+.1f}",
                           gap_min_amsr3_minus_amsr2=p["gap_min_amsr3_minus_amsr2"],
                           amsr2_granule=p["amsr2_granule"], amsr3_granule=p["amsr3_granule"])
            rows.append((t, row))
    rows.sort(key=lambda x: x[0])
    if skipped:
        print(f"  {skipped} file(s) skipped (no time or no outline in the catalogue)")
    if outside:
        print(f"  {outside} file(s) touch only the area's box, not the area itself")
    if low:
        print(f"  {low} pass(es) left out: less than {args.min_cover:g} % of the area inside the outline")

    for t, r in rows:
        line = f"  {r['gmi_utc']}  {r['gmi_dir']:4s}  cover {r['cover_pct']:>3s} %"
        if pairs:
            line += (f"  nearest pair {r['amsr2_utc']}  gaps {float(r['gap_min_gmi_minus_amsr2']):+.0f}"
                     f" / {float(r['gap_min_gmi_minus_amsr3']):+.0f} min"
                     f"{'  MATCH' if r['match'] == 'yes' else ''}")
        print(line + (f"  ({r['note']})" if r["note"] else ""))

    out = free_name(paths.new(args.out or f"gmi_passes_{d0:%Y%m%d}_{d1:%Y%m%d}.csv", "gmi_passes"))
    with open(out, "x", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0][1]) if rows else ["gmi_utc"])
        w.writeheader()
        w.writerows(r for _, r in rows)
    n_match = sum(r["match"] == "yes" for _, r in rows)
    print(f"\n{len(rows)} GMI pass(es)"
          + (f", {n_match} within {args.max_gap:g} min of both AMSR2 and AMSR3" if pairs else "")
          + f".\nWritten to {out}\nTimes are estimates from the orbit file times (about 1-2 min).")


if __name__ == "__main__":
    main()
