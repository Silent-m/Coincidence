"""Map of MODIS or VIIRS infrared products over an area: land temperature, water temperature,
surface temperature and total water vapour, with the shoreline and an ICESat-2 track.

Inputs (local files, opened read-only; any of them can be "none"):
  --lst  MOD11_L2 / MYD11_L2 (land temperature, 1 km, HDF4)
  --sst  MODIS L2P water temperature (GHRSST, 1 km, netCDF4)
  --wv   MOD07_L2 / MYD07_L2 (surface temperature and water vapour, 5 km, HDF4)
VIIRS: --lst VNP21 / VJ121 / VJ221 (750 m, netCDF4) and --sst VIIRS L2P; --wv is not used.
The last two maps are then taken from the land temperature file: the water vapour it used
(MERRA-2 weather model, not measured) and the view angle.
The VIIRS land temperature has a quality mark for each pixel, best or nominal. Both are drawn;
--best-only leaves the nominal ones out.
All files must be from the same satellite and the same pass; if not, the script stops.
The temperature maps share one colour scale. Grey = no value (cloud, or not produced).
Prints medians in three small test areas (middle of the bay, open Caspian, desert).
Output: modis_<terra|aqua>_<YYYYMMDD_HHMM>.png or viirs_<snpp|noaa20|noaa21>_<YYYYMMDD_HHMM>.png
(name gets _2, _3 ... if it exists; never overwritten).

Example (18 Sep 2025 night, Aqua, defaults):
    python modis_map.py
    python modis_map.py --lang ru
Example (same night, NOAA-20 VIIRS):
    python modis_map.py --lst VJ121.A2025261.2230.002.2025262134233.nc --sst 20250918223000-STAR-L2P_GHRSST-SSTsubskin-VIIRS_N20-ACSPO_V2.80-v02.0-fv01.0.nc
"""

import argparse
import os
import re
from datetime import datetime, timedelta

import h5py
import matplotlib.pyplot as plt
import numpy as np
from pyhdf.SD import SD, SDC

import paths
from amsr3_map import TEXT as MAP_TEXT, area_name, read_track, save_png, shoreline, track_label

NODATA_COLOR = "#dee2e6"
SHORE_COLOR = "black"
TRACK_COLOR = "#e8590c"
TAI93 = datetime(1993, 1, 1) - timedelta(seconds=10)  # MODIS time: seconds since 1993 (TAI), 10 leap s
GHRSST0 = datetime(1981, 1, 1)  # L2P time: seconds since 1981 (GHRSST standard)
SAME_PASS = timedelta(minutes=15)  # files of one pass start closer than this; the next pass is ~100 min later
VIIRS_DATA = "VIIRS_Swath_LSTE/Data Fields/"
VIIRS_GEO = "VIIRS_Swath_LSTE/Geolocation Fields/"
# first letters of a file name (or the L2P sensor name) -> satellite
SATS = {"MOD": "Terra", "MYD": "Aqua", "VNP": "SNPP", "VJ1": "NOAA-20", "VJ2": "NOAA-21",
        "MODIS_T": "Terra", "MODIS_A": "Aqua",
        "VIIRS_NPP": "SNPP", "VIIRS_N20": "NOAA-20", "VIIRS_N21": "NOAA-21"}

# test areas W, E, S, N (Kara-Bogaz-Gol); medians printed for each
ZONES = {
    "bay_middle": (53.4, 53.8, 41.3, 41.7),
    "caspian": (52.3, 52.5, 40.7, 41.2),
    "desert_east": (54.8, 55.1, 41.6, 42.0),
}

