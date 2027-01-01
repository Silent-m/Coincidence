"""Download ASCAT wind (speed and direction at 10 m over the sea), only the part of a pass over an area.

Source: NASA PO.DAAC, "ASCAT Level 2 Ocean Surface Wind Vectors Optimized for Coastal Ocean"
(12.5 km), Metop-B and Metop-C, made by KNMI for EUMETSAT OSI SAF. One file is one orbit
(about 3.5 MB). NASA's OPeNDAP server cuts out the scan lines over the area, so only these
are downloaded: usually a few hundred kB. If that does not work for a pass, nothing more is
downloaded for it; --whole takes the whole file instead.

Nothing is downloaded twice. The positions of every 10th scan line of an orbit are saved once;
the lines between them are worked out from these. So the program knows, without a login, which
lines an area needs, also a small area between two saved lines, and downloads only those that
are not in data/ascat yet.

Needs a free NASA Earthdata account. The user name and password are asked at run time. They are
kept only if "Remember keys and passwords on this computer" is ticked in the interface (see logins.py).

Example (from the project folder; times are UTC, any minute of the pass over the area):
  python ascat_get.py --sat C --time "2026-11-29 22:13" "2026-11-29 23:53" --box 143 190 40 64

--box W E S N in degrees; across the 180 meridian write E above 180 (190 = 170 W).
Output: data/ascat/<original name>_lines<first>-<last>.nc (or the original name with
--whole), and positions_<original name>_lines<number>_step<step>.nc with the positions.
A file that is already there is never replaced.
Credit to show with the data: copyright (year) EUMETSAT.
"""
import argparse
import datetime as dt
import getpass
import glob
import io
import os
import re
import sys
import xml.etree.ElementTree as ET

import earthaccess
import h5py
import numpy as np
import requests

import logins
import paths

OPENDAP = "https://opendap.earthdata.nasa.gov/collections"
ARCHIVE = "https://archive.podaac.earthdata.nasa.gov/"
VARIABLES = ("lat", "lon", "time", "wind_speed", "wind_dir", "wvc_quality_flag")
STEP = 10                                       # every 10th scan line (125 km) to find the area
TIMEOUT = 120
OLD_FORMAT = "whole orbit in the older netCDF format, which the picture cannot read"
WITHOUT_WHOLE = "The same command without --whole downloads the lines that the picture needs."


class Failed(Exception):
    """This pass could not be downloaded; the text says why."""


def utc_time(text):
    return dt.datetime.strptime(text, "%Y-%m-%d %H:%M")


def try_login(name, password):
    """Log in to NASA Earthdata with this name and password. Returns the login, or None if they are refused."""
    given = {"EARTHDATA_USERNAME": name, "EARTHDATA_PASSWORD": password}
    before = {k: os.environ.get(k) for k in (*given, "EARTHDATA_TOKEN")}
    os.environ.pop("EARTHDATA_TOKEN", None)     # it would be used instead of the name and password
    os.environ.update(given)
    try:
        auth = earthaccess.login(strategy="environment", persist=False)
        return auth if auth.authenticated else None
    except Exception as e:                      # only a refusal; no network and the like go on
        if type(e).__name__ == "LoginAttemptFailure":
            return None
        raise
    finally:
        for k, v in before.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def login():
    """The kept login, or the one typed now; without the box in the interface, earthaccess asks as before."""
    if not logins.remembered():
        return earthaccess.login(persist=False)
    kept = logins.use("earthdata")
    if kept:
        auth = try_login(*kept)
        if auth:
            return auth
        print("The saved NASA Earthdata login was refused.")
    name = input("NASA Earthdata user name: ").strip()
    password = getpass.getpass("NASA Earthdata password (not shown while you type): ")
    auth = try_login(name, password)
    if not auth:
        raise Failed("NASA Earthdata refused the user name or the password")
    print("Login saved in the Windows Credential Manager." if logins.save("earthdata", name, password)
          else "Windows did not save the login; it will be asked again.")
    return auth


def find_granule(sat, time):
    """The orbit file that contains this time, or None. Search only, no login."""
    found = earthaccess.search_data(short_name=f"ASCAT{sat}-L2-Coastal",
                                    temporal=(time.isoformat(), time.isoformat()), count=5)
    return found[0] if found else None


def fetch(session, url, max_mb, params=None):
    """The answer of the server as bytes; stops as soon as it is larger than max_mb."""
    with session.get(url, params=params, timeout=TIMEOUT, stream=True) as r:
        if r.status_code != 200:
            raise Failed(f"the server answered {r.status_code} {r.reason}")
        data = bytearray()
        for block in r.iter_content(1 << 16):
            data += block
            if len(data) > max_mb * 1e6:
                raise Failed(f"stopped: larger than {max_mb:g} MB (--max-mb)")
    return bytes(data)


