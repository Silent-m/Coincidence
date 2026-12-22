"""Map of AMSR2 brightness temperatures (V and H) over an area, from a local AMSR2 L1B file,
with the shoreline and an ICESat-2 track. Channels: 23.8 and 36.5 GHz (default), or
6.9, 10.65 and 89.0 GHz (89A) with --set 6-10-89.

Same layout as amsr3_map.py. The file is opened read-only and never changed.

Example (Kara-Bogaz-Gol, 19 Oct 2025 ascending, defaults):
    python amsr2_map.py
    python amsr2_map.py --lang ru      (text in the picture in Russian)
    python amsr2_map.py --set 6-10-89

Inputs:
  --h5     AMSR2 L1B HDF5 file (L1SGBTBR)
  --shore  shoreline CSV (lon,lat; empty line = break), e.g. kbg_shoreline_gshhs.csv
  --track  ATL13 CSV written by bathy_test.py (columns beam, lat, lon), or "none"
Output: amsr2_<YYYYMMDD_HHMM>_<A|D>.png, with the frequencies added for --set 6-10-89
(name gets _2, _3 ... if it exists; never overwritten).

Geolocation: AMSR2 L1B stores positions only for the 89 GHz pixels. The 6.9-36.5 GHz
positions are calculated from the 89A positions with the co-registration parameters A1 and A2
stored in the file (JAXA Level 1 format specification). Without them the map is 5-7 km off.
"""

import argparse
import os
import re
from datetime import datetime, timedelta

import h5py
import matplotlib.pyplot as plt
import numpy as np

import paths
from amsr3_map import (CMAP, SHORE_COLOR, TEXT, TRACK_COLOR, TRACK_EDGE, read_shore, read_track,
                       save_png, track_label)

# channel sets, GHz as in the AMSR2 variable names (10.7 = the 10.65 GHz channel)
SETS = {"23-36": ["23.8", "36.5"], "6-10-89": ["6.9", "10.7", "89.0"]}
CHANNELS = SETS["23-36"]
LABEL = {"10.7": "10.65"}  # frequency shown in the picture
POLS = ["V", "H"]
LAT89A = "Latitude of Observation Point for 89A"
LON89A = "Longitude of Observation Point for 89A"
LEAP_SINCE_1993 = 10  # leap seconds between 1993-01-01 and 2017-2026 ("Scan Time" is TAI93)
COREG_KEY = {"6.9": "6G", "7.3": "7G", "10.7": "10G", "18.7": "18G",
             "23.8": "23G", "36.5": "36G"}  # names inside CoRegistrationParameterA1 / A2


def need(f, name):
    if name not in f:
        word = name.split(" (")[0].split(" of ")[0].lower()
        similar = sorted(k for k in f.keys() if word in k.lower())
        raise SystemExit(f"Variable '{name}' not in the file. Similar names: {', '.join(similar) or 'none'}")
    return f[name]


def read_89a(f):
    """Latitude and longitude of all 89A pixels (NaN = missing)."""
    lat = need(f, LAT89A)[:].astype(float)
    lon = need(f, LON89A)[:].astype(float)
    bad = (np.abs(lat) > 90) | (np.abs(lon) > 360)
    lat[bad] = np.nan
    lon[bad] = np.nan
    return lat, lon


def coreg(f, name):
    """Co-registration parameter per frequency from a file attribute such as
    "6G-1.25000,7G-1.00000,...,36G-1.00000" -> {"6G": 1.25, ...}; {} if absent."""
    if name not in f.attrs:
        return {}
    v = np.ravel(f.attrs[name])[0]
    text = v.decode() if isinstance(v, bytes) else str(v)
    out = {}
    for item in text.split(","):
        key, _, val = item.strip().partition("-")
        try:
            out[key] = float(val)
        except ValueError:
            pass
    return out


def unit(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1)