TEXT = {
    "en": {
        "lst": "Land temperature ({p}, {res}{q})",
        "q_all": ", best + nominal quality", "q_best": ", best quality only",
        "sst": "Water temperature (L2P {kind}, {res}, quality ≥ {q})",
        "skin_w": "skin", "subskin_w": "subskin", "km1": "1 km", "m750": "750 m",
        "pwv": "Total water vapour ({p}: MERRA-2 weather model, not measured)",
        "view": "View angle ({p}; 0° = straight down)",
        "deg": "°",
        "skin": "Surface temperature ({p}, 5 km)",
        "wv": "Total water vapour ({p}, 5 km)",
        "k": "K", "kgm2": "kg/m²",
        "nodata": "No value (cloud, or not produced)",
        "night": "night", "day": "day",
        "title": "{sat} {inst}, {t} UTC ({dn}) - {area}",
        "note": "The three temperature maps share one colour scale",
        "note2": "The two temperature maps share one colour scale",
        "missing": "file not given",
    },
    "ru": {
        "lst": "Температура поверхности суши ({p}, {res}{q})",
        "q_all": ", лучшее и номинальное качество", "q_best": ", только лучшее качество",
        "sst": "Температура поверхности воды (L2P, {kind}, {res}, качество ≥ {q})",
        "skin_w": "скин-слой", "subskin_w": "под скин-слоем", "km1": "1 км", "m750": "750 м",
        "pwv": "Влагосодержание атмосферы ({p}: модель MERRA-2, не измерение)",
        "view": "Угол визирования ({p}; 0° — надир)",
        "deg": "°",
        "skin": "Температура поверхности ({p}, 5 км)",
        "wv": "Влагосодержание атмосферы ({p}, 5 км)",
        "k": "К", "kgm2": "кг/м²",
        "nodata": "Нет данных (облачность или нет расчёта)",
        "night": "ночь", "day": "день",
        "title": "{sat} {inst}, {t} UTC ({dn}) — {area}",
        "note": "Единая цветовая шкала для трёх карт температуры",
        "note2": "Единая цветовая шкала для двух карт температуры",
        "missing": "файл не задан",
    },
}


def hdf_read(sd, name, rows=slice(None), cols=slice(None)):
    """Read an HDF4 variable block as float; NaN where fill or outside valid_range.
    MODIS rule: value = (raw - add_offset) * scale_factor."""
    if name not in sd.datasets():
        similar = [k for k in sd.datasets() if name.split("_")[0].lower() in k.lower()]
        raise SystemExit(f"Variable {name} not in the file. Similar names: {', '.join(similar) or 'none'}")
    ds = sd.select(name)
    raw = np.asarray(ds[rows, cols], dtype=float)
    a = ds.attributes()
    bad = np.zeros(raw.shape, bool)
    if isinstance(a.get("_FillValue"), (int, float)):
        bad |= raw == a["_FillValue"]
    vr = a.get("valid_range")
    if vr is not None and len(vr) == 2 and vr[0] < vr[1]:
        bad |= (raw < vr[0]) | (raw > vr[1])
    val = (raw - a.get("add_offset", 0.0)) * a.get("scale_factor", 1.0)
    return np.where(bad, np.nan, val)


def att(ds, key, default):
    """A number from the attributes of an HDF5 / netCDF4 variable (default if absent or not a number, e.g. "n/a")."""
    try:
        return float(np.ravel(ds.attrs[key])[0])
    except (KeyError, ValueError, TypeError):
        return default


def h5_read(f, name, rows=slice(None), cols=slice(None), say=False):
    """Read an HDF5 / netCDF4 variable block as float; NaN where fill or outside valid_range.
    netCDF rule: value = raw * scale_factor + add_offset (numbers from the file; printed if say)."""
    if name not in f:
        raise SystemExit(f"Variable {name} not in the file.")
    ds = f[name]
    raw = np.asarray(ds[rows, cols], dtype=float)
    scale, offset, fill = att(ds, "scale_factor", 1.0), att(ds, "add_offset", 0.0), att(ds, "_FillValue", None)
    bad = np.zeros(raw.shape, bool) if fill is None else raw == fill
    try:
        vr = np.ravel(ds.attrs["valid_range"]).astype(float)
    except (KeyError, ValueError, TypeError):
        vr = []
    if len(vr) == 2 and vr[0] < vr[1]:
        bad |= (raw < vr[0]) | (raw > vr[1])
    if say:
        print(f"   {name.split('/')[-1]}: scale {scale:g}, offset {offset:g}, fill {fill}, valid range {[float(x) for x in vr]}")
    return np.where(bad, np.nan, raw * scale + offset)


def block(lat, lon, box, margin=0.3):
    """Rows and columns of the smallest block of a lat/lon grid covering the area."""
    W, E, S, N = box
    inside = (lat >= S - margin) & (lat <= N + margin) & (lon >= W - margin) & (lon <= E + margin)
    if not inside.any():
        return None
    r = np.where(inside.any(axis=1))[0]
    c = np.where(inside.any(axis=0))[0]
    return slice(int(r[0]), int(r[-1]) + 1), slice(int(c[0]), int(c[-1]) + 1)


