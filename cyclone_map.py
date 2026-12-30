"""Pictures of the Cyclone tab, for the time of one pass. No internet.

Main picture: clouds, pressure lines, wind and centres.

Layers, each from files that are already in the folder:
  clouds  Himawari-9 band 13 (data/himawari, from himawari_get.py), the nearest image; where
          Himawari-9 does not see the centre: AVHRR 10.8 um of Metop-B or Metop-C (data/avhrr, from
          avhrr_get.py), or else Meteosat 10.8 um (data/meteosat, from meteosat_get.py)
  era5    ERA5 sea level pressure (data/era5), calculated for the time from the hours around it
  jma     JRA-3Q sea level pressure of JMA (data/jra3q, every 6 hours), the nearest time;
          needs the library eccodes (not for hours from NCAR's archive, .nc)
  wind    ASCAT wind (data/ascat, from ascat_get.py), the pass nearest in time over the centre;
          saved parts of one orbit are joined

Every layer keeps its own time. A layer that is too old, missing or damaged is left out, with the reason.
Clouds are not corrected for the slanted view: at 57 N a cloud 9 km high is drawn about 20 km too
far from the satellite.

Wind speed map: the same ASCAT pass, every 12.5 km cell in colour, with the highest wind.

Four small maps, same area and centres, from ERA5 (data/era5, a model, not a measurement):
  vapour, cloud   total water vapour and cloud liquid water at the full hour nearest to the pass
  rain            rain and snow of the hour with the pass
  rain24          rain and snow of the 24 hours up to the last full hour before the pass

Water vapour transport: a wide map of the whole ERA5 file (data/era5, --vars transport), for one hour
of that file, with the path of the cyclone. It does not decide whether a band is an atmospheric river.
"""

import bz2
import datetime as dt
import math
import os
import re
import struct

import matplotlib
import numpy as np
from matplotlib import patheffects
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import PolyCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

import cyclone
import jra3q_get
import pass_preview
from coincidence import R_EARTH

LAYERS = ("clouds", "era5", "jma", "wind", "centres")
HALF_KM = 1200                 # the map reaches this far from the centre
STEP_KM = 2                    # pixel of the cloud picture
MAX_AGE = {"clouds": 30 * 60, "jma": 3 * 3600, "wind": 6 * 3600}   # seconds from the picture time
LEVELS = np.arange(880, 1081, 4)
# colours of the clouds from cold to warm: matplotlib's name, the part of it that is used (without the darkest
# red and grey, on which the lines are hard to see) and the white edge of the pressure lines; the first is the usual one
CLOUD_COLOURS = {"yellow": ("YlGnBu_r", 0, 1, 2.4), "red": ("RdYlBu_r", 0, 0.86, 4), "grey": ("gray_r", 0, 0.68, 3.4)}
COLOUR = {"era5": "black", "jma": "#E65100", "wind": "#6A1B9A", "shore": "#C2185B", "centre": "#FFD600"}
# small maps: name in the ERA5 files, unit (see cyclone.Pressure), colours, limits of the colour steps
SMALL = {"vapour": ("tcwv", 1, "YlGnBu", (0, 2, 4, 6, 8, 10, 15, 20, 25, 30, 40, 50)),
         "cloud": ("tclw", 1, "BuPu", (0.05, 0.1, 0.2, 0.3, 0.4, 0.6, 0.8, 1)),
         "rain": ("tp", 0.001, "GnBu", (0.1, 0.25, 0.5, 1, 2, 4, 8, 15)),
         "rain24": ("tp", 0.001, "GnBu", (1, 2, 5, 10, 20, 30, 50, 75, 100))}
# water vapour transport, kg/(m s): the first step is the usual lower limit of an atmospheric river
TRANSPORT_STEPS = (250, 300, 400, 500, 600, 800, 1000, 1250, 1500)
TRANSPORT_KM = 1000            # the highest transport is looked for this far from the centre
TRANSPORT_DAYS = 5             # hours up to this many days before and after the path are offered
BROKEN = (OSError, EOFError, KeyError, ValueError, IndexError, TypeError, struct.error)
# Himawari full image, 2 km: satellite longitude, scale and offset of columns and lines, km
GRID = {"sub": 140.7, "cf": 20466275, "lf": 20466275, "co": 2750.5, "lo": 2750.5,
        "dist": 42164.0, "req": 6378.137, "rpol": 6356.7523}
# Meteosat full image (SEVIRI, 0 degree service), 3 km, 3712 x 3712 pixels, the same way
METEOSAT = {"sub": 0.0, "cf": 13642337, "lf": 13642337, "co": 1857, "lo": 1857,
            "dist": 42164.0, "req": 6378.169, "rpol": 6356.5838}
METEOSAT_LINES = 3712
METEOSAT_S = 750               # the image is made from south to north, in 12.5 minutes
METEOSAT_NAME = re.compile(r"(MSG[1-4])_(\d{8}T\d{6})Z_IR_108_W(-?\d+)_E(-?\d+)_S(-?\d+)_N(-?\d+)(?:_\d+)?\.nat$")
# channel IR 10.8 um: wavenumber (1/cm), alpha, beta of Meteosat-8, 9, 10 and 11, by the satellite number in the file
METEOSAT_IR = {321: ("Meteosat-8", 930.647, 0.9983, 0.625), 322: ("Meteosat-9", 931.7, 0.9983, 0.64),
               323: ("Meteosat-10", 929.842, 0.9983, 0.6084), 324: ("Meteosat-11", 931.122, 0.9983, 0.6256)}
# AVHRR on Metop, channel 4 (10.8 um), from avhrr_get.py: central wavenumber (1/cm), EUMETSAT NWP SAF.
# The band correction is not known, so the temperature can be wrong by a few tenths of a degree
AVHRR_NAME = re.compile(r"(Metop-[BC])_(\d{8}T\d{4})Z_orbit\d{8}T\d{6}Z_IR_108_.*\.nc$")
AVHRR_IR = {"Metop-B": 931.313, "Metop-C": 930.310}
STRIP = 550                    # lines of one strip
# wind speed map: size of an ASCAT cell (km), limits of the colour steps (m/s), always the same
CELL_KM = 12.5
SPEED_STEPS = (0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 30)
LINES_PER_S = STRIP / 60       # the image is made from north to south, about one strip a minute
# ASCAT quality marks that make a wind unusable, with their usual bits
BAD = {"knmi_quality_control_fails": 131072, "variational_quality_control_fails": 65536,
       "wind_inversion_not_successful": 8192}


class Missing(Exception):
    """This layer cannot be drawn. kind: "none" (no file near this time), "part" (only some
    strips), "meteosat" (no Meteosat image near this time; detail: the area W E S N to download),
    "meteosat_bad" (the nearest one is damaged; detail: that area and the text),
    "avhrr_bad" (damaged AVHRR files were passed over; the clouds can still be there; text in detail),
    "unseen" (outside the image), "library" or "bad" (damaged file, text in detail)."""

    def __init__(self, kind, detail=None):
        super().__init__(kind)
        self.kind, self.detail = kind, detail


