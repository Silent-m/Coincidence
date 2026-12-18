"""AMSR2 and AMSR3 brightness temperatures along an ICESat-2 track (V and H).

Channels: 23.8 and 36.5 GHz (default), or 6.9, 10 and 89 GHz with --set 6-10-89
(AMSR3 10 GHz = 10.25 by default, 10.65 with --ten 10.65; AMSR2 has 10.65 only).

A straight line is fitted through the ICESat-2 ATL13 points and extended onto land at both
ends. Every 1 km along the line, each radiometer gives the value of its nearest pixel.
The files are opened read-only and never changed.

Example (Kara-Bogaz-Gol, 19 Oct 2025 day triple, defaults):
    python track_profile.py
    python track_profile.py --lang ru      (text in the picture in Russian)
    python track_profile.py --set 6-10-89

Inputs:
  --h5     AMSR2 L1B HDF5 file (L1SGBTBR)
  --nc     AMSR3 L1B NetCDF file (S1BTBB)
  --track  ATL13 CSV written by bathy_test.py (columns beam, lat, lon); its points = water
  --shore  shoreline CSV (lon,lat; empty line = break), e.g. kbg_shoreline_gshhs.csv
Output: profile_<YYYYMMDD_HHMM>.png and .csv, with the frequencies added for --set 6-10-89
(names get _2, _3 ... if they exist; never overwritten).
AMSR3 pixels flagged "RFI_contaminated" (radio interference) are left out (gap in the line).
"""

import argparse
import csv
import os
import re

import h5py
import matplotlib.pyplot as plt
import numpy as np

import amsr2_map as a2
import paths
import amsr3_map as a3

KM_PER_DEG = 111.32
MAX_KM = 10.0          # a point further than this from every pixel centre gets no value
WATER_BIN = 0.01       # degrees of latitude; a bin with any ATL13 point counts as water
COLORS = {"AMSR2": "#1c7ed6", "AMSR3": "#c2255c"}
# channel sets: AMSR2 frequency (as in its variable names), AMSR3 channel code, AMSR3 frequency
SETS = {
    "23-36": [("23.8", "23", "23.8"), ("36.5", "36", "36.42")],
    "6-10-89": [("6.9", "06", "6.925"), ("10.7", "10u", "10.25"), ("89.0", "89A", "89.0")],
}
POLS = ["V", "H"]

TEXT = {
    "en": {
        "title": "Brightness temperature along the ICESat-2 track",
        "water": "Water on the day (ICESat-2 ATL13)",
        "nearest": "Each point = nearest radiometer pixel; pixels near the shore mix water and land",
        "north": "Latitude, °N  (south → north)",
    },
    "ru": {
        "title": "Радиояркостная температура вдоль трека ICESat-2",
        "water": "Вода в день съёмки (ICESat-2 ATL13)",
        "nearest": "Каждая точка = ближайший пиксель радиометра; у берега пиксели смешивают воду и сушу",
        "north": "Широта, ° с. ш.  (юг → север)",
    },
}


def free_stem(stem, exts=(".png", ".csv")):
    """stem, or stem_2, stem_3 ... such that no output file of that name exists yet."""
    n, out = 1, stem
    while any(os.path.exists(out + e) for e in exts):
        n += 1
        out = f"{stem}_{n}"
    return out


def read_track_beams(path):
    lat, lon = [], []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            if row.get("lat") and row.get("lon"):
                lat.append(float(row["lat"]))
                lon.append(float(row["lon"]))
    if len(lat) < 2:
        raise SystemExit(f"Too few track points in {path}")
    return np.array(lat), np.array(lon)


def to_km(lat, lon, lat0):
    return lon * np.cos(np.radians(lat0)) * KM_PER_DEG, lat * KM_PER_DEG


def nearest(line_lat, line_lon, pix_lat, pix_lon, tb_list):
    """Value of the nearest pixel for every line point (NaN if further than MAX_KM).
    Returns (list of value arrays, distance in km)."""
    lat0 = float(np.mean(line_lat))
    lx, ly = to_km(line_lat, line_lon, lat0)
    ok = np.isfinite(pix_lat) & np.isfinite(pix_lon)
    px, py = to_km(pix_lat[ok], pix_lon[ok], lat0)
    d2 = (lx[:, None] - px[None, :]) ** 2 + (ly[:, None] - py[None, :]) ** 2
    k = np.argmin(d2, axis=1)
    dist = np.sqrt(d2[np.arange(k.size), k])
    far = dist > MAX_KM
    out = []
    for tb in tb_list:
        v = tb[ok][k].astype(float)
        v[far] = np.nan
        out.append(v)
    return out, dist