def lin(a, pos, axis):
    """Linear interpolation (and extrapolation at the edges) of array a at fractional positions."""
    n = a.shape[axis]
    i0 = np.clip(np.floor(pos).astype(int), 0, n - 2)
    w = pos - i0
    a0, a1 = np.take(a, i0, axis=axis), np.take(a, i0 + 1, axis=axis)
    shape = [1, 1]
    shape[axis] = -1
    w = w.reshape(shape)
    return a0 * (1 - w) + a1 * w


def read_lst(path, box):
    """MxD11_L2 land temperature on 1 km pixels. Positions are stored every 5th line and
    sample (lines 2, 7, 12 ..., samples 2, 7, 12 ...) and are interpolated to each pixel."""
    sd = SD(path, SDC.READ)
    clat, clon = hdf_read(sd, "Latitude"), hdf_read(sd, "Longitude")
    b = block(clat, clon, box)
    if b is None:
        sd.end()
        return None
    nr, nc = sd.select("LST").info()[2]
    r0, r1 = 5 * b[0].start, min(5 * b[0].stop, nr)
    c0, c1 = 5 * b[1].start, min(5 * b[1].stop, nc)
    lst = hdf_read(sd, "LST", slice(r0, r1), slice(c0, c1))
    pr = (np.arange(r0, r1) - 2) / 5.0
    pc = (np.arange(c0, c1) - 2) / 5.0
    lat = lin(lin(clat, pr, 0), pc, 1)
    lon = lin(lin(clon, pr, 0), pc, 1)
    sd.end()
    return lon, lat, lst


def read_viirs_lst(path, box, best_only=False):
    """VNP21 / VJ121 / VJ221 land temperature (K) on 750 m pixels, plus two more maps from the
    same file: the water vapour the product used (MERRA-2 weather model, cm -> kg/m2) and the
    view angle (degrees). Prints how many pixels have a value, by surface type.
    Only pixels of best and nominal quality are kept (best_only: only best)."""
    W, E, S, N = box
    with h5py.File(path, "r") as f:
        lat, lon = h5_read(f, VIIRS_GEO + "latitude"), h5_read(f, VIIRS_GEO + "longitude")
        lat[lat < -900] = np.nan
        lon[lon < -900] = np.nan
        b = block(lat, lon, box)
        if b is None:
            return None
        print(f"{os.path.basename(path)[:5]} numbers used:")
        lst = h5_read(f, VIIRS_DATA + "LST", *b, say=True)
        pwv = h5_read(f, VIIRS_DATA + "PWV", *b, say=True) * 10.0  # 1 cm = 10 kg/m2
        view = h5_read(f, VIIRS_DATA + "View_angle", *b, say=True)
        qc = f[VIIRS_DATA + "QC"][b[0], b[1]].astype(int) & 3  # bits 0-1
        surf = f[VIIRS_DATA + "oceanpix"][b[0], b[1]].astype(int)
    lon, lat = lon[b], lat[b]
    on_map = (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N)
    print("   pixels on the map by quality (0 best, 1 nominal, 2 no value: cloud, 3 no value: other reason):")
    for code, name in ((0, "land"), (1, "sea"), (2, "inland water")):
        m = on_map & (surf == code)
        print(f"   {name}: {({q: int((m & (qc == q)).sum()) for q in range(4)})}")
    print("   medians, best quality only: " + medians_text(lon, lat, np.where(qc == 0, lst, np.nan)))
    lst[qc > (0 if best_only else 1)] = np.nan
    return lon, lat, lst, pwv, view


def read_sst(path, box, min_ql):
    """L2P water temperature (K); pixels with quality_level < min_ql left out.
    Also the mean observation time over the area (None if the file does not give it)."""
    with h5py.File(path, "r") as f:
        lat, lon = f["lat"][:].astype(float), f["lon"][:].astype(float)
        lat[lat < -900] = np.nan
        lon[lon < -900] = np.nan
        b = block(lat, lon, box)
        if b is None:
            return None
        ds = f["sea_surface_temperature"]
        raw = ds[0, b[0], b[1]].astype(float)
        ql = f["quality_level"][0, b[0], b[1]].astype(int)
        fill = float(np.ravel(ds.attrs["_FillValue"])[0])
        sst = raw * float(np.ravel(ds.attrs["scale_factor"])[0]) + float(np.ravel(ds.attrs["add_offset"])[0])
        sst[raw == fill] = np.nan
        valid = np.isfinite(sst)
        counts = {q: int(((ql == q) & valid).sum()) for q in range(6)}
        print(f"L2P pixels with a value, by quality level 0-5: {counts}")
        sst[ql < min_ql] = np.nan
        when = None
        if "time" in f and "sst_dtime" in f:  # file time + offset of each pixel, seconds
            d = f["sst_dtime"]
            W, E, S, N = box
            dt = d[0, b[0], b[1]].astype(float)
            m = (lon[b] >= W) & (lon[b] <= E) & (lat[b] >= S) & (lat[b] <= N) & (dt != att(d, "_FillValue", np.nan))
            if m.any():
                sec = float(np.ravel(f["time"][:])[0]) + dt[m].mean() * att(d, "scale_factor", 1.0) + att(d, "add_offset", 0.0)
                when = GHRSST0 + timedelta(seconds=sec)
        return lon[b], lat[b], sst, when


