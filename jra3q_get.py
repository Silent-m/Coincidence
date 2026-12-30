"""Download sea level pressure of JMA (reanalysis JRA-3Q), and read it.

Source: NSF NCAR, no account. One file every 6 hours (00, 06, 12, 18 UTC) for the whole globe on
a 1.25 degree grid. Recent days: dataset d640001, ready-made files of about 0.5 MB. Older days:
the archive d640000, which has one file per month; its server (OPeNDAP) cuts out the single hour,
about 0.2 MB. There is no order and no queue. The newest days may not be there yet.

A file that is already in data/jra3q is not downloaded again and never replaced.

Example (from the project folder):
  python jra3q_get.py --start 2026-11-28 --end 2026-11-30
  python jra3q_get.py --start 2026-11-29 --hours 12

Output: data/jra3q/anl_surf125.YYYYMMDDHH (GRIB2, the original names). To read them the library
eccodes is needed (pip install eccodes); the download works without it. An hour from the archive
is saved as anl_surf125.YYYYMMDDHH.nc (netCDF4/HDF5, only the sea level pressure; no eccodes needed).
"""
import argparse
import calendar
import datetime as dt
import http.client
import io
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import paths

SITE = "https://osdf-director.osg-htc.org/ncar/gdex/d640001/anl_surf125"
ARCHIVE = "https://tds.gdex.ucar.edu/thredds/dodsC/files/g/d640000/anl_surf125"
HOUR_MB = 1                                      # one hour of the archive must be smaller than this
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
    """Those of the times whose file (from either source) is not in data/jra3q."""
    return [w for w in whens if not any(os.path.exists(os.path.join(paths.folder("jra3q"), file_name(w) + end))
                                        for end in ("", ".nc"))]


def free_name(path):
    """path, or path with _2, _3 ... if a file of that name exists."""
    n, name = 2, path
    while os.path.exists(name):
        name, n = f"{path}_{n}", n + 1
    return name