def channel_set(name, ten="10.25"):
    """Channels of a set; ten picks the AMSR3 10 GHz channel (10.25 or 10.65)."""
    return [(f2,) + a3.TEN[ten] if f2 == "10.7" else (f2, ch, f3) for f2, ch, f3 in SETS[name]]


def amsr2_values(h5, box, line_lat, line_lon, chans):
    """AMSR2 values along the line; positions from 89A + co-registration (as amsr2_map.py)."""
    W, E, S, N = box
    vals = {}
    with h5py.File(h5, "r") as f:
        lat89, lon89 = a2.read_89a(f)
        c1 = a2.coreg(f, "CoRegistrationParameterA1")
        c2 = a2.coreg(f, "CoRegistrationParameterA2")
        for freq, _, _ in chans:
            lat, lon = a2.positions(freq, lat89, lon89, c1, c2, who="AMSR2 ")
            inside = (lat >= S) & (lat <= N) & (lon >= W) & (lon <= E)
            if not inside.any():
                raise SystemExit("The AMSR2 file does not cover the track.")
            r = np.where(inside.any(axis=1))[0]
            c = np.where(inside.any(axis=0))[0]
            rows, cols = slice(r[0], r[-1] + 1), slice(c[0], c[-1] + 1)
            tbs = [a2.scaled(a2.need(f, a2.tb_name(freq, p)), rows, cols) for p in POLS]
            v, dist = nearest(line_lat, line_lon, lat[rows, cols], lon[rows, cols], tbs)
            for p, x in zip(POLS, v):
                vals[freq, p] = x
        # time of the scan passing closest to the middle of the line
        dc = (lat - line_lat.mean()) ** 2 + (lon - line_lon.mean()) ** 2
        when = a2.scan_time(f, int(np.unravel_index(np.nanargmin(dc), dc.shape)[0]))
    print(f"AMSR2: scans {rows.start}-{rows.stop - 1}, pixels {cols.start}-{cols.stop - 1}; "
          f"nearest pixel {np.nanmedian(dist):.1f} km away (median)")
    return vals, when, dist


def amsr3_values(nc, box, line_lat, line_lon, chans):
    """AMSR3 values along the line; each channel has its own positions in the file."""
    vals = {}
    with h5py.File(nc, "r") as f:
        rows, cols, lat23, lon23 = a3.area_block(f, box, margin=0.0)
        for freq2, ch, freq3 in chans:
            lat, lon = a3.coords(f, ch, rows, cols)
            tbs = []
            for p in POLS:
                tb = a3.scaled(a3.need(f, f"Tb_Ch{ch}{p}"), rows, a3.cols_for(ch, cols))
                rfi = a3.rfi_mask(f, ch, p, rows, cols)
                if rfi is not None and rfi.any():
                    tb[rfi] = np.nan
                    print(f"AMSR3 {freq3} GHz {p}: {int(rfi.sum())} pixels flagged RFI_contaminated - left out")
                tbs.append(tb)
            v, dist = nearest(line_lat, line_lon, lat, lon, tbs)
            for p, x in zip(POLS, v):
                vals[freq2, p] = x
        dc = (lat23 - line_lat.mean()) ** 2 + (lon23 - line_lon.mean()) ** 2
        when = a3.scan_time(f, int(np.unravel_index(np.nanargmin(dc), dc.shape)[0]))
    print(f"AMSR3: scans {rows.start}-{rows.stop - 1}, pixels {cols.start}-{cols.stop - 1}; "
          f"nearest pixel {np.nanmedian(dist):.1f} km away (median)")
    return vals, when, dist


