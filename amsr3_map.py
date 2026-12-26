"""Map of AMSR3 brightness temperatures (V and H) over an area, from a local AMSR3 L1B file,
with the shoreline and an ICESat-2 track. Channels: 23.8 and 36.42 GHz (default), or
6.925, 10.25 (or 10.65) and 89.0 GHz with --set 6-10-89.

Reads only the scans that cross the area (the file is never changed).

Example (Kara-Bogaz-Gol, defaults):
    python amsr3_map.py
    python amsr3_map.py --nc GGWAM3_202510192226D016_S1BTBBGAZ01A26155.nc --track none
    python amsr3_map.py --lang ru      (text in the picture in Russian)
    python amsr3_map.py --set 6-10-89 --track bathy_20251019_0930_atl13.csv
    python amsr3_map.py --set 6-10-89 --ten 10.65   (10.65 GHz instead of 10.25)

Inputs:
  --nc     AMSR3 L1B NetCDF file (S1BTBB)
  --shore  shoreline CSV (lon,lat; empty line = break), e.g. kbg_shoreline_gshhs.csv.
           Where this file does not reach, the world shoreline (world_shoreline.npz) is drawn.
  --track  ATL13 CSV written by bathy_test.py (columns beam, lat, lon), or "none"
Output: amsr3_<YYYYMMDD_HHMM>_<A|D>.png, with the frequencies added for --set 6-10-89
(name gets _2, _3 ... if it exists; never overwritten).
Pixels flagged "RFI_contaminated" (radio interference) in the file are left out and drawn grey.
"""

import argparse
import io
import os
import re
from datetime import datetime

import h5py
import matplotlib.pyplot as plt
import numpy as np

import paths

# channel sets: AMSR3 channel code, frequency in GHz
SETS = {
    "23-36": [("23", "23.8"), ("36", "36.42")],
    "6-10-89": [("06", "6.925"), ("10u", "10.25"), ("89A", "89.0")],
}
CHANNELS = SETS["23-36"]
TEN = {"10.25": ("10u", "10.25"), "10.65": ("10", "10.65")}
POLS = ["V", "H"]
SHORE_COLOR = "black"
TRACK_COLOR = "white"   # with a black edge, so that it shows on every colour of the scale
TRACK_STEP = 0.001      # degrees (about 100 m), much smaller than a dot on the map
CMAP = "rainbow"        # violet = cold, red = warm
SCALE_ENDS = (50, 350)  # K, ends of the colour sliders, the same for every map
# Fixed colour spans, K: frequency in GHz -> V, H. Measured in 8 AMSR2, AMSR3 and GMI files of
# Sep-Oct 2025 without the most extreme 1 % at each end, rounded to 5 K.
FIXED = {
    "land_water": {  # everything between 60 S and 60 N
        6.9: [(155, 305), (75, 280)], 10.65: [(160, 305), (80, 285)],
        23.8: [(190, 305), (125, 285)], 36.5: [(205, 305), (135, 290)],
        89.0: [(235, 300), (185, 290)]},
    "open_sea": {    # 30-75 N and 30-55 S, about 110 km or more from land
        6.9: [(155, 175), (75, 95)], 10.65: [(160, 185), (80, 115)],
        23.8: [(190, 245), (120, 210)], 36.5: [(200, 250), (130, 225)],
        89.0: [(235, 275), (180, 270)]},
}
RFI_COLOR = "#adb5bd"  # pixels left out because of radio interference
WORLD_SHORE = os.path.join(paths.HERE, "world_shoreline.npz")  # Natural Earth, see pass_preview.py
KBG_AREA = (51.3, 56.2, 39.2, 43.7)  # W, E, S, N: a map inside this box is titled "Kara-Bogaz-Gol"