def unflat(x, y, centre):
    """Longitude and latitude of points on the flat map (the reverse of pass_preview.flat)."""
    r, p0 = np.maximum(np.hypot(x, y), 1e-9), math.radians(centre[1])
    c = r / R_EARTH
    lat = np.arcsin(np.clip(np.cos(c) * math.sin(p0) + y * np.sin(c) * math.cos(p0) / r, -1, 1))
    lon = np.arctan2(x * np.sin(c), r * math.cos(p0) * np.cos(c) - y * math.sin(p0) * np.sin(c))
    return centre[0] + np.degrees(lon), np.degrees(lat)


# ─── clouds ───────────────────────────────────────────────────────────────────
def line_column(lon, lat, g):
    """Line and column (from 0) in the full image; NaN where the satellite does not see the place."""
    q = (g["rpol"] / g["req"]) ** 2
    c, d = np.arctan(q * np.tan(np.radians(lat))), np.radians(lon - g["sub"])
    rl = g["rpol"] / np.sqrt(1 - (1 - q) * np.cos(c) ** 2)
    out, r2, r3 = rl * np.cos(c) * np.cos(d), -rl * np.cos(c) * np.sin(d), rl * np.sin(c)
    r1 = g["dist"] - out
    seen = r1 * out - r2 ** 2 - r3 ** 2 / q > 0
    col = g["co"] + np.degrees(np.arctan(-r2 / r1)) * g["cf"] / 65536 - 1
    line = g["lo"] + np.degrees(np.arcsin(-r3 / np.sqrt(r1 ** 2 + r2 ** 2 + r3 ** 2))) * g["lf"] / 65536 - 1
    return np.where(seen, line, np.nan), np.where(seen, col, np.nan)


def read_strip(path):
    """One strip of Himawari Standard Data: temperature (K) and the geometry of the image."""
    with bz2.open(path) as f:
        b = f.read()
    at, p = {}, 0
    for _ in range(struct.unpack_from("<H", b, 3)[0]):              # header blocks
        n = b[p]
        at[n] = p
        p += struct.unpack_from("<I" if n == 10 else "<H", b, p + 1)[0]
    _, nc, nl = struct.unpack_from("<HHH", b, at[2] + 3)
    g = dict(zip(("sub", "cf", "lf", "co", "lo", "dist", "req", "rpol"),
                 struct.unpack_from("<dIIffddd", b, at[3] + 3)))
    _, wave, _, err, out, gain, off = struct.unpack_from("<HdHHHdd", b, at[5] + 3)
    c0, c1, c2, _, _, _, light, h, k = struct.unpack_from("<9d", b, at[5] + 3 + struct.calcsize("<HdHHHdd"))
    n = np.frombuffer(b, "<u2", nc * nl, p).reshape(nl, nc)
    w = wave * 1e-6
    with np.errstate(divide="ignore", invalid="ignore"):
        rad = (gain * n.astype(float) + off) * 1e6
        rad[(n == err) | (n == out) | (rad <= 0)] = np.nan
        t = h * light / (k * w * np.log(2 * h * light ** 2 / (w ** 5 * rad) + 1))
    return (c0 + c1 * t + c2 * t ** 2).astype(np.float32), g


def image_time(lon, lat, start):
    """Time (s) at which the image that starts at `start` was made at this place; None: not seen."""
    line = float(line_column(lon, lat, GRID)[0])
    return None if math.isnan(line) else start + line / LINES_PER_S


def nearest_image(lon, lat, t):
    """Start (s) of the image made nearest to the time t here. No image at 02:40 and 14:40 UTC."""
    first = image_time(lon, lat, 0)
    starts = [s for s in (round((t - first) / 600) * 600 + 600 * k for k in (-1, 0, 1))
              if cyclone.utc(s).strftime("%H%M") not in ("0240", "1440")]
    return min(starts, key=lambda s: abs(s + first - t))


def meteosat_time(lon, lat, start):
    """Time (s) at which the Meteosat image that starts at `start` was made at this place; None: not seen."""
    line = float(line_column(lon, lat, METEOSAT)[0])
    return None if math.isnan(line) else start + (1 - (line + 0.5) / METEOSAT_LINES) * METEOSAT_S


