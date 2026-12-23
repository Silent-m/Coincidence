#!/usr/bin/env python3
"""
bathy_test.py - one-pass test: does ICESat-2 see the bottom of the water body?

For one ICESat-2 crossing (e.g. 2025-09-18 23:11 UTC over Kara-Bogaz-Gol):
1. ATL13: lists the beam variables whose names suggest bottom / depth /
   subsurface and prints how often they are filled inside the box.
2. ATL03: reads only the photons of the strong beams inside the box, found
   through the ~20 m segment index (not the whole 0.5-1 GB file), and draws
   photon height against latitude.  A bottom return shows as a second band of
   photons below the water surface.

Usage (PowerShell):
    pip install matplotlib          (if not installed)
    python bathy_test.py --lat 41.3 --lon 53.6 --time "2025-09-18 23:11"

Outputs: bathy_YYYYMMDD_HHMM.png (profile), bathy_YYYYMMDD_HHMM_photons.csv and
bathy_YYYYMMDD_HHMM_atl13.csv (ATL13 values per segment, empty cell = not filled).
--skip-atl03 reads only ATL13 (cheap: ~13 MB even for a long stretch of track).
--h-range LOW HIGH sets the plotted heights relative to the water surface
(default -25 8); e.g. --h-range -10 60 to see land rising above the shore.
Water/land border: taken per beam from the ATL13 segment latitudes (ATL13 has
segments only over water; gaps < 0.02 deg are bridged).  The profile shades the
water stretches and marks each border inside the box with a dashed line; the
photon CSV gets a column over_water (1/0, empty if ATL13 gave nothing).
The water surface is measured from the photons over ATL13 water only, piece by
piece along the track (it is not level in ellipsoidal heights).  Without ATL13
water one level is taken for the whole box, and flat land can be mistaken for it.
Heights are ellipsoidal (h_ph) and NOT corrected for refraction: a bottom
return appears about 1.34 times deeper than it is (true depth ~ 0.75 x apparent).
Uses the same Earthdata login and the same NASA-host check as icesat2.py.
"""
import argparse
import csv
import os
import sys
from datetime import datetime, timedelta, timezone

import earthaccess
import h5py
import numpy as np

import paths
from icesat2 import BEAMS, RUN_GAP, TIMEOUT, data_url, open_remote

KEYS = ("bottom", "depth", "subsurface", "kd")   # ATL13 variable names to look for
WINDOW = (-25.0, 8.0)   # default plotted heights relative to the water surface, m
WATER_GAP = 0.02        # deg; gaps between ATL13 segments shorter than this are bridged
PIECE = 0.05            # deg latitude; the water surface is measured per piece
PIECE_MIN = 50          # photons a piece needs for its own level
EDGE_MARGIN = 0.005     # deg; stretch ends this close to the box edge are not a shore
COLOR_SIGNAL, COLOR_OTHER, WATER_FILL = "#257de0", "#c2c2c2", "#eaf2fc"
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"


def box_slices(lat_ds, lon_ds, s, n, w, e):
    """1-D lat/lon datasets -> [(i0, i1, mask)] for each pass through the box.
    Reads the whole latitude array, but longitude only near the box."""
    la = lat_ds[:]
    idx = np.nonzero((la >= s) & (la <= n))[0]
    out = []
    for run in np.split(idx, np.nonzero(np.diff(idx) > RUN_GAP)[0] + 1) if idx.size else []:
        i0, i1 = run[0], run[-1] + 1
        lo = lon_ds[i0:i1]
        ok = (la[i0:i1] >= s) & (la[i0:i1] <= n) & (lo >= w) & (lo <= e)
        if ok.any():
            out.append((i0, i1, ok))
    return out