# Text inside the picture, English and Russian (console messages stay English)
TEXT = {
    "en": {
        "ghz": lambda f: f"{f} GHz",
        "dir": {"A": "ascending", "D": "descending"},
        "panel": lambda name, p: f"{name} {p}-pol",
        "cbar": "Brightness temperature, K",
        "shore": "Shoreline (GSHHS)",
        "shore_world": "Shoreline (Natural Earth)",
        "shore_both": "Shoreline (GSHHS, Natural Earth)",
        "track": "ICESat-2 track",
        "atl13": "ATL13 water",
        "lon": "Longitude, °E",
        "lat": "Latitude, °N",
        "area": "Kara-Bogaz-Gol",
        "nsew": ("N", "S", "E", "W"),
        "num": lambda v: f"{round(v, 2):g}",
        "span": lambda a, b, h: f"{a}-{b} {h}",
        "span2": lambda a, ha, b, hb: f"{a} {ha}-{b} {hb}",
        "note": "Violet = cold (water), red = warm (land)",
        "rfi": "Radio interference (left out)",
    },
    "ru": {
        "ghz": lambda f: f"{f.replace('.', ',')} ГГц",
        "dir": {"A": "восходящий", "D": "нисходящий"},
        "panel": lambda name, p: f"{name}, поляризация {p}",
        "cbar": "Радиояркостная температура, К",
        "shore": "Береговая линия (GSHHS)",
        "shore_world": "Береговая линия (Natural Earth)",
        "shore_both": "Береговая линия (GSHHS, Natural Earth)",
        "track": "Трасса ICESat-2",
        "atl13": "вода по ATL13",
        "lon": "Долгота, ° в. д.",
        "lat": "Широта, ° с. ш.",
        "area": "Кара-Богаз-Гол",
        "nsew": ("с. ш.", "ю. ш.", "в. д.", "з. д."),
        "num": lambda v: f"{round(v, 2):g}".replace(".", ","),
        "span": lambda a, b, h: f"{a}–{b}° {h}",
        "span2": lambda a, ha, b, hb: f"{a}° {ha} – {b}° {hb}",
        "note": "Фиолетовый — холоднее (вода), красный — теплее (суша)",
        "rfi": "Радиопомехи (исключены)",
    },
}


def free_name(path):
    """path, or path with _2, _3 ... before the extension, whichever does not exist yet."""
    stem, ext = os.path.splitext(path)
    n, out = 1, path
    while os.path.exists(out):
        n += 1
        out = f"{stem}_{n}{ext}"
    return out


def need(f, name):
    if name not in f:
        similar = sorted(k for k in f.keys() if name.split("_")[0].lower() in k.lower())
        raise SystemExit(f"Variable {name} not in the file. Similar names: {', '.join(similar) or 'none'}")
    return f[name]


def scaled(ds, rows, cols):
    """Read a block of a uint16 Tb variable and convert to kelvin (NaN = missing)."""
    raw = ds[rows, cols].astype(float)
    scale = float(np.ravel(ds.attrs.get("scale_factor", [0.01]))[0])
    offset = float(np.ravel(ds.attrs.get("add_offset", [0.0]))[0])
    bad = (raw == 0) | (raw >= 65534)
    fill = ds.attrs.get("_FillValue")
    if fill is not None:
        bad |= raw == float(np.ravel(fill)[0])
    return np.where(bad, np.nan, raw * scale + offset)


def channel_set(name, ten="10.25"):
    """(channel code, frequency) list of a set; ten picks the 10 GHz channel (10.25 or 10.65)."""
    return [TEN[ten] if ch.startswith("10") else (ch, fr) for ch, fr in SETS[name]]


def cols_for(ch, cols):
    """89 GHz has two pixels per low-frequency pixel (486 instead of 243 per scan)."""
    return slice(2 * cols.start, 2 * cols.stop) if ch.startswith("89") else cols


def rfi_mask(f, ch, p, rows, cols):
    """True where the file flags radio interference (bits 0-1 of the Quality value = 2,
    "RFI_contaminated"); None if the channel has no such flag (89 GHz)."""
    name = f"Tb_Ch{ch}{p}_Quality"
    if ch.startswith("89") or name not in f:
        return None
    return (f[name][rows, cols_for(ch, cols)].astype(int) & 3) == 2


def coords(f, ch, rows, cols):
    lat = f[f"Latitude_P{ch}"][rows, cols_for(ch, cols)].astype(float)
    lon = f[f"Longitude_P{ch}"][rows, cols_for(ch, cols)].astype(float)
    bad = (np.abs(lat) > 90) | (np.abs(lon) > 360)
    lat[bad] = np.nan
    lon[bad] = np.nan
    return lat, lon


def area_block(f, box, margin=0.3):
    """Rows (scans) and columns (pixels) of the smallest block covering the area."""
    W, E, S, N = box
    lat = need(f, "Latitude_P23")[:].astype(float)
    lon = need(f, "Longitude_P23")[:].astype(float)
    inside = (lat >= S - margin) & (lat <= N + margin) & (lon >= W - margin) & (lon <= E + margin)
    if not inside.any():
        raise SystemExit("This file does not cover the area.")
    r = np.where(inside.any(axis=1))[0]
    c = np.where(inside.any(axis=0))[0]
    return slice(r[0], r[-1] + 1), slice(c[0], c[-1] + 1), lat, lon


