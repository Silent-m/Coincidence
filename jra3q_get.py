"""Download sea level pressure of JMA (reanalysis JRA-3Q), and read it.

Source: NSF NCAR, dataset d640001, no account. One file every 6 hours (00, 06, 12, 18 UTC)
for the whole globe on a 1.25 degree grid, about 0.5 MB. The files are ready-made: there is no
order and no queue. The newest days may not be there yet.

A file that is already in data/jra3q is not downloaded again and never replaced.

Example (from the project folder):
  python jra3q_get.py --start 2026-11-28 --end 2026-11-30
  python jra3q_get.py --start 2026-11-29 --hours 12

Output: data/jra3q/anl_surf125.YYYYMMDDHH (GRIB2, the original names). To read them the library
eccodes is needed (pip install eccodes); the download works without it.
"""
import argparse
import datetime as dt
import http.client
import os
import sys
import time
import urllib.error
import urllib.request

import paths

SITE = "https://osdf-director.osg-htc.org/ncar/gdex/d640001/anl_surf125"
FILE_MB = 0.47                                   # usual size, for the estimate
TRIES = 3


def times(start, end, hours=(0, 6, 12, 18)):
    """The JMA times of the days start..end (UTC)."""
    return [dt.datetime(d.year, d.month, d.day, h, tzinfo=dt.timezone.utc)
            for d in (start + dt.timedelta(days=n) for n in range((end - start).days + 1))
            for h in hours]


def file_name(when):
    return f"anl_surf125.{when:%Y%m%d%H}"


def missing(whens):
    """Those of the times whose file is not in data/jra3q."""
    return [w for w in whens if not os.path.exists(os.path.join(paths.folder("jra3q"), file_name(w)))]


def free_name(path):
    """path, or path with _2, _3 ... if a file of that name exists."""
    n, name = 2, path
    while os.path.exists(name):
        name, n = f"{path}_{n}", n + 1
    return name


def fetch(url, room):
    """The file as bytes, or None if the server does not have it. Not read if larger than room."""
    for n in range(1, TRIES + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                size = int(r.headers.get("Content-Length") or 0)
                data = b"" if size > room else r.read(int(room) + 1)
            if max(size, len(data)) > room:
                sys.exit("Not downloaded: larger than the limit (--max-mb).")
            if size and len(data) != size:
                raise OSError("the file did not arrive completely")
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code < 500 or n == TRIES:
                raise
        except (OSError, http.client.HTTPException):
            if n == TRIES:
                raise
        print(f"  no answer, try {n + 1} of {TRIES}")
        time.sleep(5)


def save(data, out):
    """Write to a .part file, then give it its real name. Never replaces a file."""
    part = free_name(out + ".part")
    with open(part, "xb") as f:
        f.write(data)
    if data[:4] != b"GRIB" or data[-4:] != b"7777":          # begin and end of every GRIB file
        raise OSError(f"the file is not a complete GRIB file; it is kept as {part}")
    if os.path.exists(out):
        raise OSError(f"{out} appeared during the download; the new file is kept as {part}")
    os.rename(part, out)


def read_pressure(name):
    """lats (from south to north), lons, hPa of one anl_surf125 file. ImportError: no eccodes;
    ValueError: damaged, or without sea level pressure."""
    try:
        import eccodes
    except Exception as e:                       # not installed, or its own library is not found
        raise ImportError(str(e)) from e
    import numpy as np
    try:
        with open(name, "rb") as f:
            while (msg := eccodes.codes_grib_new_from_file(f)) is not None:
                try:
                    if [eccodes.codes_get(msg, k, int) for k in (
                            "discipline", "parameterCategory", "parameterNumber",
                            "typeOfFirstFixedSurface")] == [0, 3, 1, 101]:
                        lat, lon, p = (eccodes.codes_get_array(msg, k)
                                       for k in ("latitudes", "longitudes", "values"))
                        break
                finally:
                    eccodes.codes_release(msg)
            else:
                raise ValueError(f"{os.path.basename(name)}: no sea level pressure in the file")
    except eccodes.CodesInternalError as e:
        raise ValueError(f"{os.path.basename(name)}: {e}") from e
    lats, lons = np.unique(lat), np.unique(lon)
    if len(p) != len(lats) * len(lons):
        raise ValueError(f"{os.path.basename(name)}: not a regular grid")
    return lats, lons, p[np.lexsort((lon, lat))].reshape(len(lats), len(lons)) / 100


def main():
    ap = argparse.ArgumentParser(description="Download JMA sea level pressure (JRA-3Q, every 6 hours).")
    ap.add_argument("--start", type=dt.date.fromisoformat, required=True, help="first day, YYYY-MM-DD")
    ap.add_argument("--end", type=dt.date.fromisoformat, help="last day (default: the first day)")
    ap.add_argument("--hours", nargs="+", type=int, choices=(0, 6, 12, 18), default=[0, 6, 12, 18],
                    metavar="H", help="hours of each day, UTC: 0, 6, 12, 18 (default: all)")
    ap.add_argument("--max-mb", type=float, default=25, help="stop when more would be downloaded (default 25)")
    ap.add_argument("--dry-run", action="store_true", help="show what is there and what is missing, and stop; no internet")
    a = ap.parse_args()
    end = a.end or a.start
    if end < a.start:
        ap.error("the last day is before the first day")
    whens = times(a.start, end, sorted(set(a.hours)))
    todo = missing(whens)
    print(f"JRA-3Q {a.start} .. {end}: {len(whens)} files, {len(whens) - len(todo)} already there")
    print(f"To download: {len(todo)} files, about {len(todo) * FILE_MB:.1f} MB")
    if a.dry_run:
        return
    got, absent = 0, []
    try:
        for when in todo:
            data = fetch(f"{SITE}/{when:%Y%m}/{file_name(when)}", a.max_mb * 1e6 - got)
            if data is None:
                absent.append(when)
                print(f"  {file_name(when)}  NOT FOUND")
                continue
            out = paths.new(file_name(when), "jra3q")
            save(data, out)
            got += len(data)
            print(f"Written: {out}  {len(data) / 1e6:.2f} MB")
    except (OSError, http.client.HTTPException) as e:        # no network, server error, disk full ...
        sys.exit(f"JMA download failed: {type(e).__name__}: {e}")
    print(f"Downloaded: {got / 1e6:.1f} MB")
    if absent:
        sys.exit(f"{len(absent)} file(s) not found.")


if __name__ == "__main__":
    main()
