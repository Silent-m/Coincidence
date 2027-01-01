"""Download ERA5 pressure, wind, water vapour and its transport, cloud water, precipitation or
temperatures over an area.

Source: Copernicus Climate Data Store, "ERA5 hourly data on single levels" and, for t500, "on
pressure levels" (0.25 degrees, hourly, about 5 days late). Copernicus cuts the area and
prepares the file; its real size is checked before the download starts. Data younger than
2-3 months are an early version (ERA5T) and can still change.

Needs a free Copernicus account, its licence accepted once on the website, and the file
.cdsapirc in the user's home folder (see README, "Accounts"). The key is read only by the
cdsapi library; it is never printed or stored here.

Nothing is downloaded twice: before the order, the files in data/era5 are searched for these
variables, days and hours over the same or a larger area. Only what is missing is ordered, in
one or more orders, each into its own file; if nothing is missing, nothing is ordered. Damaged
and unfinished files do not count. An early version (ERA5T) counts: to get the final data
later, move the old file out of data/era5 and run the command again.

An order is not sent twice either: its number is saved in data/era5 (era5_order_<code>.json) as
soon as it is sent. If the program is stopped before the file is there, the next run with the
same command takes up that order instead of sending a new one. The note is removed when the
file is complete, or when Copernicus says that the order failed or no longer exists.

Example (from the project folder):
  python era5_get.py --box 135 185 30 65 --start 2026-11-28 --end 2026-11-30
  python era5_get.py --vars vapour cloud --hours 0 14 15 --box 135 185 30 65 --start 2026-11-29 --end 2026-11-30
  python era5_get.py --vars rain --box 135 185 30 65 --start 2026-11-28 --end 2026-11-30
  python era5_get.py --vars seatemp --hours 0 6 12 18 --box 140 165 46 62 --start 2026-12-13
  python era5_get.py --vars t500 --hours 0 6 12 18 --box 140 165 46 62 --start 2026-12-13
  python era5_get.py --vars transport --hours 0 6 12 18 --box -90 20 20 72 --start 2026-10-12 --end 2026-10-14

--vars: pressure wind (default), vapour (total column water vapour, kg/m2), cloud (total column
cloud liquid water, kg/m2), rain (rain and snow of the hour BEFORE the given time, in metres).
rain needs its own order: mixed with the others, Copernicus sends a zip instead of one file.
seatemp (sea surface temperature, K, empty over land), t500 (air temperature at 500 hPa, K; its
own order too, because it is in another ERA5 dataset), transport (water vapour transport of the
whole air column, eastward and northward, kg/(m s); it shows atmospheric rivers).
--box W E S N in degrees; across the 180 meridian write E above 180 (185 = 175 W).
Output: data/era5/era5_<first day>_<last day>.nc for pressure and wind, otherwise
era5_<variables>_<first day>_<last day>.nc; _2, _3 ... are added if the name exists.
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import sys

import h5py
import numpy as np

import paths

DATASET = "reanalysis-era5-single-levels"
LEVELS = "reanalysis-era5-pressure-levels"       # for t500
VARIABLES = {"pressure": ["mean_sea_level_pressure"],
             "wind": ["10m_u_component_of_wind", "10m_v_component_of_wind"],
             "vapour": ["total_column_water_vapour"],
             "cloud": ["total_column_cloud_liquid_water"],
             "rain": ["total_precipitation"],
             "seatemp": ["sea_surface_temperature"],
             "t500": ["temperature"],
             "transport": ["vertical_integral_of_eastward_water_vapour_flux",
                           "vertical_integral_of_northward_water_vapour_flux"]}
SHORT = {"pressure": ["msl"], "wind": ["u10", "v10"], "vapour": ["tcwv"], "cloud": ["tclw"],
         "rain": ["tp"], "seatemp": ["sst"], "t500": ["t"],
         "transport": ["viwve", "viwvn"]}        # names in the files
STEP = 0.25                                      # grid, degrees


def make_request(box, start, end, names=("pressure", "wind"), hours=range(24)):
    """The order for Copernicus: these hours of the days start..end (one calendar month)."""
    west, east, south, north = box
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 360 and east - west <= 360):
        raise ValueError("wrong box: give W E S N, with W < E and S < N")
    if end < start:
        raise ValueError("the last day is before the first day")
    if (start.year, start.month) != (end.year, end.month):
        raise ValueError("the days must be in one calendar month; run once per month")
    for alone in ("rain", "t500"):
        if alone in names and len(names) > 1:
            raise ValueError(f"{alone} must be downloaded alone: use --vars {alone}")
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
        **({"pressure_level": ["500"]} if "t500" in names else {}),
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


def covers(lats, lons, box):
    """True if the grid of a file has all points of the box (W E S N)."""
    west, east, south, north = box
    dlon, dlat = np.diff(lons) % 360, np.abs(np.diff(lats))
    if not (len(lats) and len(lons)) or (dlon > STEP + 1e-4).any() or (dlat > STEP + 1e-4).any():
        return False
    near = STEP - 1e-4                           # box edges can lie between two grid points
    if lats.min() - south >= near or north - lats.max() >= near:
        return False
    span = dlon.sum()
    left = (west - lons[0]) % 360
    if left > 360 - near:                        # the box begins just before the first point
        left -= 360
    return bool(span > 360 - STEP - 1e-4 or left + east - west - span < near)


def already_there(folder, box, names, times):
    """{(name, time): (file, True if an early version)} for what is saved over the whole box.
    times: seconds since 1970. All values that count are read, so damaged files do not count.
    seatemp has no values on land: an hour counts if it has a value in every cell that has one
    at any hour of the file."""
    have = {}
    for file in sorted(glob.glob(os.path.join(glob.escape(folder), "*.nc"))):
        try:
            with h5py.File(file, "r") as f:
                lats, lons = (f[k][()].astype(float) for k in ("latitude", "longitude"))
                hours = [int(t) for t in f["valid_time"][()]]
                if not covers(lats, lons, box):
                    continue
                try:
                    early = [v in (b"0005", "0005") for v in f["expver"][()]]
                except Exception:                # not written in this file
                    early = []
                for name in names:
                    level = (1,) if name == "t500" else ()
                    if not all(k in f and f[k].shape == (len(hours), *level, len(lats), len(lons))
                               for k in SHORT[name]):
                        continue
                    if level and f["pressure_level"][0] != 500:
                        continue
                    need = np.ones((len(lats), len(lons)), bool)       # cells that must have a value
                    if name == "seatemp":
                        need[:] = False
                        for i in range(len(hours)):
                            try:
                                need |= np.isfinite(f["sst"][i])
                            except Exception:    # damaged at this hour
                                continue
                        if not need.any():
                            continue
                    for i, t in enumerate(hours):
                        if t not in times or (name, t) in have:
                            continue
                        try:
                            if not all(np.isfinite(f[k][i])[..., need].all() for k in SHORT[name]):
                                continue
                        except Exception:        # damaged at this hour
                            continue
                        have[name, t] = file, len(early) == len(hours) and early[i]
        except Exception:                        # damaged, or not an ERA5 file
            continue
    return have


def seconds(day, hour):
    return int(dt.datetime(day.year, day.month, day.day, hour, tzinfo=dt.timezone.utc).timestamp())


def missing_orders(names, days, hours, have):
    """What is not in `have`, as orders without any overlap: [(names, first day, last day, hours)]."""
    orders = []
    for day in days:
        same = {}                                # hours to order -> variables
        for name in names:
            todo = tuple(h for h in hours if (name, seconds(day, h)) not in have)
            if todo:
                same.setdefault(todo, []).append(name)
        for todo, group in same.items():
            for o in orders:                     # longer by one day, if all else is the same
                if o[0] == group and o[3] == todo and o[2] == day - dt.timedelta(days=1):
                    o[2] = day
                    break
            else:
                orders.append([group, day, day, todo])
    return orders


def order_note(dataset, request):
    """The small file that remembers the number of an order sent to Copernicus. Its name comes
    from what is ordered, so only exactly the same order finds it."""
    code = hashlib.sha1(json.dumps([dataset, request], sort_keys=True).encode()).hexdigest()[:12]
    return os.path.join(paths.folder("era5"), f"era5_order_{code}.json")


def forget(note):
    try:
        os.remove(note)
    except OSError:                              # not there
        pass


def saved_order(api, note, dataset, request):
    """The order of an earlier run that was stopped before its file was there, if Copernicus
    still has it; else None, and the note is removed. Without an answer (no internet, wrong
    key) the error goes up and the note stays."""
    try:
        with open(note, encoding="utf-8") as f:
            saved = json.load(f)
        if [saved["dataset"], saved["request"]] != json.loads(json.dumps([dataset, request])):
            return None
        number, sent = str(saved["number"]), saved.get("sent", "?")
    except Exception:                            # no note, or a damaged one
        return None
    print(f"Saved order found: number {number}, sent {sent} UTC. Asking Copernicus for it.")
    try:
        remote = api.get_remote(number)
        state = remote.status
    except Exception as e:
        code = getattr(getattr(e, "response", None), "status_code", None)
        if code not in (400, 404, 410, 422):     # these say: no such order
            raise
        state = f"answer {code}"
    if state in ("accepted", "running", "successful"):
        print("No new order is sent.")
        return remote
    print(f"This order failed or is no longer there ({state}). A new order is sent.")
    forget(note)
    return None


def new_order(api, note, dataset, request):
    """Send the order and save its number at once."""
    remote = api.submit(dataset, request)
    try:
        os.makedirs(os.path.dirname(note), exist_ok=True)
        with open(note + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"number": remote.request_id,
                       "sent": f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M}",
                       "dataset": dataset, "request": request}, f, indent=1)
        os.replace(note + ".tmp", note)
        print(f"Order number {remote.request_id}, saved in {os.path.basename(note)}")
    except OSError as e:
        print(f"Order number {remote.request_id}; it could not be saved ({e})")
    return remote


def download(client, request, names, start, end, max_mb):
    """One order: take up the saved one or send it, wait, check the size, download, give the
    file its name."""
    dataset = LEVELS if "t500" in names else DATASET
    note = order_note(dataset, request)
    api = getattr(client, "client", None)        # None with a key of the old kind: no number to save
    try:
        if api is None:
            result = client.retrieve(dataset, request)                 # waits; no download yet
        else:
            remote = (saved_order(api, note, dataset, request)
                      or new_order(api, note, dataset, request))
            try:
                result = remote.get_results()                          # waits; no download yet
            except Exception:
                if getattr(remote, "last_status", None) in ("failed", "rejected", "dismissed", "deleted"):
                    forget(note)                 # the order has ended badly; no internet keeps the note
                raise
        mb = result.content_length / 1e6
        print(f"Real size: {mb:.1f} MB")
        if mb > max_mb:
            sys.exit(f"Not downloaded: larger than {max_mb:g} MB (--max-mb).")
        out = paths.new(file_name(names, start, end), "era5")
        part = free_name(out + ".part")
        result.download(part)
    except Exception as e:                      # licence not accepted, network ...
        sys.exit(f"ERA5 download failed: {e}")
    with open(part, "rb") as f:
        if f.read(4) != b"\x89HDF":
            forget(note)                        # this order is finished: the next run sends a new one
            sys.exit(f"The file is not NetCDF4; it is kept as {part}")
    out = free_name(out)                        # only now: the name may be taken since the start
    os.rename(part, out)
    forget(note)
    print(f"Written: {out}")


def main():
    ap = argparse.ArgumentParser(description="Download ERA5 data over an area.")
    ap.add_argument("--vars", nargs="+", choices=list(VARIABLES), default=["pressure", "wind"],
                    help="what to download (default: pressure wind); rain and t500 only alone")
    ap.add_argument("--hours", nargs="+", type=int, choices=range(24), default=list(range(24)),
                    metavar="H", help="hours of each day, UTC, 0 to 23 (default: all)")
    ap.add_argument("--box", nargs=4, type=float, required=True, metavar=("W", "E", "S", "N"))
    ap.add_argument("--start", type=dt.date.fromisoformat, required=True, help="first day, YYYY-MM-DD")
    ap.add_argument("--end", type=dt.date.fromisoformat, help="last day (default: the first day)")
    ap.add_argument("--no-wind", action="store_true", help="leave out the wind")
    ap.add_argument("--max-mb", type=float, default=25, help="stop if the file is larger (default 25)")
    ap.add_argument("--dry-run", action="store_true", help="show what is there and what would be ordered, and stop; no internet")
    a = ap.parse_args()
    end = a.end or a.start
    names = [n for n in VARIABLES if n in a.vars and not (n == "wind" and a.no_wind)]
    if not names:
        ap.error("nothing left to download")
    try:
        hours = sorted(set(a.hours))
        request = make_request(a.box, a.start, end, names, hours)
    except ValueError as e:
        sys.exit(f"Error: {e}")
    print(f"ERA5 {a.start} .. {end}, box W E S N = {a.box}")
    print(f"Variables: {', '.join(request['variable'])}")
    print(f"Hours (UTC): {', '.join(t[:2] for t in request['time'])}")
    days = [a.start + dt.timedelta(days=n) for n in range((end - a.start).days + 1)]
    have = already_there(paths.folder("era5"), a.box, names,
                         {seconds(d, h) for d in days for h in hours})
    orders = [(o, make_request(a.box, o[1], o[2], o[0], o[3]))
              for o in missing_orders(names, days, hours, have)]
    if have:
        print("Already there, not ordered again:" if orders else "Already there, nothing to download:")
        for file in sorted({f for f, _ in have.values()}):
            print(f"  {file}")
        if any(early for _, early in have.values()):
            print("  (an early version, ERA5T; for the final data move the file away and run this again)")
    if not orders:
        return
    for (group, first, last, todo), r in orders:
        print(f"To order: {' '.join(group)}, {first} .. {last}, hours {' '.join(map(str, todo))}, "
              f"about {estimate_mb(r):.1f} MB")
    if a.dry_run:
        return

    try:
        import cdsapi
    except ImportError:
        sys.exit("cdsapi is missing. Install it with: py -m pip install \"cdsapi>=0.7.7\"")
    try:
        client = cdsapi.Client(retry_max=500)
    except Exception as e:                      # no key file ...
        sys.exit(f"ERA5 download failed: {e}")
    for (group, first, last, _), r in orders:
        download(client, r, group, first, last, a.max_mb)


if __name__ == "__main__":
    main()