def fetch(url, room, too_large="Not downloaded: larger than the limit (--max-mb)."):
    """The file as bytes, or None if the server does not have it. Not read if larger than room."""
    for n in range(1, TRIES + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                size = int(r.headers.get("Content-Length") or 0)
                data = b"" if size > room else r.read(int(room) + 1)
            if max(size, len(data)) > room:
                sys.exit(too_large)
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


def dap_shape(dds):
    """The arrays of an OPeNDAP description: [(type, name, (size, ...))], in the order of the data."""
    return [(kind, name, tuple(int(n) for n in re.findall(r"(\d+)\]", dims)))
            for kind, name, dims in re.findall(r"(\w+) ([^\s\[;]+)((?:\[[^\]]*\])+);", dds)]


def dap_arrays(data):
    """{name: array} of an OPeNDAP answer (.dods): a description, then the numbers, big-endian."""
    import numpy as np
    head, mark, body = data.partition(b"\nData:\n")
    if not mark:
        raise OSError(f"unexpected answer of the archive: {data[:200]!r}")
    out, at = {}, 0
    for kind, name, shape in dap_shape(head.decode("utf-8", "replace")):
        code = {"Int16": ">i4", "Int32": ">i4", "Float32": ">f4", "Float64": ">f8"}.get(kind)
        n = int(np.prod(shape))
        if code is None or body[at:at + 8] != 2 * n.to_bytes(4, "big"):   # the length comes twice
            raise OSError(f"unexpected data of the archive: {kind} {name}")
        end = at + 8 + n * int(code[-1])
        if len(body) < end:
            raise OSError("the data of the archive did not arrive completely")
        out.setdefault(name, np.frombuffer(body[at + 8:end], code).reshape(shape))
        at = end
    return out


class Archive:
    """Single hours of the monthly files of d640000."""

    def __init__(self):
        self.months, self.bytes = {}, 0          # bytes: everything received so far

    def ask(self, url, room, query=""):
        # never the whole month: more than one hour is not read
        limit = min(room - self.bytes, HOUR_MB * 1e6)
        data = fetch(url + ("?" + urllib.parse.quote(query, safe=",:%") if query else ""), limit,
                     "JMA download failed: the archive sent more than one hour, or the limit (--max-mb) is reached.")
        self.bytes += len(data or b"")
        return data

    def month(self, when, room):
        """What the monthly file holds: address, name of the pressure, its size, times, lats, lons; or None."""
        key = f"{when:%Y%m}"
        if key not in self.months:
            last = calendar.monthrange(when.year, when.month)[1]
            url = f"{ARCHIVE}/{key}/jra3q.anl_surf125.0_3_1.prmsl-msl-an-ll125.{key}0100_{key}{last}18.nc"
            self.months[key] = None
            if (dds := self.ask(url + ".dds", room)) is not None:
                shape = {}
                for kind, name, size in dap_shape(dds.decode("utf-8", "replace")):
                    shape.setdefault(name, (kind, size))
                field = [n for n, (_, size) in shape.items() if len(size) == 3]
                if len(field) != 1 or not {"time", "lat", "lon"} <= set(shape):
                    raise OSError(f"unexpected contents of the archive file: {', '.join(shape) or dds[:200]!r}")
                das = (self.ask(url + ".das", room) or b"").decode("utf-8", "replace")
                axes = dap_arrays(self.ask(url + ".dods", room, "time,lat,lon") or b"")
                self.months[key] = url, field[0], shape[field[0]], hours(das, axes["time"]), axes["lat"], axes["lon"]
        return self.months[key]

    def hour(self, when, room):
        """The sea level pressure of one hour as the bytes of a small netCDF4/HDF5 file, or None."""
        import h5py
        import numpy as np
        if (month := self.month(when, room)) is None:
            return None
        url, name, (kind, size), times, lat, lon = month
        if when not in times:
            return None
        if size != (len(times), len(lat), len(lon)):
            raise OSError(f"unexpected grid in the archive: {size}")
        mb = len(lat) * len(lon) * (8 if kind == "Float64" else 4) / 1e6
        if mb > HOUR_MB:                         # known before the pressure is asked for
            raise OSError(f"one hour of the archive would be {mb:.1f} MB; not downloaded")
        i = times.index(when)
        data = self.ask(url + ".dods", room, f"{name}[{i}:1:{i}][0:1:{len(lat) - 1}][0:1:{len(lon) - 1}]")
        p = dap_arrays(data or b"")
        p = p[name] if name in p else next(iter(p.values()))
        if p.shape != (1, len(lat), len(lon)) or not (p.min() > 85000 and p.max() < 110000):
            raise OSError("the archive did not send sea level pressure in Pa for one hour")
        f = io.BytesIO()
        with h5py.File(f, "w") as h:
            h.attrs["source"] = f"JRA-3Q, JMA; NSF NCAR d640000, {url.rsplit('/', 1)[1]}"
            h.attrs["time"] = f"{when:%Y-%m-%d %H:%M} UTC"
            for k, v, units in (("lat", lat, "degrees_north"), ("lon", lon, "degrees_east"), ("prmsl", p[0], "Pa")):
                d = h.create_dataset(k, data=v.astype(v.dtype.newbyteorder("=")), compression="gzip", shuffle=True)
                d.attrs["units"] = units
            for n, k in enumerate(("lat", "lon")):
                h[k].make_scale(k)
                h["prmsl"].dims[n].attach_scale(h[k])
        return f.getvalue()


def hours(das, values):
    """The times (UTC) of the time axis, from its description: "hours since 1947-09-01 00:00" or alike."""
    block = re.search(r"\btime \{(.*?)\}", das, re.S)
    m = block and re.search(r'units "(hour|minute|second|day)s? since (\d+)-(\d+)-(\d+)(?:[T ]+(\d+)(?::(\d+))?)?', block[1])
    if not m:
        raise OSError("the archive file does not tell the units of its times")
    start = dt.datetime(*(int(v or 0) for v in m.groups()[1:]), tzinfo=dt.timezone.utc)
    return [start + dt.timedelta(**{m[1] + "s": float(v)}) for v in values]


def save(data, out):
    """Write to a .part file, then give it its real name. Never replaces a file."""
    part = free_name(out + ".part")
    with open(part, "xb") as f:
        f.write(data)
    if not out.endswith(".nc") and (data[:4] != b"GRIB" or data[-4:] != b"7777"):    # begin and end of GRIB
        raise OSError(f"the file is not a complete GRIB file; it is kept as {part}")
    if os.path.exists(out):
        raise OSError(f"{out} appeared during the download; the new file is kept as {part}")
    os.rename(part, out)


def read_pressure(name):
    """lats (from south to north), lons, hPa of one anl_surf125 file. ImportError: no eccodes;
    OSError or ValueError: damaged, or without sea level pressure."""
    if name.endswith(".nc"):                     # one hour of the archive
        import h5py
        with h5py.File(name, "r") as h:
            if not all(k in h for k in ("lat", "lon", "prmsl")):
                raise ValueError(f"{os.path.basename(name)}: no sea level pressure in the file")
            lat, lon, p = (h[k][:].astype(float) for k in ("lat", "lon", "prmsl"))
        rows, cols = lat.argsort(), lon.argsort()
        return lat[rows], lon[cols], p[rows][:, cols] / 100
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
    got, absent, archive = 0, [], Archive()
    try:
        for when in todo:
            name = file_name(when)
            data = fetch(f"{SITE}/{when:%Y%m}/{name}", a.max_mb * 1e6 - got - archive.bytes)
            if data is not None:
                got += len(data)
            else:                                # no longer among the recent days
                name += ".nc"
                data = archive.hour(when, a.max_mb * 1e6 - got)
            if data is None:
                absent.append(when)
                print(f"  {file_name(when)}  NOT FOUND")
                continue
            out = paths.new(name, "jra3q")
            save(data, out)
            print(f"Written: {out}  {len(data) / 1e6:.2f} MB")
    except (OSError, http.client.HTTPException) as e:        # no network, server error, disk full ...
        sys.exit(f"JMA download failed: {type(e).__name__}: {e}")
    print(f"Downloaded: {(got + archive.bytes) / 1e6:.2f} MB")
    if absent:
        sys.exit(f"{len(absent)} file(s) not found.")


if __name__ == "__main__":
    main()
