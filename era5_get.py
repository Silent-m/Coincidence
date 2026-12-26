"""Download ERA5 pressure, wind, water vapour, cloud water or precipitation over an area.

Source: Copernicus Climate Data Store, "ERA5 hourly data on single levels" (0.25 degrees,
hourly, about 5 days late). Copernicus cuts the area and prepares the file; its real size is
checked before the download starts. Data younger than 2-3 months are an early version
(ERA5T) and can still change.

Needs a free Copernicus account, its licence accepted once on the website, and the file
.cdsapirc in the user's home folder (see README, "Accounts"). The key is read only by the
cdsapi library; it is never printed or stored here.

Example (from the project folder):
  python era5_get.py --box 135 185 30 65 --start 2026-11-28 --end 2026-11-30
  python era5_get.py --vars vapour cloud --hours 0 14 15 --box 135 185 30 65 --start 2026-11-29 --end 2026-11-30
  python era5_get.py --vars rain --box 135 185 30 65 --start 2026-11-28 --end 2026-11-30

--vars: pressure wind (default), vapour (total column water vapour, kg/m2), cloud (total column
cloud liquid water, kg/m2), rain (rain and snow of the hour BEFORE the given time, in metres).
rain needs its own order: mixed with the others, Copernicus sends a zip instead of one file.
--box W E S N in degrees; across the 180 meridian write E above 180 (185 = 175 W).
Output: data/era5/era5_<first day>_<last day>.nc for pressure and wind, otherwise
era5_<variables>_<first day>_<last day>.nc; _2, _3 ... are added if the name exists.
"""
import argparse
import datetime as dt
import os
import sys

import paths

DATASET = "reanalysis-era5-single-levels"
VARIABLES = {"pressure": ["mean_sea_level_pressure"],
             "wind": ["10m_u_component_of_wind", "10m_v_component_of_wind"],
             "vapour": ["total_column_water_vapour"],
             "cloud": ["total_column_cloud_liquid_water"],
             "rain": ["total_precipitation"]}


def make_request(box, start, end, names=("pressure", "wind"), hours=range(24)):
    """The order for Copernicus: these hours of the days start..end (one calendar month)."""
    west, east, south, north = box
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 360 and east - west <= 360):
        raise ValueError("wrong box: give W E S N, with W < E and S < N")
    if end < start:
        raise ValueError("the last day is before the first day")
    if (start.year, start.month) != (end.year, end.month):
        raise ValueError("the days must be in one calendar month; run once per month")
    if "rain" in names and len(names) > 1:
        raise ValueError("rain must be downloaded alone: use --vars rain")
    return {
        "product_type": ["reanalysis"],
        "variable": [v for n in names for v in VARIABLES[n]],
        "year": [f"{start:%Y}"],
        "month": [f"{start:%m}"],
        "day": [f"{d:02d}" for d in range(start.day, end.day + 1)],
        "time": [f"{h:02d}:00" for h in hours],
        "area": [north, west, south, east],
        "data_format": "netcdf",
        "download_format": "unarchived",
    }


def estimate_mb(request):
    """Rough size: 2 bytes per grid point, hour and variable."""
    north, west, south, east = request["area"]
    points = ((north - south) / 0.25 + 1) * ((east - west) / 0.25 + 1)
    return points * 2 * len(request["time"]) * len(request["day"]) * len(request["variable"]) / 1e6


def free_name(path):
    """path, or path with _2, _3 ... if a file of that name exists."""
    stem, ext = os.path.splitext(path)
    n, name = 2, path
    while os.path.exists(name):
        name, n = f"{stem}_{n}{ext}", n + 1
    return name


def file_name(names, start, end):
    """Pressure and wind keep the short name; other variables are written in the name."""
    extra = "" if set(names) <= {"pressure", "wind"} else "-".join(names) + "_"
    return f"era5_{extra}{start:%Y%m%d}_{end:%Y%m%d}.nc"


def main():
    ap = argparse.ArgumentParser(description="Download ERA5 data over an area.")
    ap.add_argument("--vars", nargs="+", choices=list(VARIABLES), default=["pressure", "wind"],
                    help="what to download (default: pressure wind); rain only alone")
    ap.add_argument("--hours", nargs="+", type=int, choices=range(24), default=list(range(24)),
                    metavar="H", help="hours of each day, UTC, 0 to 23 (default: all)")
    ap.add_argument("--box", nargs=4, type=float, required=True, metavar=("W", "E", "S", "N"))
    ap.add_argument("--start", type=dt.date.fromisoformat, required=True, help="first day, YYYY-MM-DD")
    ap.add_argument("--end", type=dt.date.fromisoformat, help="last day (default: the first day)")
    ap.add_argument("--no-wind", action="store_true", help="leave out the wind")
    ap.add_argument("--max-mb", type=float, default=25, help="stop if the file is larger (default 25)")
    ap.add_argument("--dry-run", action="store_true", help="show the order and stop; no internet")
    a = ap.parse_args()
    end = a.end or a.start
    names = [n for n in VARIABLES if n in a.vars and not (n == "wind" and a.no_wind)]
    if not names:
        ap.error("nothing left to download")
    try:
        request = make_request(a.box, a.start, end, names, sorted(set(a.hours)))
    except ValueError as e:
        sys.exit(f"Error: {e}")
    print(f"ERA5 {a.start} .. {end}, box W E S N = {a.box}")
    print(f"Variables: {', '.join(request['variable'])}")
    print(f"Hours (UTC): {', '.join(t[:2] for t in request['time'])}")
    print(f"Estimated size: {estimate_mb(request):.1f} MB")
    if a.dry_run:
        return

    try:
        import cdsapi
    except ImportError:
        sys.exit("cdsapi is missing. Install it with: py -m pip install \"cdsapi>=0.7.7\"")
    try:
        result = cdsapi.Client(retry_max=5).retrieve(DATASET, request)     # waits; no download yet
        mb = result.content_length / 1e6
        print(f"Real size: {mb:.1f} MB")
        if mb > a.max_mb:
            sys.exit(f"Not downloaded: larger than {a.max_mb:g} MB (--max-mb).")
        out = paths.new(file_name(names, a.start, end), "era5")
        part = free_name(out + ".part")
        result.download(part)
    except Exception as e:                      # no key file, licence not accepted, network ...
        sys.exit(f"ERA5 download failed: {e}")
    with open(part, "rb") as f:
        if f.read(4) != b"\x89HDF":
            sys.exit(f"The file is not NetCDF4; it is kept as {part}")
    out = free_name(out)                        # only now: the name may be taken since the start
    os.rename(part, out)
    print(f"Written: {out}")


if __name__ == "__main__":
    main()