def shore_crossings(shore, line_lat, line_lon):
    """Latitudes where the straight line crosses the shoreline."""
    slon, slat = shore
    (x1, y1), (x2, y2) = (line_lon[0], line_lat[0]), (line_lon[-1], line_lat[-1])
    out = []
    for i in range(slon.size - 1):
        x3, y3, x4, y4 = slon[i], slat[i], slon[i + 1], slat[i + 1]
        if not np.isfinite([x3, y3, x4, y4]).all():
            continue
        den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if den == 0:
            continue
        t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
        u = ((x1 - x3) * (y1 - y2) - (y1 - y3) * (x1 - x2)) / den
        if 0 <= t <= 1 and 0 <= u <= 1:
            out.append(y1 + t * (y2 - y1))
    return sorted(out)


def water_runs(track_lat, lo, hi):
    """Latitude stretches covered by ATL13 points (water on the day)."""
    edges = np.arange(lo, hi + WATER_BIN, WATER_BIN)
    has = np.histogram(track_lat, bins=edges)[0] > 0
    runs, start = [], None
    for i, w in enumerate(has):
        if w and start is None:
            start = edges[i]
        if not w and start is not None:
            runs.append((start, edges[i]))
            start = None
    if start is not None:
        runs.append((start, edges[-1]))
    return runs


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--h5", default="GW1AM2_202510190912_030A_L1SGBTBR_2220220.h5")
    ap.add_argument("--nc", default="GGWAM3_202510190831A033_S1BTBBGAZ01A26155.nc")
    ap.add_argument("--track", default="bathy_20251019_0930_atl13.csv")
    ap.add_argument("--shore", default="kbg_shoreline_gshhs.csv")
    ap.add_argument("--lat-range", nargs=2, type=float, default=[40.4, 42.4], metavar=("S", "N"),
                    help="part of the line to show, degrees (default 40.4 42.4)")
    ap.add_argument("--step-km", type=float, default=1.0)
    ap.add_argument("--out", help="output name without extension (default profile_<date>_<time>)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en",
                    help="language of the text in the picture")
    ap.add_argument("--set", choices=list(SETS), default="23-36",
                    help="channels: 23.8 and 36.5 GHz, or 6.9, 10 and 89 GHz")
    ap.add_argument("--ten", choices=list(a3.TEN), default="10.25",
                    help="AMSR3 10 GHz channel for --set 6-10-89 (default 10.25)")
    a = ap.parse_args()
    a.h5, a.nc = paths.find(a.h5, "amsr2"), paths.find(a.nc, "amsr3")
    a.track, a.shore = paths.find(a.track, "bathy"), paths.find(a.shore, "shoreline")
    T = {**a3.TEXT[a.lang], **TEXT[a.lang]}
    chans = channel_set(a.set, a.ten)

    # straight line through the ICESat-2 points: lon = c0 + c1 * lat
    t_lat, t_lon = read_track_beams(a.track)
    c1, c0 = np.polyfit(t_lat, t_lon, 1)
    S, N = a.lat_range
    n = int(round((N - S) * KM_PER_DEG / a.step_km)) + 1
    line_lat = np.linspace(S, N, n)
    line_lon = c0 + c1 * line_lat
    spread = (t_lon - (c0 + c1 * t_lat)) * np.cos(np.radians(t_lat)) * KM_PER_DEG
    print(f"Track line from {a.track}: {t_lat.size} points, beams within "
          f"{spread.min():.1f} .. {spread.max():.1f} km of the line; {n} points along it")
    box = [line_lon.min() - 0.3, line_lon.max() + 0.3, S - 0.1, N + 0.1]

    v2, when2, d2 = amsr2_values(a.h5, box, line_lat, line_lon, chans)
    v3, when3, d3 = amsr3_values(a.nc, box, line_lat, line_lon, chans)

    shore = a3.read_shore(a.shore) if os.path.exists(a.shore) else None
    if shore is None:
        print(f"Shoreline file {a.shore} not found - profile drawn without it")
    cross = shore_crossings(shore, line_lat, line_lon) if shore is not None else []
    runs = water_runs(t_lat, S, N)
    print("GSHHS shore crossings at " + (", ".join(f"{x:.3f}" for x in cross) or "none") + " N")
    print("ATL13 water: " + ", ".join(f"{s:.2f}-{e:.2f}" for s, e in runs) + " N")

    fig, axes = plt.subplots(len(chans), 2, figsize=(13, 4.25 * len(chans)), sharex=True,
                             constrained_layout=True, squeeze=False)
    t2 = when2.strftime("%H:%M UTC") if when2 else ""
    t3 = when3.strftime("%H:%M UTC") if when3 else ""
    for i, (f2, _, f3) in enumerate(chans):
        f2_label = a2.LABEL.get(f2, f2)
        for j, p in enumerate(POLS):
            ax = axes[i, j]
            for s, e in runs:
                ax.axvspan(s, e, color="#a5d8ff", alpha=0.45, lw=0,
                           label=T["water"] if (s, e) == runs[0] else None)
            for k, x in enumerate(cross):
                ax.axvline(x, color="black", ls="--", lw=1, label=T["shore"] if k == 0 else None)
            ax.plot(line_lat, v2[f2, p], color=COLORS["AMSR2"], lw=1.6,
                    label=f"AMSR2, {t2}")
            ax.plot(line_lat, v3[f2, p], color=COLORS["AMSR3"], lw=1.6,
                    label=f"AMSR3, {t3}")
            ax.set_title(T["panel"](T["ghz"](f2_label if f2_label == f3 else f"{f2_label} / {f3}"), p))
            ax.set_ylabel(T["cbar"])
            ax.grid(alpha=0.3)
            if i == len(chans) - 1:
                ax.set_xlabel(T["north"])
            water = np.zeros(n, bool)
            for s, e in runs:
                water |= (line_lat >= s) & (line_lat < e)
            diff = v2[f2, p][water] - v3[f2, p][water]
            if np.isfinite(diff).any():
                print(f"{f2_label} GHz {p}: over ATL13 water AMSR2 - AMSR3 = {np.nanmedian(diff):+.1f} K (median), "
                      f"AMSR2 {np.nanmin(v2[f2, p]):.1f}-{np.nanmax(v2[f2, p]):.1f} K, "
                      f"AMSR3 {np.nanmin(v3[f2, p]):.1f}-{np.nanmax(v3[f2, p]):.1f} K")
    axes[0, 0].set_xlim(S, N)

    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.06))
    m = re.search(r"(\d{8})_(\d{4})", os.path.basename(a.track))
    day = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}" if m else ""
    fig.suptitle(f"{T['title']} {track_label_short(a.track)} - {T['area']}\n{T['nearest']}")

    tag = "" if a.set == "23-36" else "_" + "-".join(f"{float(f3):g}" for _, _, f3 in chans)
    stem = free_stem(paths.new(a.out or (f"profile_{m.group(1)}_{m.group(2)}{tag}" if m else f"profile{tag}"),
                               "profiles"))
    with open(stem + ".png", "xb") as fh:  # "x": never overwrite
        fig.savefig(fh, format="png", dpi=150, bbox_inches="tight")
    with open(stem + ".csv", "x", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        cols = [f"amsr2_{a2.LABEL.get(f2, f2)}{p}" for f2, _, _ in chans for p in POLS] + \
               [f"amsr3_{f3}{p}" for _, _, f3 in chans for p in POLS]
        last = f"{float(chans[-1][2]):.0f}"  # distance to the nearest pixel of the last channel
        w.writerow(["lat", "lon", "atl13_water"] + cols + [f"amsr2_km_{last}", f"amsr3_km_{last}"])
        for k in range(n):
            wat = any(s <= line_lat[k] < e for s, e in runs)
            row = [f"{line_lat[k]:.4f}", f"{line_lon[k]:.4f}", int(wat)]
            row += [f"{v2[f2, p][k]:.2f}" for f2, _, _ in chans for p in POLS]
            row += [f"{v3[f2, p][k]:.2f}" for f2, _, _ in chans for p in POLS]
            row += [f"{d2[k]:.1f}", f"{d3[k]:.1f}"]
            w.writerow(row)
    print(f"Written {stem}.png and {stem}.csv ({day})")


def track_label_short(path):
    m = re.search(r"(\d{8})_(\d{4})", os.path.basename(path))
    if not m:
        return ""
    d, t = m.groups()
    return f"{d[:4]}-{d[4:6]}-{d[6:]} {t[:2]}:{t[2:]} UTC"


if __name__ == "__main__":
    main()
