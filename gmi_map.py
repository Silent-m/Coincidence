"""Map of GMI (GPM) brightness temperatures over an area, from a local GMI L1B file (V08,
NetCDF4), with the shoreline and an ICESat-2 track. Channels: 23.8 and 36.64 GHz (default),
or 10.65 and 89.0 GHz with --set 10-89. GMI has no H channel at 23.8 GHz.

Same layout as amsr2_map.py and amsr3_map.py. The file is opened read-only and never changed.

Example (Kara-Bogaz-Gol, 18 Oct 2025 night, defaults):
    python gmi_map.py
    python gmi_map.py --lang ru      (text in the picture in Russian)
    python gmi_map.py --set 10-89
    python gmi_map.py --nc 1B.GPM.GMI.TB2021.20250910-S091247-E104600.065463.V08A.nc

Inputs:
  --nc     GMI L1B file (1B.GPM.GMI.TB2021...nc)
  --shore  shoreline CSV (lon,lat; empty line = break), e.g. kbg_shoreline_gshhs.csv
  --track  ATL13 CSV written by bathy_test.py (columns beam, lat, lon), or "none"
Output: gmi_<YYYYMMDD_HHMM>_<A|D>.png, with the frequencies added for --set 10-89
(name gets _2, _3 ... if it exists; never overwritten).
"""

import argparse
import os
from datetime import datetime

import h5py
import matplotlib.pyplot as plt
import numpy as np

import paths
from amsr3_map import (CMAP, SHORE_COLOR, TEXT, TRACK_COLOR, TRACK_EDGE, read_shore, read_track,
                       save_png, track_label)

SWATH = "S1"  # low-frequency swath: 10.65V 10.65H 18.7V 18.7H 23.8V 36.64V 36.64H 89V 89H
NCHAN = 9
# channel sets: frequency in GHz, position in S1/Tb for V and H (None = GMI has no such channel)
SETS = {
    "23-36": [("23.8", {"V": 4, "H": None}), ("36.64", {"V": 5, "H": 6})],
    "10-89": [("10.65", {"V": 0, "H": 1}), ("89.0", {"V": 7, "H": 8})],
}
POLS = ["V", "H"]
NO_CHANNEL = {"en": "GMI has no H channel at this frequency",
              "ru": "У GMI нет канала H на этой частоте"}


def need(f, name):
    if name not in f:
        raise SystemExit(f"Variable {name} not in the file - is it a GMI L1B V08 file?")
    return f[name]


def scan_time(f, row):
    """UTC time of one scan from the ScanTime group."""
    g = need(f, f"{SWATH}/ScanTime")
    t = [int(g[k][row]) for k in ("Year", "Month", "DayOfMonth", "Hour", "Minute", "Second")]
    try:
        return datetime(*t)
    except ValueError:
        print(f"Scan time not understood: {t}")
        return None