def scan_time(f, row):
    """UTC time of one scan from ScanTimeUTC (year, month, day, hour, minute, second, ...)."""
    if "ScanTimeUTC" not in f:
        return None
    t = [int(x) for x in f["ScanTimeUTC"][row][:6]]
    try:
        return datetime(*t)
    except ValueError:
        print(f"ScanTimeUTC not understood: {t}")
        return None


def read_shore(path):
    lon, lat = [], []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("#") or line.startswith("lon"):
                continue
            if not line:
                lon.append(np.nan)
                lat.append(np.nan)
                continue
            x, y = line.split(",")[:2]
            lon.append(float(x))
            lat.append(float(y))
    return np.array(lon), np.array(lat)


def area_name(box, lang="en"):
    """Name of the map area for the title: Kara-Bogaz-Gol for a box inside KBG_AREA, otherwise
    the box itself, for example "50-60 N, 160-175 E"."""
    T = TEXT.get(lang, TEXT["en"])
    W, E, S, N = box
    if KBG_AREA[0] <= W and E <= KBG_AREA[1] and KBG_AREA[2] <= S and N <= KBG_AREA[3]:
        return T["area"]
    north, south, east, west = T["nsew"]

    def span(a, b, plus, minus):
        if a >= 0:
            return T["span"](T["num"](a), T["num"](b), plus)
        if b <= 0:
            return T["span"](T["num"](-b), T["num"](-a), minus)
        return T["span2"](T["num"](-a), minus, T["num"](b), plus)

    return f"{span(S, N, north, south)}, {span(W, E, east, west)}"


def world_shore(box, margin=2.0):
    """World shoreline (world_shoreline.npz) on the area and up to `margin` degrees around it:
    lon, lat, with NaN between the lines. None if the file is missing or damaged."""
    W, E, S, N = box
    try:
        with np.load(WORLD_SHORE) as f:
            lon, lat = f["lon"] / 100, f["lat"] / 100  # stored in 0.01 degree; -32768 between lines
    except Exception as e:  # missing or damaged: the map is still drawn
        print(f"World shoreline file {WORLD_SHORE} not read ({type(e).__name__})")
        return None
    xs, ys = [np.nan], [np.nan]
    for shift in (-360, 0, 360):  # the file runs from 180 W to 180 E; a box may be given up to 360 E
        x = lon + shift
        keep = (x >= W - margin) & (x <= E + margin) & (lat >= S - margin) & (lat <= N + margin)
        # one NaN for each run of points left out
        first = ~keep & np.concatenate([[True], keep[:-1]])
        xs = np.concatenate([xs, np.where(keep, x, np.nan)[keep | first]])
        ys = np.concatenate([ys, np.where(keep, lat, np.nan)[keep | first]])
    return xs, ys


def _on_map(lon, lat, box):
    """True if a piece of the line lies on the map (a piece may cross it without a point inside)."""
    W, E, S, N = box
    x1, x2, y1, y2 = lon[:-1], lon[1:], lat[:-1], lat[1:]
    return bool(((np.minimum(x1, x2) <= E) & (np.maximum(x1, x2) >= W)
                 & (np.minimum(y1, y2) <= N) & (np.maximum(y1, y2) >= S)).any())


def shoreline(shore_path, box, T):
    """Shoreline for a map of the area: (lon, lat, text for the legend), or None if no shoreline
    lies on the map. The shoreline file is drawn where it reaches (the rectangle around its
    points); the rest of the map gets the world shoreline."""
    own = read_shore(shore_path) if os.path.exists(shore_path) else None
    if own is None and shore_path.lower() != "none":
        print(f"Shoreline file {shore_path} not found")
    if own is not None and not np.isfinite(own[0]).any():
        own = None
    world = world_shore(box)
    if own is not None and world is not None:
        x, y = world
        inside = ((x > np.nanmin(own[0])) & (x < np.nanmax(own[0]))
                  & (y > np.nanmin(own[1])) & (y < np.nanmax(own[1])))
        world = np.where(inside, np.nan, x), np.where(inside, np.nan, y)
    parts = [(xy, key) for xy, key in ((own, "shore"), (world, "shore_world"))
             if xy is not None and _on_map(*xy, box)]
    if not parts:
        print("No shoreline on this map")
        return None
    lon = np.concatenate([np.append(xy[0], np.nan) for xy, _ in parts])
    lat = np.concatenate([np.append(xy[1], np.nan) for xy, _ in parts])
    return lon, lat, T["shore_both"] if len(parts) == 2 else T[parts[0][1]]


