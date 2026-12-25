"""Download ERA5 sea level pressure and wind at 10 m over an area, one file for all hours.

Source: Copernicus Climate Data Store, "ERA5 hourly data on single levels" (0.25 degrees,
hourly, about 5 days late). Copernicus cuts the area and prepares the file; its real size is
checked before the download starts. Data younger than 2-3 months are an early version
(ERA5T) and can still change.

Needs a free Copernicus account, its licence accepted once on the website, and the file
.cdsapirc in the user's home folder (see README, "Accounts"). The key is read only by the
cdsapi library; it is never printed or stored here.

Example (from the project folder):
  python era5_get.py --box 135 185 30 65 --start 2026-11-28 --end 2026-11-30

--box W E S N in degrees; across the 180 meridian write E above 180 (185 = 175 W).
Output: data/era5/era5_<first day>_<last day>.nc; _2, _3 ... are added if the name exists.
"""
import argparse
import datetime as dt
import os
import sys

import paths

DATASET = "reanalysis-era5-single-levels"
VARIABLES = {"pressure": ["mean_sea_level_pressure"],
             "wind": ["10m_u_component_of_wind", "10m_v_component_of_wind"]}


def make_request(box, start, end, wind=True):
    """The order for Copernicus: all hours of the days start..end (one calendar month)."""
    west, east, south, north = box
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 360 and east - west <= 360):
        raise ValueError("wrong box: give W E S N, with W < E and S < N")
    if end < start:
        raise ValueError("the last day is before the first day")
    if (start.year, start.month) != (end.year, end.month):
        raise ValueError("the days must be in one calendar month; run once per month")
    return {
        "product_type": ["reanalysis"],
        "variable": VARIABLES["pressure"] + (VARIABLES["wind"] if wind else []),
        "year": [f"{start:%Y}"],
        "month": [f"{start:%m}"],
        "day": [f"{d:02d}" for d in range(start.day, end.day + 1)],
        "time": [f"{h:02d}:00" for h in range(24)],
        "area": [north, west, south, east],
        "data_format": "netcdf",
        "download_format": "unarchived",
    }


def estimate_mb(request):
    """Rough size: 2 bytes per grid point, hour and variable."""
    north, west, south, east = request["area"]
    points = ((north - south) / 0.25 + 1) * ((east - west) / 0.25 + 1)
    return points * 2 * 24 * len(request["day"]) * len(request["variable"]) / 1e6


def free_name(path):
    """path, or path with _2, _3 ... if a file of that name exists."""
    stem, ext = os.path.splitext(path)
    n, name = 2, path
    while os.path.exists(name):
        name, n = f"{stem}_{n}{ext}", n + 1
    return name


def main():
    ap = argparse.ArgumentParser(description="Download ERA5 sea level pressure and 10 m wind.")
    ap.add_argument("--box", nargs=4, type=float, required=True, metavar=("W", "E", "S", "N"))
    ap.add_argument("--start", type=dt.date.fromisoformat, required=True, help="first day, YYYY-MM-DD")
    ap.add_argument("--end", type=dt.date.fromisoformat, help="last day (default: the first day)")
    ap.add_argument("--no-wind", action="store_true", help="pressure only")
    ap.add_argument("--max-mb", type=float, default=25, help="stop if the file is larger (default 25)")
    ap.add_argument("--dry-run", action="store_true", help="show the order and stop; no internet")
    a = ap.parse_args()
    end = a.end or a.start
    try:
        request = make_request(a.box, a.start, end, not a.no_wind)
    except ValueError as e:
        sys.exit(f"Error: {e}")
    print(f"ERA5 {a.start} .. {end}, hourly, box W E S N = {a.box}")
    print(f"Variables: {', '.join(request['variable'])}")
    print(f"Estimated size: {estimate_mb(request):.0f} MB")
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
        out = free_name(paths.new(f"era5_{a.start:%Y%m%d}_{end:%Y%m%d}.nc", "era5"))
        part = free_name(out + ".part")
        result.download(part)
    except Exception as e:                      # no key file, licence not accepted, network ...
        sys.exit(f"ERA5 download failed: {e}")
    with open(part, "rb") as f:
        if f.read(4) != b"\x89HDF":
            sys.exit(f"The file is not NetCDF4; it is kept as {part}")
    os.rename(part, out)
    print(f"Written: {out}")


if __name__ == "__main__":
    main()