def read_wv(path, box):
    """MxD07_L2 skin temperature (K) and total water vapour (cm -> kg/m2), 5 km;
    also the mean scan time and solar zenith angle over the area."""
    sd = SD(path, SDC.READ)
    lat, lon = hdf_read(sd, "Latitude"), hdf_read(sd, "Longitude")
    b = block(lat, lon, box, margin=0.0)
    if b is None:
        sd.end()
        return None
    skin = hdf_read(sd, "Skin_Temperature", *b)
    wv = hdf_read(sd, "Water_Vapor", *b) * 10.0  # 1 cm = 10 kg/m2
    t = np.nanmean(hdf_read(sd, "Scan_Start_Time", *b))
    sza = np.nanmean(hdf_read(sd, "Solar_Zenith", *b))
    sd.end()
    return lon[b], lat[b], skin, wv, TAI93 + timedelta(seconds=float(t)), sza


def solar_zenith(when, lat, lon):
    """Solar zenith angle in degrees from the UTC time and the place (simple formula, good to ~1°)."""
    g = 2 * np.pi * (when.timetuple().tm_yday - 1 + when.hour / 24.0) / 365.0
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    eot = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                    - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))  # equation of time, minutes
    solar_min = when.hour * 60 + when.minute + when.second / 60.0 + eot + 4 * lon
    ha = np.radians(solar_min / 4.0 - 180.0)
    la = np.radians(lat)
    return float(np.degrees(np.arccos(np.clip(
        np.sin(la) * np.sin(decl) + np.cos(la) * np.cos(decl) * np.cos(ha), -1, 1))))


def zone_medians(lon, lat, val):
    out = {}
    for z, (W, E, S, N) in ZONES.items():
        m = (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N) & np.isfinite(val)
        out[z] = (float(np.median(val[m])), int(m.sum())) if m.any() else (None, 0)
    return out


def medians_text(lon, lat, val):
    return ", ".join(f"{z} {v:.1f} ({n} px)" if v is not None else f"{z} -"
                     for z, (v, n) in zone_medians(lon, lat, val).items())


def granule_info(*paths):
    """Satellite, instrument, product names and start time from the file names."""
    sat, inst, when, prod = "", "MODIS", None, {}
    for p in paths:
        if not p or p.lower() == "none":
            continue
        name = os.path.basename(p)
        m = re.match(r"((?:M[OY]D\d\d_L2)|(?:VNP|VJ1|VJ2)21)\.A(\d{4})(\d{3})\.(\d{4})", name)
        if m:
            prod[p] = m.group(1)
            if not sat:  # the first file given decides
                sat, inst = SATS[name[:3]], "VIIRS" if name[0] == "V" else "MODIS"
            when = when or datetime(int(m.group(2)), 1, 1) + timedelta(
                days=int(m.group(3)) - 1, hours=int(m.group(4)[:2]), minutes=int(m.group(4)[2:]))
        m = re.match(r"(\d{14})-.*(MODIS_[AT]|VIIRS_(?:NPP|N20|N21))", name)
        if m:
            if not sat:
                sat, inst = SATS[m.group(2)], m.group(2)[:5]
            when = when or datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    return sat, inst, when, prod


