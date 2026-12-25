"""Download ASCAT wind (speed and direction at 10 m over the sea), only the part of a pass over an area.

Source: NASA PO.DAAC, "ASCAT Level 2 Ocean Surface Wind Vectors Optimized for Coastal Ocean"
(12.5 km), Metop-B and Metop-C, made by KNMI for EUMETSAT OSI SAF. One file is one orbit
(about 3.5 MB). NASA's OPeNDAP server cuts out the scan lines over the area, so only these
are downloaded: usually a few hundred kB. If that does not work for a pass, nothing more is
downloaded for it; --whole takes the whole file instead.

Needs a free NASA Earthdata account. The user name and password are asked at run time and
never stored.

Example (from the project folder; times are UTC, any minute of the pass over the area):
  python ascat_get.py --sat C --time "2026-11-29 22:13" "2026-11-29 23:53" --box 143 190 40 64

--box W E S N in degrees; across the 180 meridian write E above 180 (190 = 170 W).
Output: data/ascat/<original name>_lines<first>-<last>.nc (or the original name with
--whole). A file that is already there is never replaced.
Credit to show with the data: copyright (year) EUMETSAT.
"""
import argparse
import datetime as dt
import io
import os
import sys
import xml.etree.ElementTree as ET

import earthaccess
import h5py
import numpy as np
import requests

import paths

OPENDAP = "https://opendap.earthdata.nasa.gov/collections"
ARCHIVE = "https://archive.podaac.earthdata.nasa.gov/"
VARIABLES = ("lat", "lon", "time", "wind_speed", "wind_dir", "wvc_quality_flag")
STEP = 10                                       # every 10th scan line (125 km) to find the area
TIMEOUT = 120


class Failed(Exception):
    """This pass could not be downloaded; the text says why."""


def utc_time(text):
    return dt.datetime.strptime(text, "%Y-%m-%d %H:%M")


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


def lines_in_box(lat, lon, box, step, n_lines):
    """[(first, last)] scan lines over the box, one pair for each time the orbit crosses it.
    One step is added at both ends, because only every step-th line was looked at."""
    W, E, S, N = box
    inside = ((lat >= S) & (lat <= N) & ((lon - W) % 360 <= E - W)).any(axis=1)
    hit = np.flatnonzero(inside)
    if not hit.size:
        return []
    return [(max(int(g[0]) - 1, 0) * step, min((int(g[-1]) + 1) * step, n_lines - 1))
            for g in np.split(hit, np.flatnonzero(np.diff(hit) > 2) + 1)]


def save(data, out):
    """Write a new file; an existing one is never replaced."""
    with open(out, "xb") as f:
        f.write(data)
    print(f"  Written: {out} ({len(data) / 1e6:.2f} MB)")


def get_cut(session, granule, name, box, max_mb):
    """Download the scan lines over the box. Returns the MB downloaded."""
    base = f"{OPENDAP}/{granule['meta']['collection-concept-id']}/granules/{granule['umm']['GranuleUR']}"
    dmr = fetch(session, base + ".dmr.xml", max_mb)
    n_lines, cells = file_shape(dmr)
    coarse = cut(session, base, ("lat", "lon"), (0, STEP, n_lines - 1), cells, max_mb)
    used = (len(dmr) + len(coarse)) / 1e6
    with h5py.File(io.BytesIO(coarse), "r") as f:
        groups = lines_in_box(degrees(f, "lat"), degrees(f, "lon"), box, STEP, n_lines)
    if not groups:
        raise Failed("this orbit does not cross the area")
    for first, last in groups:
        out = paths.new(f"{name}_lines{first}-{last}.nc", "ascat")
        if os.path.exists(out):
            print(f"  {os.path.basename(out)}  already there, not downloaded again")
            continue
        data = cut(session, base, VARIABLES, (first, 1, last), cells, max_mb - used)
        used += len(data) / 1e6
        with h5py.File(io.BytesIO(data), "r") as f:
            if any(v not in f or f[v].shape != (last - first + 1, cells) for v in VARIABLES):
                raise Failed("the part sent by the server is not complete")
        save(data, out)
    return used


def get_whole(session, granule, name, max_mb):
    """Download the whole orbit file. Returns the MB downloaded."""
    out = paths.new(name + ".nc", "ascat")
    if os.path.exists(out):
        print(f"  {name}.nc  already there, not downloaded again")
        return 0
    links = [u for u in granule.data_links(access="external") if u.startswith(ARCHIVE) and u.endswith(".nc")]
    if not links:
        raise Failed("no download address found")
    data = fetch(session, links[0], max_mb)
    if not is_netcdf(data):
        raise Failed("the server did not send a netCDF file")
    save(data, out)
    return len(data) / 1e6


def main():
    ap = argparse.ArgumentParser(description="Download ASCAT wind over an area.")
    ap.add_argument("--sat", choices=("B", "C"), required=True, help="Metop-B or Metop-C")
    ap.add_argument("--time", nargs="+", type=utc_time, required=True, metavar='"YYYY-MM-DD HH:MM"',
                    help="time of the pass over the area, UTC; one or more")
    ap.add_argument("--box", nargs=4, type=float, required=True, metavar=("W", "E", "S", "N"))
    ap.add_argument("--whole", action="store_true", help="download whole orbit files (about 3.5 MB each)")
    ap.add_argument("--max-mb", type=float, default=5, help="stop if a pass needs more than this (default 5)")
    ap.add_argument("--dry-run", action="store_true", help="show the files found and stop; no login")
    a = ap.parse_args()
    W, E, S, N = a.box
    if not (W < E <= W + 360 and -90 <= S < N <= 90):
        ap.error("--box: W E S N, with W < E and S < N")

    todo, failed = {}, 0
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
            todo[name] = granule                # two times in one orbit: one download
        if todo and not a.dry_run:
            session = earthaccess.login(persist=False).get_session()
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