def draw_map(nc, shore_path, track_path, box, lang="en", channels=None):
    """Draw the map, one row per channel, V and H. Returns (figure, default output name)."""
    W, E, S, N = box
    channels = channels or SETS["23-36"]
    T = TEXT.get(lang, TEXT["en"])

    with h5py.File(nc, "r") as f:
        tb_ds = need(f, f"{SWATH}/Tb")
        lat = need(f, f"{SWATH}/Latitude")[:].astype(float)
        lon = need(f, f"{SWATH}/Longitude")[:].astype(float)
        if tb_ds.shape != lat.shape + (NCHAN,):
            raise SystemExit(f"{SWATH}/Tb has shape {tb_ds.shape}, expected {lat.shape + (NCHAN,)}")
        bad = (np.abs(lat) > 90) | (np.abs(lon) > 360)
        lat[bad] = np.nan
        lon[bad] = np.nan
        margin = 0.3
        inside = ((lat >= S - margin) & (lat <= N + margin)
                  & (lon >= W - margin) & (lon <= E + margin))
        if not inside.any():
            raise SystemExit("This file does not cover the area.")
        r = np.where(inside.any(axis=1))[0]
        c = np.where(inside.any(axis=0))[0]
        rows, cols = slice(r[0], r[-1] + 1), slice(c[0], c[-1] + 1)
        print(f"Scans {rows.start}-{rows.stop - 1}, pixels {cols.start}-{cols.stop - 1} cover the area")
        # time and direction at the scan passing closest to the centre of the area
        d2 = (lat - (S + N) / 2) ** 2 + ((lon - (W + E) / 2) * np.cos(np.radians((S + N) / 2))) ** 2
        k, pix = np.unravel_index(np.nanargmin(d2), d2.shape)
        when = scan_time(f, int(k))
        north = lat[min(k + 5, lat.shape[0] - 1), pix] > lat[max(k - 5, 0), pix]
        ad = "A" if north else "D"
        tb = tb_ds[rows, cols, :].astype(float)
        tb[(tb <= 0) | (tb > 400)] = np.nan  # missing values are negative (-9999.9)
        quality = f"{SWATH}/scanStatus/dataQuality"
        if quality in f:
            n = int(np.count_nonzero(f[quality][rows]))
            print(f"Scans with a quality warning in the file: {n} (kept)")
    lat, lon = lat[rows, cols], lon[rows, cols]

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

    on_map = (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N)
    fig, axes = plt.subplots(len(channels), 2, figsize=(11, 4.75 * len(channels)),
                             constrained_layout=True, squeeze=False)
    for i, (freq, index) in enumerate(channels):
        for j, p in enumerate(POLS):
            ax = axes[i, j]
            if index[p] is None:
                ax.axis("off")
                ax.text(0.5, 0.5, NO_CHANNEL.get(lang, NO_CHANNEL["en"]), ha="center", va="center",
                        transform=ax.transAxes)
                continue
            val = tb[:, :, index[p]]
            in_map = on_map & np.isfinite(val)
            vmin, vmax = (np.nanmin(val[in_map]), np.nanmax(val[in_map])) if in_map.any() else (None, None)
            if np.isfinite(lon).all() and np.isfinite(lat).all():
                im = ax.pcolormesh(lon, lat, val, shading="nearest", cmap=CMAP, vmin=vmin, vmax=vmax)
            else:
                ok = np.isfinite(lon) & np.isfinite(lat)
                im = ax.scatter(lon[ok], lat[ok], c=val[ok], s=40, marker="s", cmap=CMAP,
                                vmin=vmin, vmax=vmax)
            fig.colorbar(im, ax=ax, shrink=0.85, label=T["cbar"])
            if shore is not None:
                ax.plot(*shore, color=SHORE_COLOR, lw=1.0, label=T["shore"])
            if track is not None:
                ax.plot(*track, ".", color=TRACK_COLOR, ms=1.5, path_effects=TRACK_EDGE,
                        label=track_label(track_path, T))
            ax.set_xlim(W, E)
            ax.set_ylim(S, N)
            ax.set_aspect(1 / np.cos(np.radians((S + N) / 2)))
            ax.set_title(T["panel"](T["ghz"](freq), p))
            ax.set_xlabel(T["lon"])
            ax.set_ylabel(T["lat"])
            if in_map.any():
                print(f"{freq} GHz {p}: {int(in_map.sum())} pixels on the map, {vmin:.1f}-{vmax:.1f} K")

    handles, labels = axes[0, 0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="lower center", ncol=2, markerscale=6, frameon=False,
                   bbox_to_anchor=(0.5, -0.04))
    when_txt = when.strftime("%Y-%m-%d %H:%M UTC") if when else os.path.basename(nc)
    fig.suptitle(f"GMI L1B, {when_txt} ({T['dir'][ad]}) - {T['area']}\n{T['note']}")

    tag = "" if channels == SETS["23-36"] else "_" + "-".join(f"{float(fr):g}" for fr, _ in channels)
    out = f"gmi_{when.strftime('%Y%m%d_%H%M')}_{ad}{tag}.png" if when else f"gmi_map{tag}.png"
    return fig, out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--nc", default="1B.GPM.GMI.TB2021.20251018-S214222-E231535.066058.V08A.nc")
    ap.add_argument("--shore", default="kbg_shoreline_gshhs.csv")
    ap.add_argument("--track", default="bathy_20251019_0930_atl13.csv",
                    help='ATL13 CSV from bathy_test.py, or "none"')
    ap.add_argument("--box", nargs=4, type=float, default=[52.3, 55.2, 40.2, 42.7],
                    metavar=("W", "E", "S", "N"), help="map area, degrees")
    ap.add_argument("--out", help="output PNG (default gmi_<date>_<time>_<A|D>.png)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en",
                    help="language of the text in the picture")
    ap.add_argument("--set", choices=list(SETS), default="23-36",
                    help="channels: 23.8 and 36.64 GHz, or 10.65 and 89 GHz")
    a = ap.parse_args()
    nc = paths.find(a.nc, "gmi")
    if not os.path.isfile(nc):
        raise SystemExit(f"File not found: {nc}")
    fig, out = draw_map(nc, paths.find(a.shore, "shoreline"),
                        paths.find(a.track, "bathy"), a.box, a.lang, SETS[a.set])
    save_png(fig, paths.new(a.out or out, "maps"))


if __name__ == "__main__":
    main()
