"""List MODIS and VIIRS infrared products (Level 2) over an area.

Search only: no login, no download. For each pass it gives the satellite,
product, start time (UTC), day or night, and file size. With --ref it also
gives the time gap to a reference time (for example the AMSR2 overpass).
Writes a CSV; an existing file is never overwritten.

Example:
  python ir_search.py --start 2025-09-18 --ref "2025-09-18 22:10"
"""
import argparse
import csv
import datetime as dt

import earthaccess

import paths
from coincidence import free_name

# (satellite, short name, version or None, what it gives)
PRODUCTS = [
    ("Terra MODIS", "MOD11_L2", "061", "land temperature"),
    ("Aqua MODIS", "MYD11_L2", "061", "land temperature"),
    ("Terra MODIS", "MODIS_T-JPL-L2P-v2019.0", None, "water temperature"),
    ("Aqua MODIS", "MODIS_A-JPL-L2P-v2019.0", None, "water temperature"),
    ("Terra MODIS", "MOD07_L2", None, "water vapour (infrared)"),
    ("Aqua MODIS", "MYD07_L2", None, "water vapour (infrared)"),
    ("Terra MODIS", "MOD05_L2", None, "water vapour (near-infrared, day)"),
    ("Aqua MODIS", "MYD05_L2", None, "water vapour (near-infrared, day)"),
    ("SNPP VIIRS", "VNP21", "002", "land temperature"),
    ("NOAA-20 VIIRS", "VJ121", "002", "land temperature"),
    ("NOAA-21 VIIRS", "VJ221", "002", "land temperature"),
    ("SNPP VIIRS", "VIIRS_NPP-STAR-L2P-v2.80", None, "water temperature"),
    ("NOAA-20 VIIRS", "VIIRS_N20-STAR-L2P-v2.80", None, "water temperature"),
    ("NOAA-21 VIIRS", "N21-VIIRS-L2P-ACSPO-v2.80", None, "water temperature"),
]

COLUMNS = ["start_utc", "gap_min", "day_night", "satellite", "product",
           "version", "what", "size_mb", "granule"]


def search(short, version, box, t0, t1):
    """Granules of one product, or None if the search failed."""
    kw = dict(short_name=short, bounding_box=box, temporal=(t0, t1))
    if version:
        kw["version"] = version
    try:
        return earthaccess.search_data(**kw)
    except Exception as e:  # unknown name or catalogue error: go on with the rest
        print(f"  {short}: search failed ({type(e).__name__}: {e})")
        return None


def info(g):
    """Start time (UTC, naive), day/night flag, size in MB, version, granule name."""
    u = g["umm"]
    t = u["TemporalExtent"]["RangeDateTime"]["BeginningDateTime"]
    t = dt.datetime.fromisoformat(t.replace("Z", "+00:00")).replace(tzinfo=None)
    dn = u.get("DataGranule", {}).get("DayNightFlag", "")
    mb = 0.0
    for f in u.get("DataGranule", {}).get("ArchiveAndDistributionInformation", []):
        if "SizeInBytes" in f:
            mb += f["SizeInBytes"] / 1e6
        elif "Size" in f:
            mb += f["Size"] * {"KB": 1e-3, "MB": 1.0, "GB": 1e3}.get(f.get("SizeUnit"), 1.0)
    ver = u.get("CollectionReference", {}).get("Version", "")
    return t, dn, (round(mb, 1) if mb else ""), ver, u.get("GranuleUR", "")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", required=True, help="first date YYYY-MM-DD (UTC)")
    p.add_argument("--end", help="last date YYYY-MM-DD (default: same as --start)")
    p.add_argument("--box", nargs=4, type=float, metavar=("W", "E", "S", "N"),
                   default=[52.3, 55.2, 40.2, 42.7],
                   help="area (default: Kara-Bogaz-Gol, nearby desert and eastern Caspian)")
    p.add_argument("--ref", help='reference time "YYYY-MM-DD HH:MM" UTC; adds the gap in minutes')
    p.add_argument("--only", choices=["modis", "viirs", "all"], default="all")
    p.add_argument("--out", help="output CSV (default ir_passes_<start>_<end>.csv)")
    a = p.parse_args()

    d0 = dt.date.fromisoformat(a.start)
    d1 = dt.date.fromisoformat(a.end) if a.end else d0
    t0, t1 = f"{d0}T00:00:00Z", f"{d1}T23:59:59Z"
    w, e, s, n = a.box
    ref = dt.datetime.strptime(a.ref, "%Y-%m-%d %H:%M") if a.ref else None

    rows = []
    for sat, short, ver, what in PRODUCTS:
        if a.only != "all" and a.only.upper() not in sat.upper():
            continue
        found = search(short, ver, (w, s, e, n), t0, t1)
        if found is None:
            continue
        note = "" if found else " (none, or the name / version is unknown)"
        print(f"  {short}: {len(found)} granule(s){note}")
        for g in found:
            t, dn, mb, ver, name = info(g)
            gap = round((t - ref).total_seconds() / 60) if ref else ""
            rows.append([t.strftime("%Y-%m-%d %H:%M"), gap, dn, sat, short, ver, what, mb, name])

    if not rows:
        print("Nothing found.")
        return
    rows.sort(key=lambda r: (r[0], r[3], r[4]))
    print()
    print(f"{'start UTC':16}  {'gap':>5}  {'D/N':5}  {'satellite':13}  {'MB':>6}  product")
    for r in rows:
        print(f"{r[0]:16}  {str(r[1]):>5}  {r[2][:5]:5}  {r[3]:13}  {str(r[7]):>6}  {r[4]} v{r[5]} ({r[6]})")

    out = free_name(paths.new(a.out or f"ir_passes_{d0:%Y%m%d}_{d1:%Y%m%d}.csv", "ir_passes"))
    with open(out, "x", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(COLUMNS)
        wr.writerows(rows)
    print(f"\n{len(rows)} granules. Written {out}")
    print("Times are granule starts (MODIS 5 min, VIIRS 6 min, L2P 10 min long).")


if __name__ == "__main__":
    main()