def find_url(short_name, version, lat, lon, hb, t):
    """Granule of this product covering time t near the point (NASA host only)."""
    granules = earthaccess.search_data(
        short_name=short_name, version=version,
        bounding_box=(lon - hb, lat - hb, lon + hb, lat + hb),
        temporal=((t - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  (t + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")))
    urls = [u for u in map(data_url, granules) if u]
    return urls[0] if urls else None


def free_stem(stem, endings=("_atl13.csv", ".png", "_photons.csv")):
    """stem, or stem_2, stem_3 ... so that no existing output file is ever overwritten."""
    s, i = stem, 2
    while any(os.path.exists(s + e) for e in endings):
        s, i = f"{stem}_{i}", i + 1
    return s


def water_stretches(lat, gap=WATER_GAP):
    """ATL13 segment latitudes -> [(south, north)] water stretches; gaps < gap bridged."""
    la = np.sort(lat[np.isfinite(lat)])
    if not la.size:
        return []
    cut = np.nonzero(np.diff(la) >= gap)[0]
    return [(float(la[i]), float(la[j])) for i, j in zip(np.r_[0, cut + 1], np.r_[cut, la.size - 1])]


def shore_edges(stretches, s, n, margin=EDGE_MARGIN):
    """Stretch ends inside the box (not at its south/north limit) = water/land borders."""
    return [x for st in stretches for x in st if s + margin < x < n - margin]


def atl13_depth(f, box):
    """Print the bottom/depth-like ATL13 variables and how often they are filled;
    return their values per segment as CSV rows (header first) and the water
    stretches per beam."""
    rows, names_all, water = [], [], {}
    for beam in BEAMS:
        if beam + "/segment_lat" not in f:
            continue
        sl = box_slices(f[beam + "/segment_lat"], f[beam + "/segment_lon"], *box)
        if not sl:
            continue
        n_seg = sum(int(ok.sum()) for _, _, ok in sl)
        names = sorted(k for k in f[beam].keys() if any(x in k.lower() for x in KEYS))
        print(f"  {beam}: {n_seg} segments in the box")
        cols = {"lat": np.concatenate([f[beam + "/segment_lat"][i0:i1][ok] for i0, i1, ok in sl]),
                "lon": np.concatenate([f[beam + "/segment_lon"][i0:i1][ok] for i0, i1, ok in sl])}
        water[beam] = water_stretches(cols["lat"].astype(float))
        for k in names:
            ds = f[f"{beam}/{k}"]
            if not isinstance(ds, h5py.Dataset) or ds.ndim != 1 or ds.shape[0] != f[beam + "/segment_lat"].shape[0]:
                continue
            v = np.concatenate([ds[i0:i1][ok] for i0, i1, ok in sl]).astype(float)
            bad = ~np.isfinite(v) | (np.abs(v) > 1e30)
            fill = ds.attrs.get("_FillValue")
            if fill is not None:
                bad |= v == float(np.asarray(fill).ravel()[0])
            good = v[~bad]
            cols[k] = np.where(bad, np.nan, v)
            units = ds.attrs.get("units", b"")
            units = units.decode() if isinstance(units, bytes) else str(units)
            stats = (f"  min {good.min():.2f}  median {np.median(good):.2f}  max {good.max():.2f} {units}"
                     if good.size else "")
            print(f"      {k:32s} filled {good.size:5d} of {v.size}{stats}")
        for k in cols:
            if k not in names_all:
                names_all.append(k)
        rows += [(beam, {k: cols[k][i] for k in cols}) for i in range(n_seg)]
    header = ["beam"] + names_all
    return [header] + [[b] + ["" if np.isnan(r.get(k, np.nan)) else f"{r[k]:.6g}" for k in names_all]
                       for b, r in rows], water


def atl03_photons(f, box):
    """Strong-beam photons inside the box: {beam: (lat, h, conf)}."""
    def kind(b):
        v = f[b].attrs.get("atlas_beam_type", b"")
        return v.decode() if isinstance(v, bytes) else str(v)
    beams = [b for b in BEAMS if b in f]
    strong = [b for b in beams if kind(b) == "strong"] or beams
    out = {}
    for b in strong:
        g = f[b]
        la, h, cf = [], [], []
        for i0, i1, ok in box_slices(g["geolocation/reference_photon_lat"],
                                     g["geolocation/reference_photon_lon"], *box):
            beg = g["geolocation/ph_index_beg"][i0:i1][ok].astype(np.int64)
            cnt = g["geolocation/segment_ph_cnt"][i0:i1][ok].astype(np.int64)
            have = beg > 0                          # 1-based; 0 = no photons in the segment
            if not have.any():
                continue
            p0, p1 = beg[have].min() - 1, (beg[have] + cnt[have]).max() - 1
            pla = g["heights/lat_ph"][p0:p1]
            plo = g["heights/lon_ph"][p0:p1]
            s, n, w, e = box
            m = (pla >= s) & (pla <= n) & (plo >= w) & (plo <= e)
            la.append(pla[m])
            h.append(g["heights/h_ph"][p0:p1][m])
            cf.append(g["heights/signal_conf_ph"][p0:p1].max(axis=1)[m])
        if la:
            out[b] = tuple(np.concatenate(x) for x in (la, h, cf))
    return out


def water_level(h, cf):
    """Most common height of the high-confidence photons (0.1 m bins)."""
    x = h[cf >= 4] if (cf >= 4).sum() >= 20 else h
    c, e = np.histogram(x, np.arange(x.min(), x.max() + 0.2, 0.1))
    return float(np.median(x[(x >= e[c.argmax()] - 0.5) & (x <= e[c.argmax()] + 0.6)]))


def water_surface(la, h, cf, stretches):
    """Height of the water surface at each photon, and True if it was measured over ATL13
    water. Each stretch has its own levels, one per PIECE, joined by straight lines; between
    the stretches (land) the line runs from one water body to the next."""
    surf = np.full(la.size, np.nan)
    piece = np.floor(la / PIECE)
    all_c, all_l = [], []
    for lo, hi in stretches:
        on = (la >= lo) & (la <= hi)
        c, l = [], []
        for k in np.unique(piece[on]):
            m = on & (piece == k)
            if m.sum() >= PIECE_MIN:
                c.append(float(np.median(la[m])))
                l.append(water_level(h[m], cf[m]))
        if c:
            surf[on] = np.interp(la[on], c, l)
            all_c += c
            all_l += l
    if not all_c:
        return np.full(la.size, water_level(h, cf)), False
    rest = np.isnan(surf)
    surf[rest] = np.interp(la[rest], all_c, all_l)
    return surf, True


def plot(photons, title, path, window=WINDOW, water=None, lat_lim=(-90.0, 90.0)):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(len(photons), 1, figsize=(10, 3.2 * len(photons)), sharex=True, squeeze=False)
    rows = []
    for ax, (b, (la, h, cf)) in zip(axes[:, 0], photons.items()):
        st = (water or {}).get(b, [])
        surf, over_water = water_surface(la, h, cf, st)
        win = (h >= surf + window[0]) & (h <= surf + window[1])
        sig = win & (cf >= 3)
        ow = np.zeros(la.size, bool)
        for i, (lo, hi) in enumerate(st):
            ax.axvspan(lo, hi, color=WATER_FILL, lw=0, zorder=0, label="water (ATL13)" if i == 0 else None)
            ow |= (la >= lo) & (la <= hi)
        for x in shore_edges(st, *lat_lim):
            ax.axvline(x, color=INK2, ls="--", lw=0.8)
            ax.text(x, window[1], f"water/land {x:.3f}° ", rotation=90, va="top", ha="right",
                    fontsize=7, color=INK2)
        ax.scatter(la[win & ~sig], (h - surf)[win & ~sig], s=2, c=COLOR_OTHER, linewidths=0,
                   label="other photons")
        ax.scatter(la[sig], (h - surf)[sig], s=3, c=COLOR_SIGNAL, linewidths=0,
                   label="signal (confidence 3-4)")
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_ylim(*window)
        ax.grid(True, color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.set_ylabel("height above surface, m", color=INK2)
        below = int((sig & (h < surf - 1.0)).sum())
        ax.set_title(f"{b}: {la.size} photons, {int(sig.sum())} signal in window, "
                     f"{below} signal more than 1 m below the surface"
                     + ("" if over_water else "; surface NOT CERTAIN (no ATL13 water)"), fontsize=9, color=INK, loc="left")
        rows += [(b, f"{a:.6f}", f"{x:.3f}", f"{x - z:.3f}", int(c), int(o) if st else "")
                 for a, x, z, c, o in zip(la[win], h[win], surf[win], cf[win], ow[win])]
        level = f"{surf[la.argmin()]:.2f} m in the south, {surf[la.argmax()]:.2f} m in the north"
        if not over_water:
            level = f"{surf[0]:.2f} m, NOT CERTAIN: no ATL13 water on this beam, it can be land"
        print(f"  {b}: {la.size} photons in the box, surface (ellipsoid) {level}; "
              f"{int(sig.sum())} signal photons in the window, {below} of them > 1 m below the surface")
    axes[0, 0].legend(loc="lower right", fontsize=8, frameon=False, markerscale=4)
    axes[-1, 0].set_xlabel("latitude, deg N", color=INK2)
    fig.suptitle(title + "  (heights not corrected for refraction: true depth ~ 0.75 x apparent)",
                 fontsize=10, color=INK)
    fig.tight_layout()
    with open(path, "xb") as fh:              # "x": never overwrite
        fig.savefig(fh, format="png", dpi=150)
    return rows


def main():
    ap = argparse.ArgumentParser(description="ICESat-2 bottom-return test for one crossing")
    ap.add_argument("--lat", type=float, required=True, help="latitude, deg N")
    ap.add_argument("--lon", type=float, required=True, help="longitude, deg E")
    ap.add_argument("--time", required=True, help='crossing time, UTC, "YYYY-MM-DD HH:MM" (from icesat2_crossings.csv)')
    ap.add_argument("--half-box", type=float, default=0.1, help="half size of the box, deg (default 0.1)")
    ap.add_argument("--block-kb", type=int, default=256, help="size of one remote read, KiB (default 256)")
    ap.add_argument("--skip-atl03", action="store_true", help="read only ATL13 (no photon profile)")
    ap.add_argument("--h-range", type=float, nargs=2, default=WINDOW, metavar=("LOW", "HIGH"),
                    help="plotted heights relative to the water surface, m (default -25 8)")
    args = ap.parse_args()
    t = datetime.strptime(args.time, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    b = args.half_box
    box = (args.lat - b, args.lat + b, args.lon - b, args.lon + b)

    urls = {p: find_url(p, "007", args.lat, args.lon, b, t)
            for p in ("ATL13",) + (() if args.skip_atl03 else ("ATL03",))}
    for p, u in urls.items():
        print(f"{p}: {u.rsplit('/', 1)[-1] if u else 'no granule found'}")
    if not any(urls.values()):
        sys.exit("Nothing to read.")

    earthaccess.login(persist=False)          # asks for user name / password; nothing is stored
    fs = earthaccess.get_fsspec_https_session()
    fs.client_kwargs["timeout"] = TIMEOUT

    def read(url, func):
        with open_remote(fs, url, args.block_kb) as fobj:
            with h5py.File(fobj, "r") as f:
                res = func(f, box)
            print(f"  ({getattr(fobj.cache, 'total_requested_bytes', 0) / 1e6:.1f} MB read)")
            return res

    base = paths.new(f"bathy_{t:%Y%m%d_%H%M}", "bathy")
    stem = free_stem(base)     # never overwrite earlier outputs
    if stem != base:
        print(f"Earlier outputs exist; this run writes {stem}*")
    water = {}
    if urls["ATL13"]:
        print("\nATL13 bottom / depth / subsurface variables inside the box:")
        rows, water = read(urls["ATL13"], atl13_depth)
        with open(stem + "_atl13.csv", "x", newline="", encoding="utf-8-sig") as fh:
            csv.writer(fh).writerows(rows)
        print(f"Written {stem}_atl13.csv ({len(rows) - 1} segments)")
        print(f"\nWater stretches from ATL13, deg N (gaps < {WATER_GAP}° bridged):")
        for beam, st in water.items():
            edges = shore_edges(st, box[0], box[1])
            print(f"  {beam}: " + ", ".join(f"{lo:.3f}-{hi:.3f}" for lo, hi in st)
                  + (f"   water/land at {', '.join(f'{x:.3f}' for x in edges)}" if edges
                     else "   (no border inside the box)"))
    if urls.get("ATL03"):
        print("\nATL03 photons of the strong beams inside the box:")
        photons = read(urls["ATL03"], atl03_photons)
        if not photons:
            sys.exit("No ATL03 photons inside the box.")
        rows = plot(photons, f"ICESat-2 ATL03, {t:%Y-%m-%d %H:%M} UTC, "
                             f"{args.lat} N {args.lon} E ±{b}°", stem + ".png", tuple(args.h_range),
                    water, box[:2])
        with open(stem + "_photons.csv", "x", newline="", encoding="utf-8-sig") as fh:
            wr = csv.writer(fh)
            wr.writerow(["beam", "lat", "h_ellipsoid_m", "h_above_surface_m", "signal_conf", "over_water"])
            wr.writerows(rows)
        print(f"\nWritten {stem}.png and {stem}_photons.csv")


if __name__ == "__main__":
    main()
