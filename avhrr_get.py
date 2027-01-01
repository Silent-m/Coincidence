"""Download AVHRR infrared images of Metop-B and Metop-C, only one channel over an area.

Source: EUMETSAT Data Store, "AVHRR Level 1B - Metop - Global". One file is one orbit (about
410 MB), so EUMETSAT's Data Tailor first cuts out the channel at 10.8 um and the area and puts
them on a grid of longitude and latitude; only this part (a few MB) is downloaded. Its use:
clouds near the poles, also in the polar night, at the same minute as the ASCAT wind of the
same satellite.

--time is the time of the pass over the middle of the area, for example that of the ASCAT pass. It
becomes the time of the clouds, so it is compared with a calculated orbit first: more than 5 minutes
from the pass, nothing is ordered and the nearest pass is named. The orbit was compared with real
passes of 13 October to 9 December 2026; on other dates there is only a warning. The size
is estimated before the order: above --max-mb nothing is ordered. Before the download the program
asks, and shows the size if the server tells it; --yes answers for you. Nothing is downloaded twice.

Needs a free EUMETSAT account; the key and the secret are the same as for meteosat_get.py.

Example (from the project folder; times are UTC):
  python avhrr_get.py --sat C --time "2026-11-11 11:29" --box 30 65 71 80

--box W E S N in degrees; west is minus.
Output: data/avhrr/Metop-<B or C>_<--time>Z_orbit<start of the orbit file>Z_IR_108_W.._E.._S.._N..
_<grid>km.nc. A file that is already there is never replaced.
Credit to show with the data: copyright (year) EUMETSAT.
"""
import argparse
import datetime as dt
import glob
import json
import math
import os
import re
import sys

import h5py
import numpy as np
import requests

import paths
from meteosat_get import API, TIMEOUT, Failed, agreed, answer, forget, free_name, login, open_file, utc_time, wait

COLLECTION = "EO:EUM:DAT:METOP:AVHRRL1"
SATELLITES = {"B": "M01", "C": "M03"}            # names in EUMETSAT's files
ORBIT = re.compile(r"AVHR_xxx_1B_(M\d\d)_(\d{14})Z_(\d{14})Z_")
NAME = re.compile(r"Metop-([BC])_\d{8}T\d{4}Z_orbit(\d{8}T\d{6})Z_IR_108"
                  r"_W(-?\d+)_E(-?\d+)_S(-?\d+)_N(-?\d+)_([\d.]+)km(?:_\d+)?\.nc$")
KM = 111.2                                       # one degree of latitude
# circular orbits, 412 in 29 days: days after ORBIT0 of a pass over the equator to the north, longitude there;
# as in tools/low_check.py, but 70 s (B) and 100 s (C) later, as measured by ASCAT
ORBITS = {"B": (0.0576024, 292.605623), "C": (0.0018780, 321.836172)}
ORBIT0 = dt.datetime(2026, 11, 28, tzinfo=dt.timezone.utc)
TESTED = (dt.date(2026, 10, 13), dt.date(2026, 12, 9))         # real passes compared with these orbits
SWATH = 1450                                     # km seen on each side of the track
NEAR = 5                                         # minutes allowed between --time and the pass
# channel 4 (10.8 um): central wavenumber (1/cm), EUMETSAT NWP SAF. The band correction is not known,
# so the temperature can be wrong by a few tenths of a degree
WAVENUMBER = {"Metop-B": 931.313, "Metop-C": 930.310}