def read_track(path):
    """Track points for the map. Points closer together than TRACK_STEP look like one dot,
    so only one of them is kept: tens of thousands of dots make the drawing very slow."""
    import csv
    lat, lon = [], []
    seen = set()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            if row.get("lat") and row.get("lon"):
                y, x = float(row["lat"]), float(row["lon"])
                cell = (round(y / TRACK_STEP), round(x / TRACK_STEP))
                if cell not in seen:
                    seen.add(cell)
                    lat.append(y)
                    lon.append(x)
    return np.array(lon), np.array(lat)


def track_label(path, T):
    m = re.search(r"(\d{8})_(\d{4})", os.path.basename(path))
    if not m:
        return f"{T['track']} ({T['atl13']})"
    d, t = m.groups()
    return f"{T['track']} {d[:4]}-{d[4:6]}-{d[6:]} {t[:2]}:{t[2:]} UTC ({T['atl13']})"


def draw_track(ax, track, label):
    """ICESat-2 track: white dots on wider black dots, so that it shows on every colour.
    (An edge drawn around each dot one by one made every redraw of the map several times slower.)"""
    ax.plot(*track, ".", color="black", ms=3.5)
    ax.plot(*track, ".", color=TRACK_COLOR, ms=1.5)
    ax.plot([], [], "o", color=TRACK_COLOR, mec="black", mew=0.6, ms=1.2, label=label)  # for the legend


def draw_map(nc, shore_path, track_path, box, lang="en", channels=None):
    """Draw the map, one row per channel, V and H. Returns (figure, default output name).
    The file is opened read-only. lang: "en" or "ru", language of the text inside the picture.
    channels: list of (channel code, frequency); default 23.8 and 36.42 GHz."""
    W, E, S, N = box
    channels = channels or CHANNELS
    T = TEXT.get(lang, TEXT["en"])

    m = re.search(r"GGWAM3_(\d{12})([AD])", os.path.basename(nc))
    direction = T["dir"].get(m.group(2), "") if m else ""

    with h5py.File(nc, "r") as f:
        rows, cols, lat23, lon23 = area_block(f, box)
        print(f"Scans {rows.start}-{rows.stop - 1}, pixels {cols.start}-{cols.stop - 1} cover the area")
        # time of the scan passing closest to the centre of the area
        d2 = (lat23 - (S + N) / 2) ** 2 + (lon23 - (W + E) / 2) ** 2
        when = scan_time(f, int(np.unravel_index(np.nanargmin(d2), d2.shape)[0]))
        data = {}
        rfi_any = False
        for ch, freq in channels:
            lat, lon = coords(f, ch, rows, cols)
            for p in POLS:
                tb = scaled(need(f, f"Tb_Ch{ch}{p}"), rows, cols_for(ch, cols))
                rfi = rfi_mask(f, ch, p, rows, cols)
                if rfi is not None and rfi.any():
                    tb[rfi] = np.nan
                    rfi_any = True
                    print(f"{freq} GHz {p}: {int(rfi.sum())} pixels flagged RFI_contaminated - left out")
                data[ch, p] = (lon, lat, tb)

    shore = shoreline(shore_path, box, T)
    track = None
    if track_path.lower() != "none":
        if os.path.exists(track_path):
            track = read_track(track_path)
            print(f"ICESat-2 track: {track[0].size} points from {track_path}")
        else:
            print(f"Track file {track_path} not found - map drawn without it")

    cmap = plt.get_cmap(CMAP).copy()
    cmap.set_bad(RFI_COLOR)  # missing pixels (radio interference) grey
    fig, axes = plt.subplots(len(channels), 2, figsize=(11, 4.75 * len(channels)),
                             constrained_layout=True, squeeze=False)
    for i, (ch, freq) in enumerate(channels):
        name = T["ghz"](freq)
        for j, p in enumerate(POLS):
            ax = axes[i, j]
            lon, lat, tb = data[ch, p]
            in_map = (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N) & np.isfinite(tb)
            vmin, vmax = (np.nanmin(tb[in_map]), np.nanmax(tb[in_map])) if in_map.any() else (None, None)
            if np.isfinite(lon).all() and np.isfinite(lat).all():
                im = ax.pcolormesh(lon, lat, tb, shading="nearest", cmap=cmap, vmin=vmin, vmax=vmax)
            else:
                ok = np.isfinite(lon) & np.isfinite(lat)
                im = ax.scatter(lon[ok], lat[ok], c=tb[ok], s=40, marker="s", cmap=cmap, vmin=vmin, vmax=vmax)
            fig.colorbar(im, ax=ax, shrink=0.85, label=T["cbar"])
            if shore is not None:
                ax.plot(*shore[:2], color=SHORE_COLOR, lw=1.0, label=shore[2])
            if track is not None:
                draw_track(ax, track, track_label(track_path, T))
            ax.set_xlim(W, E)
            ax.set_ylim(S, N)
            ax.set_aspect(1 / np.cos(np.radians((S + N) / 2)))
            ax.set_title(T["panel"](name, p))
            ax.set_xlabel(T["lon"])
            ax.set_ylabel(T["lat"])
            if in_map.any():
                print(f"{freq} GHz {p}: {int(in_map.sum())} pixels on the map, {vmin:.1f}-{vmax:.1f} K")

    handles, labels = axes[0, 0].get_legend_handles_labels()
    if rfi_any:
        from matplotlib.patches import Patch
        handles.append(Patch(color=RFI_COLOR))
        labels.append(T["rfi"])
    if handles:
        fig.legend(handles, labels, loc="lower center", ncol=2, markerscale=6, frameon=False,
                   bbox_to_anchor=(0.5, -0.04))
    when_txt = when.strftime("%Y-%m-%d %H:%M UTC") if when else (m.group(1) if m else "")
    fig.suptitle(f"AMSR3 L1B, {when_txt} ({direction}) - {area_name(box, lang)}\n{T['note']}")

    tag = "" if channels == SETS["23-36"] else "_" + "-".join(f"{float(fr):g}" for _, fr in channels)
    out = (f"amsr3_{when.strftime('%Y%m%d_%H%M')}_{m.group(2)}{tag}.png" if when and m
           else f"amsr3_map{tag}.png")
    return fig, out