def read_meteosat(path):
    """A Meteosat file in EUMETSAT's native format, cut to one channel (IR 10.8 um) and an area:
    satellite, temperature (K; first row north, first column west), number of the first row and
    column in the full image (from 0), and the time (s) of each row."""
    with open(path, "rb") as f:
        b = f.read()
    if not b.startswith(b"FormatName                  : NATIVE"):
        raise ValueError("not a file in the native format")

    def text(at):                                                  # a line of the text part: name, value
        return b[at + 30:at + 80].split(b"\0")[0].decode("ascii").strip()

    if [i for i, c in enumerate(text(4394)) if c == "X"] != [8]:
        raise ValueError(f"channels {text(4394)}: only IR 10.8 um was expected")
    south, north, east, west, nl, nc = (int(text(at)) for at in range(4474, 4875, 80))
    if nl != north - south + 1 or not 0 <= nc - (west - east + 1) < 4:   # columns are filled up to a multiple of 4
        raise ValueError("the size of the image does not fit its limits")
    number, = struct.unpack_from(">H", b, 5153)
    if number not in METEOSAT_IR:
        raise ValueError(f"unknown satellite {number}")
    name, vc, alpha, beta = METEOSAT_IR[number]
    if abs(struct.unpack_from(">f", b, 392046)[0]) > 0.1 or b[392066] != 2 or b[413297] != 2 or b[392134 + 8] != 2:
        raise ValueError("the image has another projection or calibration than expected")
    slope, offset = struct.unpack_from(">dd", b, 392218 + 8 * 16)
    row = np.dtype([("head", "V56"), ("days", ">u2"), ("ms", ">u4"), ("marks", "V3"), ("data", "u1", (nc * 5 // 4,))])
    rows = np.frombuffer(b, row, nl, 450400)
    d = rows["data"].astype(np.uint16).reshape(nl, -1, 5)          # 4 pixels of 10 bits in 5 bytes
    n = np.stack([d[..., k] << (2 * k + 2) & 1023 | d[..., k + 1] >> (6 - 2 * k) for k in range(4)], -1)
    n = n.reshape(nl, nc)[::-1, :west - east + 1][:, ::-1]         # the file begins in the south-east
    with np.errstate(divide="ignore", invalid="ignore"):
        rad = slope * n + offset
        rad[(n == 0) | (rad <= 0)] = np.nan
        k = (1.43877523 * vc / np.log(1.19104273e-5 * vc ** 3 / rad + 1) - beta) / alpha
    sec = (rows["days"].astype(float) - 4383) * 86400 + rows["ms"] / 1000      # days since 1958 -> since 1970
    return name, k.astype(np.float32), METEOSAT_LINES - north, METEOSAT_LINES - west, sec[::-1]


def meteosat_box(centre):
    """W E S N of the map in whole degrees, as far as Meteosat sees it, for meteosat_get.py."""
    west, east, south, north = area(centre)
    return [max(west, -75), min(east, 75), max(south, -75), min(north, 75)]


def meteosat(names, centre, t, lon, lat):
    """The nearest Meteosat image on the map with these longitudes and latitudes. A damaged file is
    passed over if another file of the same image can be read."""
    if meteosat_time(*centre, 0) is None:
        raise Missing("unseen")
    found = []
    for name in names:
        m = METEOSAT_NAME.search(name)
        if m:
            w, e, s, n = map(int, m.groups()[2:])
            start = dt.datetime.strptime(m[2], "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc).timestamp()
            age = abs(meteosat_time(*centre, start) - t)
            if w <= centre[0] <= e and s <= centre[1] <= n and age <= MAX_AGE["clouds"]:
                found.append((age, -(e - w) * (n - s), name))      # the larger area first
    if not found:
        raise Missing("meteosat", meteosat_box(centre))
    broken = []
    for name in [name for age, _, name in sorted(found) if age == min(found)[0]]:
        try:
            sat, data, first, left, sec = read_meteosat(name)
            break
        except BROKEN as e:
            broken.append(f"{os.path.basename(name)}: {type(e).__name__}: {e}")
    else:
        raise Missing("meteosat_bad", (meteosat_box(centre), "\n".join(broken)))
    i, j = line_column(lon, lat, METEOSAT)
    here = int(np.clip(np.rint(line_column(*centre, METEOSAT)[0]) - first, 0, len(sec) - 1))
    i, j = i - first, j - left
    ok = (i > -0.5) & (i < data.shape[0] - 0.5) & (j > -0.5) & (j < data.shape[1] - 0.5)
    out = np.full(lon.shape, np.nan, np.float32)
    out[ok] = data[np.rint(i[ok]).astype(int), np.rint(j[ok]).astype(int)]
    return {"t": float(sec[here]), "k": out, "sat": sat}


def read_avhrr(path, sat):
    """An AVHRR file of avhrr_get.py: longitudes, latitudes and temperature (K). The file holds the
    radiance in mW/(m2 sr cm-1), without naming the unit."""
    import h5py

    with h5py.File(path, "r") as f:
        lon, lat = f["lon"][()].astype(float), f["lat"][()].astype(float)
        rad = f["channel_4"][()].astype(float)
    if rad.shape != (len(lat), len(lon)) or min(rad.shape) < 2:
        raise ValueError("the size of the image does not fit its longitudes and latitudes")
    vc = AVHRR_IR[sat]
    with np.errstate(divide="ignore", invalid="ignore"):
        rad[~(rad > 0)] = np.nan                                   # no data: a large negative number
        k = 1.43877523 * vc / np.log(1.19104273e-5 * vc ** 3 / rad + 1)
    if np.isfinite(k).any() and not 180 < np.nanmedian(k) < 330:
        raise ValueError("the image has another calibration than expected")
    return lon, lat, k.astype(np.float32)


def avhrr_step(path):
    """Step of latitude in an AVHRR file, degrees; infinite if it cannot be read."""
    import h5py

    try:
        with h5py.File(path, "r") as f:
            lat = f["lat"]
            return abs(float(lat[-1]) - float(lat[0])) / (len(lat) - 1)
    except (*BROKEN, ZeroDivisionError):
        return math.inf


def avhrr(names, centre, t, lon, lat, broken):
    """The nearest AVHRR image that shows the centre, on the map with these longitudes and latitudes, or None.
    Of images of the same minute, the finest. A damaged file is passed over and added to the list broken."""
    found = []
    for name in names:
        m = AVHRR_NAME.search(name)
        if m:
            start = dt.datetime.strptime(m[2], "%Y%m%dT%H%M").replace(tzinfo=dt.timezone.utc).timestamp()
            if abs(start - t) <= MAX_AGE["clouds"]:
                found.append((abs(start - t), avhrr_step(name), name, start, m[1]))
    for *_, name, start, sat in sorted(found):
        try:
            lons, lats, data = read_avhrr(name, sat)
        except BROKEN as e:
            broken.append(f"{os.path.basename(name)}: {type(e).__name__}: {e}")
            continue
        middle = (lons[0] + lons[-1]) / 2                          # the map can cross the 180 meridian

        def pixels(x, y):
            i = (y - lats[0]) / (lats[-1] - lats[0]) * (len(lats) - 1)
            j = ((x - middle + 180) % 360 - 180 + middle - lons[0]) / (lons[-1] - lons[0]) * (len(lons) - 1)
            ok = (i > -0.5) & (i < len(lats) - 0.5) & (j > -0.5) & (j < len(lons) - 0.5)
            out = np.full(np.shape(x), np.nan, np.float32)
            out[ok] = data[np.rint(i[ok]).astype(int), np.rint(j[ok]).astype(int)]
            return out

        if np.isfinite(pixels(*(np.array([c]) for c in centre)))[0]:
            return {"t": start, "k": pixels(lon, lat), "sat": sat}
    return None


def clouds(names, centre, t, broken):
    """The nearest image on the map. Returns the layer and the strips that are missing (Himawari-9).
    Damaged AVHRR files that were passed over are added to the list broken."""
    a = np.arange(-HALF_KM, HALF_KM, STEP_KM) + STEP_KM / 2
    lon, lat = unflat(*np.meshgrid(a, a), centre)
    if image_time(*centre, 0) is None:
        return avhrr(names, centre, t, lon, lat, broken) or meteosat(names, centre, t, lon, lat), None
    line = line_column(lon, lat, GRID)[0]
    need = sorted({int(s) + 1 for s in np.unique(line[np.isfinite(line)] // STRIP)})
    images = {}
    for name in names:
        m = re.search(r"HS_H09_(\d{8}_\d{4})_B13_FLDK_R20_S(\d\d)10\.DAT\.bz2$", name)
        if m:
            start = dt.datetime.strptime(m[1], "%Y%m%d_%H%M").replace(tzinfo=dt.timezone.utc).timestamp()
            images.setdefault(start, {})[int(m[2])] = name
    here = int(image_time(*centre, 0) * LINES_PER_S // STRIP) + 1    # the strip with the centre
    near = [s for s in images if here in images[s] and abs(image_time(*centre, s) - t) <= MAX_AGE["clouds"]]
    if not near:
        raise Missing("none", (nearest_image(*centre, t), need))
    start = min(near, key=lambda s: abs(image_time(*centre, s) - t))
    out = np.full(lon.shape, np.nan, np.float32)
    for strip in need:
        if strip in images[start]:
            data, g = read_strip(images[start][strip])
            i, j = line_column(lon, lat, g)
            i -= (strip - 1) * data.shape[0]
            ok = (i > -0.5) & (i < data.shape[0] - 0.5) & (j > -0.5) & (j < data.shape[1] - 0.5)
            out[ok] = data[np.rint(i[ok]).astype(int), np.rint(j[ok]).astype(int)]
    lost = [s for s in need if s not in images[start]]
    return {"t": image_time(*centre, start), "k": out, "sat": "Himawari-9"}, (start, lost) if lost else None


# ─── pressure ─────────────────────────────────────────────────────────────────
def on_map(lats, lons, p, centre):
    """Grid points on the flat map; pressure far outside the map is left out."""
    x, y = pass_preview.flat(*np.meshgrid(lons, lats), centre)
    return {"x": x, "y": y, "p": np.where(np.hypot(x, y) < 3 * HALF_KM, p, np.nan)}


def era5(names, centre, t):
    """ERA5 pressure at the time t, calculated from the hour before and the hour after."""
    h = int(t // cyclone.HOUR) * cyclone.HOUR
    w = (t - h) / cyclone.HOUR
    with cyclone.Pressure(names) as data:
        a = data.field(h, centre[1], centre[0])
        b = data.field(h + cyclone.HOUR, centre[1], centre[0])
    if a and b and np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]):
        return {"t": t, **on_map(a[0], a[1], (1 - w) * a[2] + w * b[2], centre)}
    one = b if a is None or (b and w > 0.5) else a
    if one is None:
        raise Missing("none")
    return {"t": h + cyclone.HOUR * (one is b), **on_map(*one, centre)}


def _grib_pressure(name):
    """lats, lons, Pa of every point of a JRA-3Q GRIB file."""
    try:
        import eccodes
    except Exception as e:                       # not installed, or its own library is not found
        raise Missing("library", str(e))
    try:
        with open(name, "rb") as f:
            while (msg := eccodes.codes_grib_new_from_file(f)) is not None:
                try:
                    if [eccodes.codes_get(msg, k, int) for k in (
                            "discipline", "parameterCategory", "parameterNumber",
                            "typeOfFirstFixedSurface")] == [0, 3, 1, 101]:
                        lat, lon, p = (eccodes.codes_get_array(msg, k) for k in ("latitudes", "longitudes", "values"))
                        break
                finally:
                    eccodes.codes_release(msg)
            else:
                raise Missing("bad", f"{os.path.basename(name)}: no sea level pressure in the file")
    except eccodes.CodesInternalError as e:
        raise Missing("bad", f"{os.path.basename(name)}: {e}")
    return lat, lon, p


def jma(names, centre, t):
    """JRA-3Q pressure at the 6-hourly time nearest to t; the fine grid (anl_surf) comes first."""
    found = []
    for name in names:
        m = re.fullmatch(r"anl_surf(125)?\.(\d{10})(?:\.nc)?", os.path.basename(name))
        if m:
            when = dt.datetime.strptime(m[2], "%Y%m%d%H").replace(tzinfo=dt.timezone.utc).timestamp()
            found.append((abs(when - t), m[1] is not None, when, name))
    if not found or min(found)[0] > MAX_AGE["jma"]:
        raise Missing("none", round(t / 21600) * 21600)
    _, _, when, name = min(found)
    if name.endswith(".nc"):                     # one hour of NCAR's archive, see jra3q_get.py
        try:
            lat, lon, p = jra3q_get.read_pressure(name)
        except (OSError, ValueError) as e:
            raise Missing("bad", f"{os.path.basename(name)}: {e}")
        lat, lon, p = np.repeat(lat, len(lon)), np.tile(lon, len(lat)), p.ravel() * 100
    else:
        lat, lon, p = _grib_pressure(name)
    lats = np.unique(lat)
    lats = lats[abs(lats - centre[1]) < 3 * HALF_KM / 111]
    step = np.diff(np.unique(lat)).max()
    lons = centre[0] + np.arange(-180, 180, step)
    # the fine grid has fewer points in the rows near the poles: every row is put on the same longitudes
    rows = [lat == la for la in lats]
    field = np.array([np.interp(lons, lon[r], p[r], period=360) for r in rows]) / 100
    return {"t": when, **on_map(lats, lons, field, centre)}


# ─── wind ─────────────────────────────────────────────────────────────────────
def _values(d):
    """An ASCAT variable in its units, NaN where missing."""
    v = d[...].astype(float)
    if "_FillValue" in d.attrs:
        v[v == float(np.ravel(d.attrs["_FillValue"])[0])] = np.nan
    scale, offset = (float(np.ravel(d.attrs.get(k, x))[0]) for k, x in (("scale_factor", 1), ("add_offset", 0)))
    return v * scale + offset


def _bad_bits(flag):
    """The bits of BAD, from the list in the file itself if it has one."""
    bits = dict(BAD)
    if "flag_meanings" in flag.attrs and "flag_masks" in flag.attrs:
        text = np.ravel(flag.attrs["flag_meanings"])[0]
        text = text.decode() if isinstance(text, bytes) else str(text)
        bits.update(zip(text.split(), (int(m) for m in np.ravel(flag.attrs["flag_masks"]))))
    return sum(bits[k] for k in BAD)


def _orbits(names, broken):
    """For each orbit: its name, scan line numbers, then lon, lat, speed, direction, time of all its saved lines.
    One orbit can be saved in several parts (..._lines<first>-<last>.nc): they are joined, every line once.
    Files that cannot be read are added to `broken`."""
    import h5py
    orbits = {}
    for name in names:
        part = re.search(r"_lines(\d+)-\d+(?:_\d+)?\.nc$", name)
        try:
            with h5py.File(name, "r") as f:
                lon, lat, speed, to, sec = (_values(f[k]) for k in ("lon", "lat", "wind_speed", "wind_dir", "time"))
                q = f["wvc_quality_flag"]
                speed[(q[...].astype(np.int64) & _bad_bits(q)) != 0] = np.nan
        except BROKEN as e:
            broken.append(f"{os.path.basename(name)}: {type(e).__name__}: {e}")
            continue
        line = np.arange(len(lat)) + (int(part[1]) if part else 0)
        orbits.setdefault(name[:part.start()] if part else name[:-3], []).append((line, lon, lat, speed, to, sec))
    for orbit, parts in orbits.items():
        joined = [np.concatenate(a) for a in zip(*parts)]
        keep = np.unique(joined[0], return_index=True)[1]
        yield os.path.basename(orbit), *(a[keep] for a in joined)


def _along(x, y):
    """Direction of flight at every cell on the flat map, as a unit vector (two arrays)."""
    if len(x) < 2:
        return np.zeros_like(x), np.ones_like(y)
    dx, dy = np.gradient(x, axis=0), np.gradient(y, axis=0)
    n = np.maximum(np.hypot(dx, dy), 1e-9)
    dx, dy = dx / n, dy / n
    lost = ~np.isfinite(dx)                                       # a neighbour has no position
    return np.where(lost, np.nanmedian(dx), dx), np.where(lost, np.nanmedian(dy), dy)


def wind(names, centre, t, path):
    """The ASCAT pass nearest in time that has wind near the centre (at its place at that time).
    KNMI gives the direction the wind blows TO."""
    best, broken = None, []
    for orbit, line, lon, lat, speed, to, sec in _orbits(names, broken):
        sec += 631152000                                           # seconds since 1990 -> since 1970
        speed[np.isnan(to)] = np.nan
        x, y = pass_preview.flat(lon, lat, centre)
        inside = np.isfinite(speed) & (abs(x) < HALF_KM) & (abs(y) < HALF_KM)
        rows = np.flatnonzero(inside.any(axis=1))
        for part in np.split(rows, np.flatnonzero(np.diff(line[rows]) > 50) + 1):   # an orbit can cross twice
            if not part.size:
                continue
            r = slice(part[0], part[-1] + 1)
            when = float(np.nanmedian(sec[r][inside[r]]))
            place = cyclone.at(path, when)
            close = inside[r] & (cyclone.distance(place["lat"], place["lon"], lat[r], lon[r]) < cyclone.AROUND_KM)
            if close.sum() < 20 or abs(when - t) > MAX_AGE["wind"] or (best and abs(when - t) >= abs(best["t"] - t)):
                continue
            u, v = speed[r] * np.sin(np.radians(to[r])), speed[r] * np.cos(np.radians(to[r]))
            # the same direction on the flat map: a short step along the wind
            x1, y1 = pass_preview.flat(lon[r] + 0.01 * u / np.cos(np.radians(lat[r])), lat[r] + 0.01 * v, centre)
            dx, dy = x1 - x[r], y1 - y[r]
            k = speed[r] / np.maximum(np.hypot(dx, dy), 1e-9)
            ok, sat = inside[r], re.search(r"metop_?([abc])", orbit, re.I)
            ax, ay = _along(x[r], y[r])
            top = np.unravel_index(np.argmax(np.where(ok, speed[r], -1)), ok.shape)
            best = {"t": when, "south": centre[1] < 0, "centre": (place["lon"], place["lat"]), "here": place,
                    "sat": f"Metop-{sat[1].upper()}" if sat else None,
                    "cells": {"x": x[r][ok], "y": y[r][ok], "speed": speed[r][ok], "ax": ax[ok], "ay": ay[ok]},
                    "top": {"x": x[r][top], "y": y[r][top], "speed": speed[r][top],
                            "lon": (lon[r][top] + 180) % 360 - 180, "lat": lat[r][top],
                            "km": float(cyclone.distance(place["lat"], place["lon"], lat[r][top], lon[r][top]))},
                    **{n: a[4::8, 4::8][inside[r][4::8, 4::8]]     # one barb about every 100 km
                       for n, a in (("x", x[r]), ("y", y[r]), ("u", dx * k), ("v", dy * k))}}
    if best is None:
        raise Missing("bad" if broken else "none", "\n".join(broken) or None)
    return best


# ─── all layers ───────────────────────────────────────────────────────────────
def read(path, t, names):
    """All layers for the time t (s). names: {"clouds", "era5", "jma", "wind": files with full path}.
    Returns {"t", "centre", "layers": {name: data}, "missing": [(name, kind, detail)]}."""
    here = cyclone.at(path, t)
    centre = here["lon"], here["lat"]
    layers, missing, broken = {"centres": here}, [], []
    for name, work in (("clouds", lambda: clouds(names["clouds"], centre, t, broken)),
                       ("era5", lambda: era5(names["era5"], centre, t)),
                       ("jma", lambda: jma(names["jma"], centre, t)),
                       ("wind", lambda: wind(names["wind"], centre, t, path))):
        try:
            layers[name] = work()
        except Missing as e:
            missing.append((name, e.kind, e.detail))
        except BROKEN as e:
            missing.append((name, "bad", f"{type(e).__name__}: {e}"))
    if broken:
        missing.insert(0, ("clouds", "avhrr_bad", "\n".join(broken)))
    if "clouds" in layers:
        layers["clouds"], lost = layers["clouds"]
        if lost:
            missing.append(("clouds", "part", lost))
    return {"t": t, "centre": centre, "layers": layers, "missing": missing}


def draw(pic, show, T, colours="yellow"):
    """The picture with the layers named in `show`. T: the texts (cm_* and cy_* keys); colours: of the
    clouds, a key of CLOUD_COLOURS. Returns the figure."""
    centre, t = pic["centre"], pic["t"]
    layers = {k: v for k, v in pic["layers"].items() if k in show}
    glow = lambda w: [patheffects.withStroke(linewidth=w, foreground="white")]
    fig = Figure(figsize=(9, 9.6), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    ax.set_title(T["cm_title"](cyclone.utc(round(t / 60) * 60).strftime("%d.%m.%Y %H:%M")), loc="left")
    cyclone.base_map(ax, centre, (0, 0), HALF_KM)
    for line in ax.lines[:-1]:                                     # degree lines, seen on any cloud colour
        line.set(color="0.25", lw=0.8, path_effects=glow(2))
    ax.lines[-1].set(color=COLOUR["shore"], lw=1.1, path_effects=glow(2.2))
    marks = []

    def when(layer):
        minute = round(layer["t"] / 60)
        return T["cm_when"](cyclone.utc(minute * 60), minute - round(t / 60))

    edge = 2.4
    if "clouds" in layers:
        name, first, last, edge = CLOUD_COLOURS[colours]
        cmap = ListedColormap(matplotlib.colormaps[name](np.linspace(first, last, 256)))
        im = ax.imshow(layers["clouds"]["k"], extent=(-HALF_KM, HALF_KM) * 2, origin="lower", zorder=0,
                       cmap=cmap, vmin=210, vmax=285, interpolation="nearest")
        fig.colorbar(im, ax=ax, extend="both", shrink=0.8, pad=0.02,
                     label=T["cm_clouds"](layers["clouds"]["sat"]) + ", " + when(layers["clouds"]))
    for name, style in (("jma", "--"), ("era5", "-")):
        if name in layers:
            d = layers[name]
            c = ax.contour(d["x"], d["y"], d["p"], levels=LEVELS, colors=COLOUR[name], linestyles=style,
                           linewidths=[1.7 if v % 20 == 0 else 0.9 for v in LEVELS], zorder=3)
            c.set_path_effects(glow(edge))
            for text in ax.clabel(c, levels=[v for v in LEVELS if v % 20 == 0], fmt="%d", fontsize=10):
                text.set(path_effects=glow(3), zorder=6)            # above the wind
            marks.append(Line2D([], [], color=COLOUR[name], ls=style, lw=1.5, label=f"{T['cm_' + name]}, {when(d)}"))
    if "wind" in layers:
        d = layers["wind"]
        b = ax.barbs(d["x"], d["y"], d["u"], d["v"], length=5.2, linewidth=1.1, color=COLOUR["wind"], zorder=4,
                     barb_increments=dict(half=2.5, full=5, flag=25), flip_barb=d["south"])
        b.set_path_effects(glow(2.8))
        marks.append(Line2D([], [], color=COLOUR["wind"], lw=2, label=f"{T['cm_wind']}, {when(d)}"))
    if "centres" in layers:
        d = layers["centres"]
        spots = [("cm_main", "o", 0.0, 0.0, d["hpa"])]
        if d["other"]:
            spots.append(("cm_second", "s", *map(float, pass_preview.flat(d["other"][1], d["other"][0], centre)),
                          d["other"][2]))
        side = math.atan2(spots[1][3], spots[1][2]) if len(spots) > 1 else math.radians(225)
        for (key, mark, x, y, hpa), turn in zip(spots, (math.pi, 0)):   # labels on the outer sides
            ax.plot(x, y, mark, ms=10, mfc=COLOUR["centre"], mec="black", mew=1.4, zorder=7)
            ax.annotate(f"{T[key]}\n{hpa:.0f} {T['cy_hpa']}", (x, y),
                        (x + 260 * math.cos(side + turn), y + 260 * math.sin(side + turn)), ha="center",
                        va="center", zorder=8, bbox=dict(fc="white", ec="0.3", lw=0.6, pad=2.5),
                        arrowprops=dict(arrowstyle="-"))
        if "wind" in layers:
            x, y = pass_preview.flat(*layers["wind"]["centre"], centre)
            if math.hypot(x, y) > 50:                              # it has moved since the wind was measured
                ax.plot(x, y, "o", ms=10, mfc="none", mec=COLOUR["wind"], mew=2, zorder=7, path_effects=glow(4))
                marks.append(Line2D([], [], ls="", marker="o", ms=9, mfc="none", mec=COLOUR["wind"], mew=2,
                                    label=T["cm_moved"]))
    marks.append(Line2D([], [], color=COLOUR["shore"], lw=1.5, label=T["cy_shore"]))
    fig.legend(handles=marks, loc="outside lower left", ncols=1, frameon=False, fontsize=10)
    sat = layers["clouds"]["sat"] if "clouds" in layers else ""
    credit = {"clouds": "Himawari-9: JMA, NOAA" if sat == "Himawari-9" else f"{sat}: © {cyclone.utc(t).year} EUMETSAT", "era5": "ERA5: Copernicus, ECMWF", "jma": "JRA-3Q: JMA",
              "wind": f"ASCAT: © {cyclone.utc(t).year} EUMETSAT"}
    ax.annotate("; ".join(v for k, v in credit.items() if k in layers), (1, 0), (0, -22), ha="right", va="top",
                xycoords="axes fraction", textcoords="offset points", fontsize=7.5, color="0.35")
    return fig


def draw_wind(pic, T):
    """Map of the ASCAT wind speed, every cell in colour, for the pass in pic["layers"]["wind"].
    The centres are at their places at the time of the wind. T: the texts. Returns the figure."""
    centre, d = pic["centre"], pic["layers"]["wind"]
    c, top, here = d["cells"], d["top"], d["here"]
    glow = [patheffects.withStroke(linewidth=2.2, foreground="white")]
    fig = Figure(figsize=(9, 9.6), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    minute = round(d["t"] / 60)
    ax.set_title(T["cm_speed_title"](d["sat"], T["cm_when"](cyclone.utc(minute * 60), minute - round(pic["t"] / 60))),
                 loc="left")
    cyclone.base_map(ax, centre, (0, 0), HALF_KM)
    ax.lines[-1].set(color=COLOUR["shore"], lw=1.1, path_effects=glow)
    ax.set_facecolor("0.85")                                   # no measurement
    half = 0.51 * CELL_KM                                      # a little more than half: no gaps between cells
    corners = [np.stack([c["x"] + half * (i * c["ax"] - j * c["ay"]), c["y"] + half * (i * c["ay"] + j * c["ax"])], -1)
               for i, j in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
    cmap = matplotlib.colormaps["viridis"]
    cells = PolyCollection(np.stack(corners, 1), array=c["speed"], cmap=cmap, linewidths=0, antialiaseds=False,
                           norm=BoundaryNorm(SPEED_STEPS, cmap.N, extend="max"), zorder=0)
    ax.add_collection(cells, autolim=False)
    fig.colorbar(cells, ax=ax, shrink=0.8, pad=0.02, ticks=SPEED_STEPS, format="%g", label=T["cm_speed_unit"])
    marks = []
    spots = [("cm_moved", "o", here["lon"], here["lat"])]
    if here["other"]:
        spots.append(("cm_moved2", "s", here["other"][1], here["other"][0]))
    for key, mark, lon, lat in spots:
        style = dict(marker=mark, mfc=COLOUR["centre"], mec="black", mew=1.4, ls="")
        ax.plot(*pass_preview.flat(lon, lat, centre), ms=10, zorder=7, **style)
        marks.append(Line2D([], [], ms=9, label=T[key], **style))
    style = dict(marker="^", mfc="white", mec="#C62828", mew=2, ls="")
    ax.plot(top["x"], top["y"], ms=11, zorder=8, **style)
    marks.append(Line2D([], [], ms=9, label=T["cm_top"](top["speed"], top["lat"], top["lon"], top["km"]), **style))
    marks.append(Line2D([], [], color=COLOUR["shore"], lw=1.5, label=T["cy_shore"]))
    fig.legend(handles=marks, loc="outside lower left", ncols=1, frameon=False, fontsize=10)
    ax.annotate(f"ASCAT: © {cyclone.utc(d['t']).year} EUMETSAT", (1, 0), (0, -22), ha="right", va="top",
                xycoords="axes fraction", textcoords="offset points", fontsize=7.5, color="0.35")
    return fig


# ─── water vapour transport ───────────────────────────────────────────────────
def _transport_file(data, path, t):
    """The largest file that has both parts of the transport at the hour t and covers the centre
    (outside the hours of the path: its first or last place): file, lats, lons, number of the hour; or None."""
    here, found = cyclone.at(path, t), []
    for f, lats, lons, i in data.hours.get(t, ()):
        if ("viwvn" in f and lats.min() <= here["lat"] <= lats.max()
                and (here["lon"] - lons[0]) % 360 <= lons[-1] - lons[0]):
            found.append((f, lats, lons, i))
    return max(found, key=lambda g: len(g[1]) * len(g[2]), default=None)


def transport_hours(path, names):
    """The hours (s) for which the ERA5 files `names` have the transport, near the time of the path."""
    more = TRANSPORT_DAYS * 24 * cyclone.HOUR
    first, last = path["rows"][0]["t"] - more, path["rows"][-1]["t"] + more
    with cyclone.Pressure(names, "viwve", 1) as data:
        return [t for t in sorted(data.hours) if first <= t <= last and _transport_file(data, path, t)]


def read_transport(path, t, names):
    """The transport at the full hour t (s). Returns {"t", "mid", "lons", "lats", "u", "v", "speed", "track",
    "here", "top"}; here and top (the highest value near the centre) are None outside the hours of the path."""
    with cyclone.Pressure(names, "viwve", 1) as data:
        found = _transport_file(data, path, t)
        if found is None:
            raise Missing("none")
        f, lats, lons, i = found
        u, v = f["viwve"][i].astype(float), f["viwvn"][i].astype(float)
    rows = path["rows"]
    here = cyclone.at(path, t) if rows[0]["t"] <= t <= rows[-1]["t"] else None
    wide = lons[-1] - lons[0] > 180                            # nearly the whole globe: around the cyclone
    mid = (cyclone.at(path, t)["lon"] if wide else (lons[0] + lons[-1]) / 2), (lats.min() + lats.max()) / 2
    speed, top = np.hypot(u, v), None
    if here:
        km = cyclone.distance(here["lat"], here["lon"], *np.meshgrid(lats, lons, indexing="ij"))
        near = np.where(km <= TRANSPORT_KM, speed, np.nan)
        if np.isfinite(near).any():
            a, b = np.unravel_index(np.nanargmax(near), near.shape)
            turn = np.radians(np.arange(0, 360, 10))           # is the whole circle inside the file?
            lon, lat = unflat(TRANSPORT_KM * np.cos(turn), TRANSPORT_KM * np.sin(turn), (here["lon"], here["lat"]))
            whole = ((lat >= lats.min()) & (lat <= lats.max()) & ((lon - lons[0]) % 360 <= lons[-1] - lons[0])).all()
            top = {"value": speed[a, b], "lat": lats[a], "lon": (lons[b] + 180) % 360 - 180, "km": km[a, b],
                   "whole": bool(whole)}
    return {"t": t, "mid": mid, "lons": lons, "lats": lats, "u": u, "v": v, "speed": speed,
            "track": [(r["lon"], r["lat"]) for r in rows], "ends": (rows[0]["t"], rows[-1]["t"]),
            "here": here, "top": top}


def _wide_lines(ax, mid, box):
    """Degree lines with their numbers on a wide map: every 10 degrees north, every 20 degrees east."""
    x0, x1, y0, y1 = box
    for d in range(-80, 81, 10):
        x, y = pass_preview.flat(np.linspace(mid[0] - 90, mid[0] + 90, 721), np.full(721, float(d)), mid)
        ax.plot(x, y, color="0.8", lw=0.7, zorder=1)
        k = np.argmin(abs(x - x0))
        if y0 < y[k] < y1:
            ax.annotate(f"{abs(d)}°{'N' if d > 0 else 'S' if d else ''}", (0, y[k]), (-4, 0), ha="right",
                        va="center", xycoords=("axes fraction", "data"), textcoords="offset points")
    for d in range(int(mid[0] // 20) * 20 - 80, int(mid[0] // 20) * 20 + 101, 20):
        x, y = pass_preview.flat(np.full(641, float(d)), np.linspace(-80, 80, 641), mid)
        ax.plot(x, y, color="0.8", lw=0.7, zorder=1)
        k, e = np.argmin(abs(y - y0)), (d + 180) % 360 - 180
        if x0 < x[k] < x1:
            ax.annotate(f"{abs(e)}°{'E' if 0 < e else 'W' if -180 < e < 0 else ''}", (x[k], 0), (0, -4),
                        ha="center", va="top", xycoords=("data", "axes fraction"), textcoords="offset points")


def draw_transport(d, T):
    """Wide map of the water vapour transport d (from read_transport), with the shoreline and the path
    of the cyclone. T: the texts (ct_*, cm_* and cy_* keys). Returns the figure."""
    mid, lons, lats = d["mid"], d["lons"], d["lats"]
    x, y = pass_preview.flat(*np.meshgrid(lons, lats), mid)
    seen = np.hypot(x, y) < 8000                               # farther away the flat map is too distorted
    box = x[seen].min(), x[seen].max(), y[seen].min(), y[seen].max()
    wide, high = box[1] - box[0], box[3] - box[2]
    glow = [patheffects.withStroke(linewidth=2.2, foreground="white")]
    fig = Figure(figsize=(11, min(max(9.2 * high / wide, 4), 11) + 2.3), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    ax.set_title(T["ct_title"](cyclone.utc(d["t"])), loc="left")
    ax.set(xlim=box[:2], ylim=box[2:], aspect="equal", xticks=[], yticks=[], facecolor="0.85")     # grey: no data
    cmap = matplotlib.colormaps["YlGnBu"].copy()
    cmap.set_under("white")
    im = ax.pcolormesh(x, y, np.ma.masked_where(~seen | ~np.isfinite(d["speed"]), d["speed"]), shading="nearest",
                       zorder=0, cmap=cmap, norm=BoundaryNorm(TRANSPORT_STEPS, cmap.N, extend="both"))
    fig.colorbar(im, ax=ax, orientation="horizontal", shrink=0.7, pad=0.03, aspect=35, ticks=TRANSPORT_STEPS,
                 format="%g", label=T["ct_unit"])
    _wide_lines(ax, mid, box)
    with np.load(pass_preview.SHORELINE) as f:
        slon, slat = f["lon"].astype(float), f["lat"].astype(float)
    slon[slon == -32768] = np.nan
    sx, sy = pass_preview.flat(slon / 100, slat / 100, mid)
    sx[np.hypot(sx, sy) > 12000] = np.nan                      # the other side of the globe
    ax.plot(sx, sy, color=COLOUR["shore"], lw=0.9, zorder=2)

    # arrows, all of the same length, only where there is colour
    step = wide / 42
    gx, gy = np.meshgrid(np.arange(box[0] + step / 2, box[1], step), np.arange(box[2] + step / 2, box[3], step))
    lon, lat = unflat(gx.ravel(), gy.ravel(), mid)
    j = np.rint((lon - lons[0]) % 360 / (lons[1] - lons[0])).astype(int)
    i = np.rint((lat - lats[0]) / (lats[1] - lats[0])).astype(int)
    ok = (i >= 0) & (i < len(lats)) & (j < len(lons))
    i, j = i[ok], j[ok]
    strong = (d["speed"][i, j] >= TRANSPORT_STEPS[0]) & seen[i, j]
    i, j = i[strong], j[strong]
    lon, lat, u, v = lons[j], lats[i], d["u"][i, j], d["v"][i, j]
    px, py = pass_preview.flat(lon, lat, mid)
    s = 0.1 / d["speed"][i, j]                                 # a tenth of a degree along the transport
    qx, qy = pass_preview.flat(lon + s * u / np.cos(np.radians(lat)), lat + s * v, mid)
    long = np.maximum(np.hypot(qx - px, qy - py), 1e-9)
    ax.quiver(px, py, (qx - px) / long, (qy - py) / long, angles="xy", scale_units="xy", scale=1 / (0.8 * step),
              pivot="mid", width=0.0016, headwidth=4.5, headlength=5, color="0.15", zorder=3)

    track = np.array(d["track"], float)
    tx, ty = pass_preview.flat(track[:, 0], track[:, 1], mid)
    ax.plot(tx, ty, "-", color="black", lw=2.2, zorder=5,
            path_effects=[patheffects.withStroke(linewidth=4.4, foreground="white")])
    marks = [Line2D([], [], color="black", lw=2.2, label=T["ct_path"](*(cyclone.utc(t) for t in d["ends"])))]
    if d["here"]:
        style = dict(marker="o", mfc=COLOUR["centre"], mec="black", mew=1.4, ls="")
        ax.plot(*pass_preview.flat(d["here"]["lon"], d["here"]["lat"], mid), ms=11, zorder=7, **style)
        marks.append(Line2D([], [], ms=9, label=T["ct_centre"](d["here"]["hpa"]), **style))
    else:
        marks.append(Line2D([], [], ls="", label=T["ct_no_centre"]))
    if d["top"]:
        style = dict(marker="^", mfc="white", mec="#C62828", mew=2, ls="")
        top = d["top"]
        ax.plot(*pass_preview.flat(top["lon"], top["lat"], mid), ms=10, zorder=8, **style)
        marks.append(Line2D([], [], ms=9, label=T["ct_top"](top["value"], top["lat"], top["lon"], top["km"],
                                                            TRANSPORT_KM, top["whole"]), **style))
    marks.append(Line2D([], [], color=COLOUR["shore"], lw=1.5, label=T["cy_shore"]))
    # length of 1000 km, to judge the length and the width of a band
    bx, by = box[0] + 0.03 * wide, box[2] + 0.05 * high
    ax.plot([bx, bx + 1000], [by, by], "|-", color="black", lw=2, ms=9, mew=2, zorder=9,
            path_effects=[patheffects.withStroke(linewidth=5, foreground="white")])
    ax.annotate(T["ct_scale"], (bx + 500, by), (0, 5), textcoords="offset points", ha="center", va="bottom",
                fontsize=9, zorder=9, path_effects=glow)
    fig.legend(handles=marks, loc="outside lower left", ncols=1, frameon=False, fontsize=10)
    fig.text(0.995, 0.005, "ERA5: Copernicus, ECMWF", ha="right", va="bottom", fontsize=7.5, color="0.35")
    return fig


# ─── four small maps ──────────────────────────────────────────────────────────
def small_hours(name, t):
    """The hours (s) that a small map needs for the pass at t. ERA5 gives the rain and snow of
    the hour before the written time."""
    if name == "rain24":
        last = int(t // cyclone.HOUR)
        return [h * cyclone.HOUR for h in range(last - 23, last + 1)]
    return [(math.ceil(t / cyclone.HOUR) if name == "rain" else math.floor(t / cyclone.HOUR + 0.5)) * cyclone.HOUR]


def area(centre):
    """W E S N in whole degrees around the whole map, as era5_get.py wants them."""
    a = np.linspace(-HALF_KM, HALF_KM, 201)
    lon, lat = unflat(*np.meshgrid(a, a), centre)
    south, north = max(math.floor(lat.min()), -90), min(math.ceil(lat.max()), 90)
    if math.hypot(HALF_KM, HALF_KM) >= math.radians(90 - abs(centre[1])) * R_EARTH:   # a pole may be on the map
        return [-180, 180, south, north]
    west, east = math.floor(lon.min()), math.ceil(lon.max())
    move = 360 if west < -180 else 0
    return [west + move, east + move, south, north]


def _one_grid(names, var, unit, hours, centre):
    """The fields of all the hours on one and the same grid, or None. First from all the files
    together; if their areas differ, from each file by itself."""
    for group in [names] + ([[n] for n in names] if len(names) > 1 else []):
        with cyclone.Pressure(group, var, unit) as data:
            fields = [data.field(h, centre[1], centre[0]) for h in hours]
        if all(f is not None and np.array_equal(f[0], fields[0][0]) and np.array_equal(f[1], fields[0][1])
               for f in fields):
            return fields
    return None


def read_small(path, t, names):
    """The small maps for the time t (s) from the ERA5 files `names` (full paths).
    Returns {"t", "centre", "here", "maps": {name: data}, "missing": [(name, kind, detail)]};
    detail: the hours needed (kind "none") or the text of the error ("bad")."""
    here = cyclone.at(path, t)
    centre = here["lon"], here["lat"]
    maps, missing = {}, []
    for name, (var, unit, _, _) in SMALL.items():
        hours = small_hours(name, t)
        try:
            fields = _one_grid(names, var, unit, hours, centre)
            if fields is None:                                 # an hour is missing, or the areas differ
                missing.append((name, "none", hours))
                continue
            d = on_map(fields[0][0], fields[0][1], sum(f[2] for f in fields), centre)
            maps[name] = {"x": d["x"], "y": d["y"], "v": d["p"], "hours": hours}
        except BROKEN as e:
            missing.append((name, "bad", f"{type(e).__name__}: {e}"))
    return {"t": t, "centre": centre, "here": here, "maps": maps, "missing": missing}


def draw_small(pic, T):
    """The small maps that have data, two in a row. T: the texts (cm_* and cy_* keys). Returns the figure."""
    centre, here, t = pic["centre"], pic["here"], pic["t"]
    rows = (len(pic["maps"]) + 1) // 2
    fig = Figure(figsize=(11, 5.3 * rows + 0.8), layout="constrained")
    FigureCanvasAgg(fig)
    fig.suptitle(T["cm_title"](cyclone.utc(round(t / 60) * 60).strftime("%d.%m.%Y %H:%M")))
    glow = [patheffects.withStroke(linewidth=2.2, foreground="white")]
    spots = [("cm_main", "o", 0.0, 0.0)]
    if here["other"]:
        spots.append(("cm_second", "s", *map(float, pass_preview.flat(here["other"][1], here["other"][0], centre))))
    for k, (name, d) in enumerate(pic["maps"].items()):
        _, _, colours, steps = SMALL[name]
        ax = fig.add_subplot(rows, 2, k + 1)
        cyclone.base_map(ax, centre, (0, 0), HALF_KM)
        ax.lines[-1].set(color=COLOUR["shore"], lw=1.1, path_effects=glow)
        ax.set_facecolor("0.85")                               # no data; white: below the first step
        extend = "max" if steps[0] == 0 else "both"
        cmap = matplotlib.colormaps[colours].copy()
        if extend == "both":
            cmap.set_under("white")
        im = ax.pcolormesh(d["x"], d["y"], np.ma.masked_invalid(d["v"]), shading="nearest", zorder=0,
                           cmap=cmap, norm=BoundaryNorm(steps, cmap.N, extend=extend))
        fig.colorbar(im, ax=ax, shrink=0.85, pad=0.02, ticks=steps, format="%g", label=T["cm_units"][name])
        first, last = cyclone.utc(d["hours"][0]), cyclone.utc(d["hours"][-1])
        if name.startswith("rain"):
            time = T["cm_span"](first - dt.timedelta(hours=1), last)
        else:
            time = T["cm_when"](last, round(d["hours"][-1] / 60) - round(t / 60))
        ax.set_title(f"{T['cm_maps'][name]}\n{time}", loc="left", fontsize=11)
        for _, mark, x, y in spots:
            ax.plot(x, y, mark, ms=8, mfc=COLOUR["centre"], mec="black", mew=1.3, zorder=7)
    marks = [Line2D([], [], ls="", marker=m, ms=8, mfc=COLOUR["centre"], mec="black", mew=1.3, label=T[key])
             for key, m, _, _ in spots]
    marks.append(Line2D([], [], color=COLOUR["shore"], lw=1.5, label=T["cy_shore"]))
    fig.legend(handles=marks, loc="outside lower left", ncols=3, frameon=False, fontsize=10)
    fig.text(0.995, 0.005, "ERA5: Copernicus, ECMWF", ha="right", va="bottom", fontsize=7.5, color="0.35")
    return fig