def nearest_pass(sat, when, box):
    """Calculated time when the satellite passes the middle of the box, the nearest to this time;
    None if it does not see the box within 12 hours."""
    def distance(lat, lon):                      # km from the track; one row for each time
        lat, lon = np.radians(lat), np.radians(lon)
        h = np.sin((lat - lats) / 2) ** 2 + np.cos(lat) * np.cos(lats) * np.sin((lon - lons) / 2) ** 2
        return 2 * np.degrees(np.arcsin(np.sqrt(np.clip(h, 0, 1)))) * KM

    west, east, south, north = box
    first, lon0 = ORBITS[sat]
    seconds = np.arange(-12 * 3600, 12 * 3600 + 1, 10)[:, None]
    days = ((when - ORBIT0).total_seconds() + seconds) / 86400 - first
    u, tilt = 2 * np.pi * days * 412 / 29, np.radians(98.7)
    lats = np.arcsin(np.sin(tilt) * np.sin(u))
    lons = np.radians(lon0 - 360 * days) + np.arctan2(np.cos(tilt) * np.sin(u), np.cos(u))
    middle = distance((south + north) / 2, (west + east) / 2)[:, 0]
    y, x = (k.ravel() for k in np.meshgrid(np.linspace(south, north, 9), np.linspace(west, east, 9)))
    box_km = distance(y, x).min(axis=1)
    found = [i for i in np.flatnonzero((middle[1:-1] < middle[:-2]) & (middle[1:-1] <= middle[2:])) + 1
             if box_km[max(i - 30, 0):i + 31].min() <= SWATH]
    if not found:
        return None
    return when + dt.timedelta(seconds=int(min(seconds[found, 0], key=abs)))


def check_time(sat, when, box):
    """Stop if this is not the time of a pass over the box; only warn on dates where the orbit is not tested."""
    best = nearest_pass(sat, when, box)
    if best and abs(best - when) <= dt.timedelta(minutes=NEAR):
        return
    text = f"{when:%Y-%m-%d %H:%M} UTC is not the time of a pass of Metop-{sat} over this area. "
    text += (f"The nearest pass, calculated: {best + dt.timedelta(seconds=30):%Y-%m-%d %H:%M} UTC, a few minutes more or less."
             if best else "No pass within 12 hours.")
    if TESTED[0] <= when.date() <= TESTED[1]:
        raise Failed("nothing ordered: " + text)
    print(f"  WARNING: {text} The calculation is not tested for this date; check the time yourself.")


def find_orbit(sat, when):
    """(name, start) of the orbit file that contains this time, or None. No login."""
    for day in (when, when - dt.timedelta(days=1)):            # an orbit is listed under the day it starts
        r = requests.get(f"{API}/data/browse/1.0.0/collections/{requests.utils.quote(COLLECTION, safe='')}"
                         f"/dates/{day:%Y/%m/%d}/products", params={"format": "json"}, timeout=TIMEOUT)
        if r.status_code == 404:                 # nothing on this day
            continue
        for product in answer(r, "search").json()["products"]:
            m = ORBIT.match(product["id"])
            if m and m[1] == SATELLITES[sat]:
                start, end = (dt.datetime.strptime(t, "%Y%m%d%H%M%S").replace(tzinfo=when.tzinfo) for t in m.groups()[1:])
                if start <= when < end:
                    return product["id"], start
    return None


def saved(sat, start, box, km):
    """Path of a saved file of this orbit that covers the box on such a grid or a finer one, or None.
    The step is read from the file: the first files say 2km in their names but hold 5 km."""
    for p in glob.glob(os.path.join(glob.escape(paths.folder("avhrr")), "Metop-*.nc")):
        m = NAME.search(p)
        if m and m[1] == sat and m[2] == f"{start:%Y%m%dT%H%M%S}":
            w, e, s, n = map(int, m.groups()[2:6])
            if w <= box[0] and e >= box[1] and s <= box[2] and n >= box[3] and real_km(p) <= 1.02 * km \
                    and not fault(p):
                return p
    return None


def readable(path):
    """True if this is a netCDF-4 file that opens and is not empty."""
    try:
        with h5py.File(path, "r") as f:
            return len(f) > 0
    except OSError:
        return False


def temperature(rad, sat):
    """Temperature (K) of channel 4 from its radiance in mW/(m2 sr cm-1); the file does not name the
    unit. NaN where there is no data (a large negative number). None if the numbers cannot be such a
    radiance: the middle temperature of the image is not between 180 and 330 K.
    cyclone_map.read_avhrr() uses it too, so a file that is downloaded is a file that the map can draw."""
    vc = WAVENUMBER[sat]
    rad = np.where(rad > 0, rad, np.nan).astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = 1.43877523 * vc / np.log(1.19104273e-5 * vc ** 3 / rad + 1)
    if np.isfinite(k).any() and not 180 < np.nanmedian(k) < 330:
        return None
    return k