def panels(fig):
    """The map panels of a figure from draw_map: list of (title, image, lowest, highest), K."""
    return [(ax.get_title(), im, *im.get_clim()) for ax in fig.axes for im in ax.collections
            if im.colorbar is not None and im.get_clim()[0] is not None]


def fixed_span(region, freq, p):
    """Fixed colour span (lowest, highest), K, of the channel nearest to freq (GHz), the same
    for all instruments. region: "land_water" or "open_sea"; p: 0 = V, 1 = H.
    None if no channel within 2 GHz was measured (18.7 GHz)."""
    table = FIXED[region]
    near = min(table, key=lambda f: abs(f - freq))
    return table[near][p] if abs(near - freq) <= 2 else None


def set_span(im, low, high, lowest, highest):
    """Spread the colours of one panel over low..high, K. Values outside keep the end colour;
    the colour bar then gets a pointed end on that side."""
    extend = {(False, False): "neither", (True, False): "min",
              (False, True): "max", (True, True): "both"}[lowest < low, highest > high]
    label = im.colorbar.ax.get_ylabel()
    im.colorbar.remove()  # the pointed ends can only be chosen for a new colour bar
    im.set_clim(low, high)
    im.figure.colorbar(im, ax=im.axes, shrink=0.85, label=label, extend=extend)


def png_bytes(fig, dpi=200):
    """The figure as a PNG in memory, for showing in the interface."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    return buf.getvalue()


def save_png(fig, out):
    """Save the figure; the name gets _2, _3 ... if it exists. Returns the name used."""
    out = free_name(out)
    with open(out, "xb") as fh:  # "x": never overwrite
        fig.savefig(fh, format="png", dpi=150, bbox_inches="tight")
    print(f"Written {out}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--nc", default="GGWAM3_202510190831A033_S1BTBBGAZ01A26155.nc")
    ap.add_argument("--shore", default="kbg_shoreline_gshhs.csv")
    ap.add_argument("--track", default="bathy_20260618_1011_atl13.csv",
                    help='ATL13 CSV from bathy_test.py, or "none"')
    ap.add_argument("--box", nargs=4, type=float, default=[52.3, 55.2, 40.2, 42.7],
                    metavar=("W", "E", "S", "N"), help="map area, degrees")
    ap.add_argument("--out", help="output PNG (default amsr3_<date>_<time>_<A|D>.png)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en",
                    help="language of the text in the picture")
    ap.add_argument("--set", choices=list(SETS), default="23-36",
                    help="channels: 23.8 and 36.42 GHz, or 6.925, 10 and 89 GHz")
    ap.add_argument("--ten", choices=list(TEN), default="10.25",
                    help="10 GHz channel for --set 6-10-89 (default 10.25)")
    a = ap.parse_args()
    fig, out = draw_map(paths.find(a.nc, "amsr3"), paths.find(a.shore, "shoreline"),
                        paths.find(a.track, "bathy"), a.box, a.lang, channel_set(a.set, a.ten))
    save_png(fig, paths.new(a.out or out, "maps"))


if __name__ == "__main__":
    main()