def is_netcdf(data):
    return data[:8] == b"\x89HDF\r\n\x1a\n" or data[:3] == b"CDF"


def file_shape(dmr):
    """(scan lines, cells) from OPeNDAP's description of the file."""
    root = ET.fromstring(dmr)
    ns = root.tag[:root.tag.index("}") + 1] if root.tag.startswith("{") else ""
    size = {"/" + d.get("name"): int(d.get("size")) for d in root.iter(ns + "Dimension")}
    shapes = {v.get("name"): tuple(size.get(d.get("name")) for d in v.findall(ns + "Dim")) for v in root}
    shape = shapes.get("lat", ())
    if len(shape) != 2 or None in shape or any(shapes.get(v) != shape for v in VARIABLES):
        raise Failed("the file is not built as expected")
    return shape


def cut(session, base, names, lines, cells, max_mb):
    """The chosen variables on the scan lines (first, step, last) as a netCDF-4 file in memory."""
    part = "[{}:{}:{}][0:1:{}]".format(*lines, cells - 1)
    data = fetch(session, base + ".dap.nc4", max_mb, {"dap4.ce": ";".join(f"/{n}{part}" for n in names)})
    if data[:8] != b"\x89HDF\r\n\x1a\n":
        raise Failed("the server did not send a netCDF-4 file")
    return data


def degrees(f, name):
    """Latitude or longitude in degrees, NaN where missing."""
    d = f[name]
    raw = d[...]
    bad = ~np.isfinite(raw)
    if "_FillValue" in d.attrs:
        bad |= raw == np.ravel(d.attrs["_FillValue"])[0]
    scale, offset = (np.ravel(d.attrs.get(k, v))[0] for k, v in (("scale_factor", 1), ("add_offset", 0)))
    return np.where(bad, np.nan, raw * float(scale) + float(offset))