def low_freq_coords(lat89, lon89, a1, a2):
    """Positions of the low-frequency pixels: from 89A pixel 1, 3, 5 ... go a1 steps towards
    the next 89A pixel (2, 4, 6 ...) and a2 steps sideways (one step = distance between the two)."""
    p1 = unit(lat89[:, 0::2], lon89[:, 0::2])
    p2 = unit(lat89[:, 1::2], lon89[:, 1::2])
    ez = np.cross(p1, p2)
    ez /= np.linalg.norm(ez, axis=-1, keepdims=True)
    ey = np.cross(ez, p1)
    th = np.arccos(np.clip((p1 * p2).sum(-1), -1, 1))[..., None]
    pt = np.cos(a2 * th) * (np.cos(a1 * th) * p1 + np.sin(a1 * th) * ey) + np.sin(a2 * th) * ez
    return np.degrees(np.arcsin(pt[..., 2])), np.degrees(np.arctan2(pt[..., 1], pt[..., 0]))


def tb_name(freq, p):
    """AMSR2 variable name; 89 GHz uses the A-scan (its positions are stored in the file)."""
    if freq == "89.0":
        return f"Brightness Temperature (89.0GHz-A,{p})"
    return f"Brightness Temperature ({freq}GHz,{p})"


def positions(freq, lat89, lon89, a1, a2, who=""):
    """Pixel positions of one channel: 89A as stored, lower frequencies from 89A + co-registration."""
    if freq == "89.0":
        return lat89, lon89
    k = COREG_KEY[freq]
    if k in a1 and k in a2:
        print(f"{who}{freq} GHz positions: co-registration A1 = {a1[k]}, A2 = {a2[k]}")
        return low_freq_coords(lat89, lon89, a1[k], a2[k])
    print(f"{who}{freq} GHz: no co-registration parameters in the file - "
          "89A pixels 1, 3, 5 ... used (map 5-7 km off)")
    return lat89[:, 0::2], lon89[:, 0::2]


def scaled(ds, rows, cols):
    """Read a block of a uint16 Tb variable and convert to kelvin (NaN = missing)."""
    raw = ds[rows, cols].astype(float)
    scale = float(np.ravel(ds.attrs.get("SCALE FACTOR", [0.01]))[0])
    bad = (raw == 0) | (raw >= 65534)
    return np.where(bad, np.nan, raw * scale)


def scan_time(f, row):
    """UTC time of one scan from "Scan Time" (seconds since 1993-01-01, TAI93)."""
    if "Scan Time" not in f:
        return None
    t = float(np.ravel(f["Scan Time"][row])[0])
    return datetime(1993, 1, 1) + timedelta(seconds=t - LEAP_SINCE_1993)


