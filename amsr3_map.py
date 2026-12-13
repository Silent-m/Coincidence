"""Map of AMSR3 brightness temperatures (23.8 and 36.42 GHz, V and H) over an area,
from a local AMSR3 L1B file, with the shoreline and an ICESat-2 track.

Reads only the scans that cross the area (the file is never changed).

Example (Kara-Bogaz-Gol, defaults):
    python amsr3_map.py
    python amsr3_map.py --nc GGWAM3_202510192226D016_S1BTBBGAZ01A26155.nc --track none
    python amsr3_map.py --lang ru      (text in the picture in Russian)

Inputs:
  --nc     AMSR3 L1B NetCDF file (S1BTBB)
  --shore  shoreline CSV (lon,lat; empty line = break), e.g. kbg_shoreline_gshhs.csv
  --track  ATL13 CSV written by bathy_test.py (columns beam, lat, lon), or "none"
Output: amsr3_<YYYYMMDD_HHMM>_<A|D>.png (name gets _2, _3 ... if it exists; never overwritten).
"""

import argparse
import os
import re
from datetime import datetime

import h5py
import matplotlib.pyplot as plt
import numpy as np

CHANNELS = [("23", "23.8"), ("36", "36.42")]  # channel, frequency in GHz
POLS = ["V", "H"]
SHORE_COLOR = "black"
TRACK_COLOR = "#e8590c"

# Text inside the picture, English and Russian (console messages stay English)
TEXT = {
    "en": {
        "ghz": lambda f: f"{f} GHz",
        "dir": {"A": "ascending", "D": "descending"},
        "panel": lambda name, p: f"{name} {p}-pol",
        "cbar": "Brightness temperature, K",
        "shore": "Shoreline (GSHHS)",
        "track": "ICESat-2 track",
        "atl13": "ATL13 water",
        "lon": "Longitude, °E",
        "lat": "Latitude, °N",
        "area": "Kara-Bogaz-Gol",
        "note": "Water is radiometrically cold (dark), land is warm (light)",
    },
    "ru": {
        "ghz": lambda f: f"{f.replace('.', ',')} ГГц",
        "dir": {"A": "восходящий", "D": "нисходящий"},
        "panel": lambda name, p: f"{name}, поляризация {p}",
        "cbar": "Радиояркостная температура, К",
        "shore": "Береговая линия (GSHHS)",
        "track": "Трек ICESat-2",
        "atl13": "вода ATL13",
        "lon": "Долгота, ° в. д.",
        "lat": "Широта, ° с. ш.",
        "area": "Кара-Богаз-Гол",
        "note": "Вода радиометрически холодная (тёмная), суша тёплая (светлая)",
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


def coords(f, ch, rows, cols):
    lat = f[f"Latitude_P{ch}"][rows, cols].astype(float)
    lon = f[f"Longitude_P{ch}"][rows, cols].astype(float)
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


def read_track(path):
    import csv
    lat, lon = [], []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            if row.get("lat") and row.get("lon"):
                lat.append(float(row["lat"]))
                lon.append(float(row["lon"]))
    return np.array(lon), np.array(lat)


def track_label(path, T):
    m = re.search(r"(\d{8})_(\d{4})", os.path.basename(path))
    if not m:
        return f"{T['track']} ({T['atl13']})"
    d, t = m.groups()
    return f"{T['track']} {d[:4]}-{d[4:6]}-{d[6:]} {t[:2]}:{t[2:]} UTC ({T['atl13']})"


def draw_map(nc, shore_path, track_path, box, lang="en"):
    """Draw the 2x2 map. Returns (figure, default output name). The file is opened read-only.
    lang: "en" or "ru", language of the text inside the picture."""
    W, E, S, N = box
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
        for ch, _ in CHANNELS:
            lat, lon = coords(f, ch, rows, cols)
            for p in POLS:
                data[ch, p] = (lon, lat, scaled(need(f, f"Tb_Ch{ch}{p}"), rows, cols))

    shore = read_shore(shore_path) if os.path.exists(shore_path) else None
    if shore is None:
        print(f"Shoreline file {shore_path} not found - map drawn without it")
    track = None
    if track_path.lower() != "none":
        if os.path.exists(track_path):
            track = read_track(track_path)
            print(f"ICESat-2 track: {track[0].size} points from {track_path}")
        else:
            print(f"Track file {track_path} not found - map drawn without it")

    fig, axes = plt.subplots(2, 2, figsize=(11, 9.5), constrained_layout=True)
    for i, (ch, freq) in enumerate(CHANNELS):
        name = T["ghz"](freq)
        for j, p in enumerate(POLS):
            ax = axes[i, j]
            lon, lat, tb = data[ch, p]
            in_map = (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N) & np.isfinite(tb)
            vmin, vmax = (np.nanmin(tb[in_map]), np.nanmax(tb[in_map])) if in_map.any() else (None, None)
            if np.isfinite(lon).all() and np.isfinite(lat).all():
                im = ax.pcolormesh(lon, lat, tb, shading="nearest", cmap="Blues_r", vmin=vmin, vmax=vmax)
            else:
                ok = np.isfinite(lon) & np.isfinite(lat)
                im = ax.scatter(lon[ok], lat[ok], c=tb[ok], s=40, marker="s", cmap="Blues_r", vmin=vmin, vmax=vmax)
            fig.colorbar(im, ax=ax, shrink=0.85, label=T["cbar"])
            if shore is not None:
                ax.plot(*shore, color=SHORE_COLOR, lw=1.0, label=T["shore"])
            if track is not None:
                ax.plot(*track, ".", color=TRACK_COLOR, ms=1.5, label=track_label(track_path, T))
            ax.set_xlim(W, E)
            ax.set_ylim(S, N)
            ax.set_aspect(1 / np.cos(np.radians((S + N) / 2)))
            ax.set_title(T["panel"](name, p))
            ax.set_xlabel(T["lon"])
            ax.set_ylabel(T["lat"])
            if in_map.any():
                print(f"{freq} GHz {p}: {int(in_map.sum())} pixels on the map, {vmin:.1f}-{vmax:.1f} K")

    handles, labels = axes[0, 0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="lower center", ncol=2, markerscale=6, frameon=False,
                   bbox_to_anchor=(0.5, -0.04))
    when_txt = when.strftime("%Y-%m-%d %H:%M UTC") if when else (m.group(1) if m else "")
    fig.suptitle(f"AMSR3 L1B, {when_txt} ({direction}) - {T['area']}\n{T['note']}")

    out = (f"amsr3_{when.strftime('%Y%m%d_%H%M')}_{m.group(2)}.png" if when and m
           else "amsr3_map.png")
    return fig, out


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
    a = ap.parse_args()
    fig, out = draw_map(a.nc, a.shore, a.track, a.box, a.lang)
    save_png(fig, a.out or out)


if __name__ == "__main__":
    main()