def all_lines(lat, lon, step, n_lines):
    """Positions of every scan line, from those of every step-th line: the lines between lie on
    the straight way between their two neighbours, worked out on the sphere, so that the 180
    meridian and the poles make no trouble. The lines after the last known one go on the same way."""
    if len(lat) < 2:
        return lat, lon
    a, b = np.radians(lat), np.radians(lon)
    known = np.stack([np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a)], axis=-1)
    n = np.arange(n_lines)
    before = np.minimum(n // step, len(lat) - 2)
    part = ((n - before * step) / step)[:, None, None]
    x, y, z = np.moveaxis(known[before] + part * (known[before + 1] - known[before]), -1, 0)
    every_lat, every_lon = np.degrees(np.arctan2(z, np.hypot(x, y))), np.degrees(np.arctan2(y, x))
    every_lat[::step], every_lon[::step] = lat, lon    # the known lines as they are
    return every_lat, every_lon


def lines_in_box(lat, lon, box, step, n_lines):
    """[(first, last)] scan lines over the box, one pair for each time the orbit crosses it.
    lat, lon: the positions of every step-th line. Each pair runs from the known line before
    the first line over the box to the known line after the last one."""
    W, E, S, N = box
    lat, lon = all_lines(lat, lon, step, n_lines)
    inside = ((lat >= S) & (lat <= N) & ((lon - W) % 360 <= E - W)).any(axis=1)
    hit = np.flatnonzero(inside) * (1 if len(lat) == n_lines else step)
    if not hit.size:
        return []
    return [(max((int(g[0]) - 1) // step, 0) * step, min(-(-(int(g[-1]) + 1) // step) * step, n_lines - 1))
            for g in np.split(hit, np.flatnonzero(np.diff(hit) > 2 * step) + 1)]


def runs(numbers):
    """[(first, last)] of the unbroken runs in a sorted list of numbers."""
    n = np.asarray(numbers, dtype=int)
    return [(int(r[0]), int(r[-1])) for r in np.split(n, np.flatnonzero(np.diff(n) > 1) + 1) if r.size]


def text(lines):
    return ", ".join(f"{first}-{last}" for first, last in lines)


def saved_files(start, end):
    """[(path, numbers in the name)] of the files in data/ascat named start + end (a pattern);
    _2, _3 ... may follow."""
    pattern = re.compile(re.escape(start) + end + r"(?:_\d+)?\.nc")
    found = [(p, pattern.fullmatch(os.path.basename(p)))
             for p in sorted(glob.glob(os.path.join(glob.escape(paths.folder("ascat")), "*.nc")))]
    return [(p, [int(n) for n in m.groups()]) for p, m in found if m]


def complete(source, names, shape):
    """True if the file (path or bytes) can be read and holds these variables in this shape.
    The last lines are read too: a file that was cut off fails there."""
    try:
        with h5py.File(io.BytesIO(source) if isinstance(source, bytes) else source, "r") as f:
            return all(n in f and f[n].shape == shape and f[n][-1:].size for n in names)
    except (OSError, KeyError, ValueError, AttributeError):
        return False


def old_format(source):
    """True if this file (path or bytes) is in the older netCDF format, which the picture cannot read."""
    if isinstance(source, bytes):
        return source[:3] == b"CDF"
    try:
        with open(source, "rb") as f:
            return f.read(3) == b"CDF"
    except OSError:
        return False


def saved_old(name):
    """Paths of the whole orbit files in the older netCDF format."""
    return [p for p, _ in saved_files(name, "") if old_format(p)]


def saved_whole(name):
    """Path of the whole orbit file that the picture can read, or None."""
    for p, _ in saved_files(name, ""):
        if old_format(p):                       # see nothing_to_do
            continue
        try:
            with h5py.File(p, "r") as f:
                if complete(p, VARIABLES, f["lat"].shape):
                    return p
        except (OSError, KeyError, ValueError):
            pass
        print(f"  {os.path.basename(p)}  cannot be read completely, not counted")
    return None


def saved_positions(name):
    """(lat, lon, scan lines of the orbit, cells, step) from the saved positions, or None."""
    for p, (n_lines, step) in saved_files(f"positions_{name}", r"_lines(\d+)_step(\d+)"):
        try:
            with h5py.File(p, "r") as f:
                lat, lon = degrees(f, "lat"), degrees(f, "lon")
        except (OSError, KeyError, ValueError):
            continue
        if lat.ndim == 2 and lat.shape == lon.shape and len(lat) == len(range(0, n_lines, step)):
            return lat, lon, n_lines, lat.shape[1], step
    return None


def saved_lines(name, cells):
    """The scan lines of this orbit that are saved in readable parts."""
    lines = set()
    for p, (first, last) in saved_files(name, r"_lines(\d+)-(\d+)"):
        if complete(p, VARIABLES, (last - first + 1, cells)):
            lines.update(range(first, last + 1))
        else:
            print(f"  {os.path.basename(p)}  cannot be read completely, not counted")
    return lines


def compare(name, box, positions):
    """(lines the box needs, lines of them not saved yet), both as [(first, last)]."""
    lat, lon, n_lines, cells, step = positions
    needed = lines_in_box(lat, lon, box, step, n_lines)
    if not needed:
        raise Failed("this orbit does not cross the area")
    have = saved_lines(name, cells)
    return needed, runs(sorted({n for a, b in needed for n in range(a, b + 1)} - have))


def new_path(stem):
    """A free path in data/ascat: stem.nc, or stem_2.nc ... if a damaged file has the name."""
    out, n = paths.new(stem + ".nc", "ascat"), 1
    while os.path.exists(out):
        n += 1
        out = paths.new(f"{stem}_{n}.nc", "ascat")
    return out


def nothing_to_do(name, box, whole):
    """True if everything asked for is saved. Says what is there and what is missing.
    Only reads the disk: no login, no internet.
    A whole orbit in the older netCDF format counts only with --whole: the picture cannot read it,
    but the same file must not come twice."""
    if saved_whole(name):
        print(f"  {name}.nc  whole orbit already there, nothing to download")
        return True
    old = saved_old(name)
    for p in old:
        print(f"  {os.path.basename(p)}  {OLD_FORMAT}" + ("" if whole else "; not counted, the file stays"))
    positions = saved_positions(name)
    if positions is None:
        if whole and old:
            print(f"  whole orbit already there, nothing to download. {WITHOUT_WHOLE}")
            return True
        print("  positions of this orbit not saved yet: the lines needed are not known before the download")
        return False
    try:
        needed, missing = compare(name, box, positions)
    except Failed:
        if whole and old:
            print("  whole orbit already there, nothing to download; this orbit does not cross the area")
            return True
        if whole:                               # the whole file was asked for: let it come
            return False
        raise
    if not missing:
        print(f"  scan lines {text(needed)}  already there, nothing to download")
        return True
    print(f"  scan lines needed: {text(needed)}; not saved yet: {text(missing)}")
    if whole and old:
        print(f"  whole orbit already there, nothing to download. {WITHOUT_WHOLE}")
        return True
    return False


def save(data, out):
    """Write a new file; an existing one is never replaced."""
    with open(out, "xb") as f:
        f.write(data)
    print(f"  Written: {out} ({len(data) / 1e6:.2f} MB)")


def get_cut(session, granule, name, box, max_mb):
    """Download the scan lines over the box that are not saved yet. Returns the MB downloaded."""
    base = f"{OPENDAP}/{granule['meta']['collection-concept-id']}/granules/{granule['umm']['GranuleUR']}"
    used, positions = 0, saved_positions(name)
    if positions is None:
        dmr = fetch(session, base + ".dmr.xml", max_mb)
        n_lines, cells = file_shape(dmr)
        coarse = cut(session, base, ("lat", "lon"), (0, STEP, n_lines - 1), cells, max_mb)
        used = (len(dmr) + len(coarse)) / 1e6
        if not complete(coarse, ("lat", "lon"), (len(range(0, n_lines, STEP)), cells)):
            raise Failed("the positions sent by the server are not complete")
        save(coarse, new_path(f"positions_{name}_lines{n_lines}_step{STEP}"))
        with h5py.File(io.BytesIO(coarse), "r") as f:
            positions = degrees(f, "lat"), degrees(f, "lon"), n_lines, cells, STEP
    cells = positions[3]
    needed, missing = compare(name, box, positions)
    if not missing:
        print(f"  scan lines {text(needed)}  already there, not downloaded again")
    for first, last in missing:
        data = cut(session, base, VARIABLES, (first, 1, last), cells, max_mb - used)
        used += len(data) / 1e6
        if not complete(data, VARIABLES, (last - first + 1, cells)):
            raise Failed("the part sent by the server is not complete")
        save(data, new_path(f"{name}_lines{first}-{last}"))
    return used


def get_whole(session, granule, name, max_mb):
    """Download the whole orbit file. Returns the MB downloaded."""
    links = [u for u in granule.data_links(access="external") if u.startswith(ARCHIVE) and u.endswith(".nc")]
    if not links:
        raise Failed("no download address found")
    data = fetch(session, links[0], max_mb)
    if not is_netcdf(data):
        raise Failed("the server did not send a netCDF file")
    save(data, new_path(name))
    if old_format(data):
        print(f"  {OLD_FORMAT}. {WITHOUT_WHOLE}")
    return len(data) / 1e6


def main():
    ap = argparse.ArgumentParser(description="Download ASCAT wind over an area.")
    ap.add_argument("--sat", choices=("B", "C"), required=True, help="Metop-B or Metop-C")
    ap.add_argument("--time", nargs="+", type=utc_time, required=True, metavar='"YYYY-MM-DD HH:MM"',
                    help="time of the pass over the area, UTC; one or more")
    ap.add_argument("--box", nargs=4, type=float, required=True, metavar=("W", "E", "S", "N"))
    ap.add_argument("--whole", action="store_true",
                    help="download whole orbit files (about 3.5 MB each), if the area is not already covered")
    ap.add_argument("--max-mb", type=float, default=5, help="stop if a pass needs more than this (default 5)")
    ap.add_argument("--dry-run", action="store_true",
                    help="show the files found, what is saved and what is missing, and stop; no login")
    a = ap.parse_args()
    W, E, S, N = a.box
    if not (W < E <= W + 360 and -90 <= S < N <= 90):
        ap.error("--box: W E S N, with W < E and S < N")

    todo, seen, failed = {}, set(), 0
    try:
        for time in sorted(set(a.time)):
            granule = find_granule(a.sat, time)
            if granule is None:
                failed += 1
                print(f"{time:%Y-%m-%d %H:%M}  no file found")
                continue
            name = os.path.basename(granule["umm"]["GranuleUR"]).removesuffix(".nc")
            size = granule.size                 # a number, or a function in older earthaccess
            size = size() if callable(size) else size
            print(f"{time:%Y-%m-%d %H:%M}  {name}  (whole file {size:.1f} MB)")
            if name in seen:                    # two times in one orbit: one download
                continue
            seen.add(name)
            try:
                if not nothing_to_do(name, a.box, a.whole):
                    todo[name] = granule
            except Failed as e:
                failed += 1
                print(f"  NOT DOWNLOADED: {e}")
        if todo and not a.dry_run:
            session = login().get_session()
            total = 0
            for name, granule in todo.items():
                print(name)
                try:
                    total += (get_whole(session, granule, name, a.max_mb) if a.whole
                              else get_cut(session, granule, name, a.box, a.max_mb))
                except (Failed, requests.RequestException, OSError, ET.ParseError) as e:
                    failed += 1
                    print(f"  NOT DOWNLOADED: {e}")
            print(f"Downloaded: {total:.2f} MB")
    except Exception as e:                      # catalogue or login: many kinds of error
        sys.exit(f"ASCAT download failed: {e}")
    if failed:
        sys.exit(f"{failed} pass(es) not downloaded." + ("" if a.whole or a.dry_run else
                 " The same command with --whole takes whole files (about 3.5 MB each)."))


if __name__ == "__main__":
    main()