def check_same_pass(*files):
    """Stop if the files are from different satellites or different passes (told from the file names)."""
    first = None
    for p in files:
        if p == "none":
            continue
        name = os.path.basename(p)
        sat, _, start, _ = granule_info(p)
        if start is None:
            print(f"Note: satellite and time cannot be told from the name {name}; not checked against the other files.")
        elif first is None:
            first = name, sat, start
        elif sat != first[1] or abs(start - first[2]) > SAME_PASS:
            raise SystemExit(f"These files are not from the same pass, no map drawn:\n"
                             f"  {first[0]}  ({first[1]}, {first[2]:%Y-%m-%d %H:%M} UTC)\n"
                             f"  {name}  ({sat}, {start:%Y-%m-%d %H:%M} UTC)\n"
                             f'Give files of one pass, or "none" for a file you do not have (--lst, --sst, --wv).')


def draw(ax, fig, lon, lat, val, cmap, vmin, vmax, label):
    ok = np.isfinite(lon) & np.isfinite(lat)
    if ok.all():
        im = ax.pcolormesh(lon, lat, np.ma.masked_invalid(val), shading="nearest",
                           cmap=cmap, vmin=vmin, vmax=vmax)
    else:
        im = ax.scatter(lon[ok], lat[ok], c=val[ok], s=4, marker="s", cmap=cmap, vmin=vmin, vmax=vmax)
    fig.colorbar(im, ax=ax, shrink=0.85, label=label)