def fault(path):
    """What is wrong with the image in this file, or None. The size and the temperature are checked
    as in cyclone_map.read_avhrr(), which would refuse the file. No data is a large negative number,
    as there. Empty parts are normal: the area can reach over the edge of the pass."""
    try:
        with h5py.File(path, "r") as f:
            rad, size = f["channel_4"][()], (len(f["lat"]), len(f["lon"]))
            if rad.shape != size or min(size) < 2:
                return "the size of the image does not fit its longitudes and latitudes"
            if not np.any(np.isfinite(rad) & (rad > 0)):
                return "the image is empty (no pixel has a value)"
            if temperature(rad, os.path.basename(path)[:7]) is None:       # the name begins with Metop-B or Metop-C
                return "the image has another calibration than expected"
    except (OSError, KeyError, ValueError, TypeError):
        return "the image cannot be read"
    return None


def real_km(path):
    """Step of the grid from south to north in the file, km; infinite if it cannot be read."""
    try:
        with h5py.File(path, "r") as f:
            lat = f["lat"]
            return abs(float(lat[-1]) - float(lat[0])) / (len(lat) - 1) * KM
    except (OSError, KeyError, ValueError, IndexError, TypeError, ZeroDivisionError):
        return math.inf


def grid(km):
    """Steps of the grid in degrees of longitude and latitude: the same, km wide from south to north.
    From two different steps EUMETSAT makes their mean, so the pixels are narrower from west to east."""
    return [round(km / KM, 4)] * 2


def order(headers, name, box, km):
    """Ask EUMETSAT to cut out the channel and the area. Returns the number of the order."""
    west, east, south, north = box
    chain = {"product": "AVHRRL1", "format": "netcdf4", "filter": {"bands": ["channel_4"]},
             "roi": {"NSWE": [north, south, west, east]}, "projection": "geographic",
             "resample_method": "near", "resample_resolution": grid(km)}
    r = requests.post(f"{API}/epcs/customisations", headers=headers, timeout=TIMEOUT,
                      params={"access_token": headers["Authorization"].split()[1]},
                      files={"product_paths": f"{API}/data/download/1.0.0/collections/"
                                              f"{requests.utils.quote(COLLECTION, safe='')}/products/{name}",
                             "chain_config": json.dumps(chain)})
    if r.status_code == 400:                     # say which names the server knows: a wrong one is refused here
        for what in ("formats", "filters"):
            known = requests.get(f"{API}/epcs/{what}", headers=headers, timeout=TIMEOUT, params={"product": "AVHRRL1"})
            if known.ok:
                print(f"  {what} EUMETSAT offers: " + ", ".join(str(k.get("id")) for k in known.json().get("data", [])))
    return answer(r, "order").json()["data"][0]


def download(headers, output, out, size, max_mb):
    """Download to a .part file, then give it its real name."""
    part, got = free_name(out + ".part"), 0
    with open_file(headers, output) as r, open(part, "xb") as f:
        for block in r.iter_content(1 << 16):
            if got + len(block) > max_mb * 1e6:
                raise Failed(f"stopped: larger than {max_mb:g} MB (--max-mb); the beginning is kept as {part}")
            got += len(block)
            f.write(block)
    if size is not None and got != size:
        raise Failed(f"the file is not complete; it is kept as {part}")
    if not readable(part):
        raise Failed(f"the file is not a readable netCDF-4 file; it is kept as {part}")
    wrong = fault(part)
    if wrong:
        raise Failed(f"{wrong}; the file is kept as {part}")
    out = free_name(out)
    os.rename(part, out)
    print(f"Written: {out} ({got / 1e6:.2f} MB)")