def draw_map(h5, shore_path, track_path, box, lang="en", channels=None):
    """Draw the map, one row per channel, V and H. Returns (figure, default output name)."""
    W, E, S, N = box
    channels = channels or CHANNELS
    T = TEXT.get(lang, TEXT["en"])

    m = re.search(r"GW1AM2_(\d{12})_\d{3}([AD])", os.path.basename(h5))
    direction = T["dir"].get(m.group(2), "") if m else ""

    with h5py.File(h5, "r") as f:
        lat89, lon89 = read_89a(f)
        a1, a2 = coreg(f, "CoRegistrationParameterA1"), coreg(f, "CoRegistrationParameterA2")
        pos = {freq: positions(freq, lat89, lon89, a1, a2) for freq in channels}
        lat_all, lon_all = pos[channels[0]]  # the block is found on the first (low) channel
        margin = 0.3
        inside = ((lat_all >= S - margin) & (lat_all <= N + margin)
                  & (lon_all >= W - margin) & (lon_all <= E + margin))
        if not inside.any():
            raise SystemExit("This file does not cover the area.")
        r = np.where(inside.any(axis=1))[0]
        c = np.where(inside.any(axis=0))[0]
        rows, cols = slice(r[0], r[-1] + 1), slice(c[0], c[-1] + 1)
        print(f"Scans {rows.start}-{rows.stop - 1}, pixels {cols.start}-{cols.stop - 1} cover the area")
        # time of the scan passing closest to the centre of the area
        d2 = (lat_all - (S + N) / 2) ** 2 + (lon_all - (W + E) / 2) ** 2
        when = scan_time(f, int(np.unravel_index(np.nanargmin(d2), d2.shape)[0]))
        data = {}
        for freq in channels:
            c = slice(2 * cols.start, 2 * cols.stop) if freq == "89.0" else cols  # 486 vs 243 pixels
            lat, lon = pos[freq][0][rows, c], pos[freq][1][rows, c]
            for p in POLS:
                tb = scaled(need(f, tb_name(freq, p)), rows, c)
                if tb.shape != lat.shape:
                    raise SystemExit(f"{freq} GHz {p}: {tb.shape} pixels but {lat.shape} positions")
                data[freq, p] = (lon, lat, tb)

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

    fig, axes = plt.subplots(len(channels), 2, figsize=(11, 4.75 * len(channels)),
                             constrained_layout=True, squeeze=False)
    for i, freq in enumerate(channels):
        for j, p in enumerate(POLS):
            ax = axes[i, j]
            lon, lat, tb = data[freq, p]
            in_map = (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N) & np.isfinite(tb)
            vmin, vmax = (np.nanmin(tb[in_map]), np.nanmax(tb[in_map])) if in_map.any() else (None, None)
            if np.isfinite(lon).all() and np.isfinite(lat).all():
                im = ax.pcolormesh(lon, lat, tb, shading="nearest", cmap=CMAP, vmin=vmin, vmax=vmax)
            else:
                ok = np.isfinite(lon) & np.isfinite(lat)
                im = ax.scatter(lon[ok], lat[ok], c=tb[ok], s=40, marker="s", cmap=CMAP, vmin=vmin, vmax=vmax)
            fig.colorbar(im, ax=ax, shrink=0.85, label=T["cbar"])
            if shore is not None:
                ax.plot(*shore, color=SHORE_COLOR, lw=1.0, label=T["shore"])
            if track is not None:
                ax.plot(*track, ".", color=TRACK_COLOR, ms=1.5, path_effects=TRACK_EDGE,
                        label=track_label(track_path, T))
            ax.set_xlim(W, E)
            ax.set_ylim(S, N)
            ax.set_aspect(1 / np.cos(np.radians((S + N) / 2)))
            ax.set_title(T["panel"](T["ghz"](LABEL.get(freq, freq)), p))
            ax.set_xlabel(T["lon"])
            ax.set_ylabel(T["lat"])
            if in_map.any():
                print(f"{freq} GHz {p}: {int(in_map.sum())} pixels on the map, {vmin:.1f}-{vmax:.1f} K")

    handles, labels = axes[0, 0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="lower center", ncol=2, markerscale=6, frameon=False,
                   bbox_to_anchor=(0.5, -0.04))
    when_txt = when.strftime("%Y-%m-%d %H:%M UTC") if when else (m.group(1) if m else "")
    fig.suptitle(f"AMSR2 L1B, {when_txt} ({direction}) - {T['area']}\n{T['note']}")

    tag = "" if channels == SETS["23-36"] else "_" + "-".join(
        f"{float(LABEL.get(fr, fr)):g}" for fr in channels)
    out = (f"amsr2_{when.strftime('%Y%m%d_%H%M')}_{m.group(2)}{tag}.png" if when and m
           else f"amsr2_map{tag}.png")
    return fig, out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--h5", default="GW1AM2_202510190912_030A_L1SGBTBR_2220220.h5")
    ap.add_argument("--shore", default="kbg_shoreline_gshhs.csv")
    ap.add_argument("--track", default="bathy_20251019_0930_atl13.csv",
                    help='ATL13 CSV from bathy_test.py, or "none"')
    ap.add_argument("--box", nargs=4, type=float, default=[52.3, 55.2, 40.2, 42.7],
                    metavar=("W", "E", "S", "N"), help="map area, degrees")
    ap.add_argument("--out", help="output PNG (default amsr2_<date>_<time>_<A|D>.png)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en",
                    help="language of the text in the picture")
    ap.add_argument("--set", choices=list(SETS), default="23-36",
                    help="channels: 23.8 and 36.5 GHz, or 6.9, 10.65 and 89 GHz")
    a = ap.parse_args()
    fig, out = draw_map(paths.find(a.h5, "amsr2"), paths.find(a.shore, "shoreline"),
                        paths.find(a.track, "bathy"), a.box, a.lang, SETS[a.set])
    save_png(fig, paths.new(a.out or out, "maps"))


if __name__ == "__main__":
    main()