def draw_map(lst_path, sst_path, wv_path, shore_path, track_path, box, min_ql=4, lang="en",
             best_only=False):
    W, E, S, N = box
    T, MT = TEXT.get(lang, TEXT["en"]), MAP_TEXT.get(lang, MAP_TEXT["en"])
    given = lambda p: p and p.lower() != "none" and os.path.exists(p)
    lst_path, sst_path, wv_path = (p if given(p) else "none" for p in (lst_path, sst_path, wv_path))
    sat, inst, when, prod = granule_info(lst_path, sst_path, wv_path)
    viirs = inst == "VIIRS"
    if viirs:
        wv_path = "none"  # VIIRS has no such file; the last two maps come from the land temperature file
    check_same_pass(lst_path, sst_path, wv_path)

    lst = None
    if given(lst_path):
        lst = read_viirs_lst(lst_path, box, best_only) if viirs else read_lst(lst_path, box)
    sst = read_sst(sst_path, box, min_ql) if given(sst_path) else None
    wv = read_wv(wv_path, box) if given(wv_path) else None
    night = None
    if wv is not None:
        when, night = wv[4], wv[5] > 90
        print(f"{prod[wv_path]}: mean time over the area {when:%Y-%m-%d %H:%M:%S} UTC, "
              f"solar zenith {wv[5]:.0f}°")
    elif when:
        src = "granule start, from the file name"
        # time from the L2P file, if it lies inside the granule
        if sst is not None and sst[3] and timedelta(minutes=-1) <= sst[3] - when <= timedelta(minutes=15):
            when, src = sst[3], "from the L2P file"
        sza = solar_zenith(when, (S + N) / 2, (W + E) / 2)
        night = sza > 90
        print(f"Time over the area {when:%Y-%m-%d %H:%M:%S} UTC ({src}), solar zenith {sza:.0f}° (calculated)")

    res = T["m750" if viirs else "km1"]
    p_lst = prod.get(lst_path, "VJ121" if viirs else "MxD11_L2")
    quality = T["q_best" if best_only else "q_all"] if viirs else ""
    panels = [
        ("lst", T["lst"].format(p=p_lst, res=res, q=quality), lst and lst[:3], "t"),
        ("sst", T["sst"].format(kind=T["subskin_w" if viirs else "skin_w"], res=res, q=min_ql),
         sst and sst[:3], "t"),
    ]
    if viirs:
        panels += [
            ("wv", T["pwv"].format(p=p_lst), lst and (lst[0], lst[1], lst[3]), "wv"),
            ("view", T["view"].format(p=p_lst), lst and (lst[0], lst[1], lst[4]), "ang"),
        ]
    else:
        panels += [
            ("skin", T["skin"].format(p=prod.get(wv_path, "MxD07_L2")), wv and (wv[0], wv[1], wv[2]), "t"),
            ("wv", T["wv"].format(p=prod.get(wv_path, "MxD07_L2")), wv and (wv[0], wv[1], wv[3]), "wv"),
        ]

    # one colour scale for the temperature maps: 1st-99th percentile of all values on the map
    temps = []
    for key, _, d, kind in panels:
        if d is None:
            continue
        lon, lat, val = d
        m = (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N) & np.isfinite(val)
        if m.any():
            print(f"{key}: {int(m.sum())} pixels with a value on the map, {np.min(val[m]):.1f}-{np.max(val[m]):.1f}")
            print("   medians: " + medians_text(lon, lat, val))
            if kind == "t":
                temps.append(val[m])
        else:
            print(f"{key}: no value on the map")
    tmin, tmax = (np.percentile(np.concatenate(temps), [1, 99]) if temps else (None, None))

    shore = shoreline(shore_path, box, MT)
    track = read_track(track_path) if track_path.lower() != "none" and os.path.exists(track_path) else None

    fig, axes = plt.subplots(2, 2, figsize=(11, 9.5), constrained_layout=True)
    for ax, (key, title, d, kind) in zip(axes.flat, panels):
        ax.set_facecolor(NODATA_COLOR)
        if d is not None:
            lon, lat, val = d
            if kind == "t":
                draw(ax, fig, lon, lat, val, "RdYlBu_r", tmin, tmax, T["k"])
            elif kind == "wv":
                draw(ax, fig, lon, lat, val, "YlGnBu", None, None, T["kgm2"])
            else:
                draw(ax, fig, lon, lat, val, "Purples", 0, 70, T["deg"])
        else:
            ax.text(0.5, 0.5, T["missing"], transform=ax.transAxes, ha="center")
        if shore is not None:
            ax.plot(*shore[:2], color=SHORE_COLOR, lw=1.0, label=shore[2])
        if track is not None:
            ax.plot(*track, ".", color=TRACK_COLOR, ms=1.0, label=track_label(track_path, MT))
        ax.set_xlim(W, E)
        ax.set_ylim(S, N)
        ax.set_aspect(1 / np.cos(np.radians((S + N) / 2)))
        ax.set_title(title, fontsize=10)
        ax.set_xlabel(MT["lon"])
        ax.set_ylabel(MT["lat"])

    from matplotlib.patches import Patch
    handles, labels = axes[0, 0].get_legend_handles_labels()
    handles.append(Patch(color=NODATA_COLOR))
    labels.append(T["nodata"])
    fig.legend(handles, labels, loc="lower center", ncol=3, markerscale=6, frameon=False,
               bbox_to_anchor=(0.5, -0.04))
    dn = T["night"] if night else (T["day"] if night is not None else "")
    t_txt = when.strftime("%Y-%m-%d %H:%M") if when else ""
    fig.suptitle(T["title"].format(sat=sat, inst=inst, t=t_txt, dn=dn, area=area_name(box, lang))
                 + "\n" + T["note2" if viirs else "note"])
    stem = f"{inst.lower()}_{sat.lower().replace('-', '') or 'map'}"
    out = f"{stem}_{when:%Y%m%d_%H%M}.png" if when else f"{stem}.png"
    return fig, out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lst", default="MYD11_L2.A2025261.2255.061.2025262164854.hdf",
                    help="MxD11_L2 (MODIS) or VNP21 / VJ121 / VJ221 (VIIRS)")
    ap.add_argument("--sst", default="20250918225500-JPL-L2P_GHRSST-SSTskin-MODIS_A-N-v02.0-fv01.0.nc")
    ap.add_argument("--wv", default="MYD07_L2.A2025261.2255.061.2025262151440.hdf")
    ap.add_argument("--shore", default="kbg_shoreline_gshhs.csv")
    ap.add_argument("--track", default="bathy_20260618_1011_atl13.csv",
                    help='ATL13 CSV from bathy_test.py, or "none"')
    ap.add_argument("--box", nargs=4, type=float, default=[52.3, 55.2, 40.2, 42.7],
                    metavar=("W", "E", "S", "N"), help="map area, degrees")
    ap.add_argument("--min-ql", type=int, default=4, choices=range(6),
                    help="lowest L2P quality level shown (5 = best; default 4)")
    ap.add_argument("--best-only", action="store_true",
                    help="VIIRS land temperature: show only pixels of best quality")
    ap.add_argument("--out", help="output PNG (default modis_<sat>_<date>_<time>.png)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en",
                    help="language of the text in the picture")
    a = ap.parse_args()
    sat = ("modis", "viirs")
    fig, out = draw_map(paths.find(a.lst, *sat), paths.find(a.sst, *sat), paths.find(a.wv, *sat),
                        paths.find(a.shore, "shoreline"), paths.find(a.track, "bathy"),
                        a.box, a.min_ql, a.lang, a.best_only)
    save_png(fig, paths.new(a.out or out, "maps"))


if __name__ == "__main__":
    main()