def get_image(headers, name, box, km, out, max_mb, yes):
    job = order(headers, name, box, km)
    print("  ordered; EUMETSAT cuts out one channel and the area (usually a few minutes)")
    try:
        done = wait(headers, job)
        outputs = [o for o in done if o.lower().endswith((".nc", ".nc4"))]
        if len(outputs) != 1:
            raise Failed(f"EUMETSAT prepared {len(outputs)} netCDF files, not 1; nothing downloaded. "
                         f"Prepared: {', '.join(map(os.path.basename, done)) or 'nothing'}")
        with open_file(headers, outputs[0]) as r:              # only the size is read here
            length = r.headers.get("Content-Length", "")
            size = int(length) if length.isdigit() and "Content-Encoding" not in r.headers else None
        if size is None:
            print(f"To download: 1 file, size not told by the server (stops at {max_mb:g} MB)")
        else:
            print(f"To download: 1 file, {size / 1e6:.2f} MB")
            if size > max_mb * 1e6:
                raise Failed(f"not downloaded: larger than {max_mb:g} MB (--max-mb)")
        if agreed(yes):
            download(headers, outputs[0], out, size, max_mb)
        else:
            print("Not downloaded.")
    finally:
        forget(headers, job)


def main():
    ap = argparse.ArgumentParser(description="Download one infrared channel of AVHRR (Metop) over an area.")
    ap.add_argument("--sat", choices=tuple(SATELLITES), required=True, help="Metop-B or Metop-C")
    ap.add_argument("--time", type=utc_time, required=True, metavar='"YYYY-MM-DD HH:MM"',
                    help="time of the pass over the middle of the area, UTC")
    ap.add_argument("--box", nargs=4, type=float, required=True, metavar=("W", "E", "S", "N"))
    ap.add_argument("--km", type=float, default=2, help="step of the grid from south to north, km (default 2; the camera sees about 1)")
    ap.add_argument("--max-mb", type=float, default=10, help="stop if the file is larger (default 10)")
    ap.add_argument("--yes", action="store_true", help="download without asking")
    ap.add_argument("--dry-run", action="store_true", help="show the orbit file found and stop; no login")
    a = ap.parse_args()
    W, E, S, N = a.box
    if not (-180 <= W < E <= 180 and -89 <= S < N <= 89):
        ap.error("--box: W E S N, with W < E (-180 to 180) and S < N (-89 to 89)")
    if not 1 <= a.km <= 20:
        ap.error("--km: from 1 to 20")
    if not 0 < a.max_mb < math.inf:
        ap.error("--max-mb: more than 0")
    box = [math.floor(W), math.ceil(E), math.floor(S), math.ceil(N)]

    try:
        check_time(a.sat, a.time, box)
        found = find_orbit(a.sat, a.time)
        if found is None:
            sys.exit(f"No AVHRR file of Metop-{a.sat} contains {a.time:%Y-%m-%d %H:%M} UTC.")
        name, start = found
        print(f"{a.time:%Y-%m-%d %H:%M}  {name}")
        there = saved(a.sat, start, box, a.km)
        if there:
            print(f"  {os.path.basename(there)}  already there, not downloaded again")
            return
        columns, rows = ((b - c) / d for b, c, d in zip((box[1], box[3]), (box[0], box[2]), grid(a.km)))
        mb = columns * rows * 4 / 1e6                          # 4 bytes a pixel, not compressed
        print(f"  grid of {a.km:g} km: about {columns:.0f} x {rows:.0f} pixels, about {mb:.1f} MB")
        if a.dry_run:
            return
        if mb > a.max_mb:
            raise Failed(f"nothing ordered: about {mb:.1f} MB is more than {a.max_mb:g} MB; "
                         "take a smaller --box, a larger --km or a larger --max-mb")
        file = (f"Metop-{a.sat}_{a.time:%Y%m%dT%H%M}Z_orbit{start:%Y%m%dT%H%M%S}Z_IR_108_"
                "W{}_E{}_S{}_N{}".format(*box) + f"_{a.km:g}km.nc")
        get_image(login(), name, box, a.km, paths.new(file, "avhrr"), a.max_mb, a.yes)
    except (Failed, OSError, KeyError, ValueError) as e:       # requests' errors are OSErrors
        sys.exit(f"AVHRR download failed: {e}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Stopped.")
