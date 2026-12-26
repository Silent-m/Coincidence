#!/usr/bin/env python3
"""
bathy_line.py - bathymetry and land heights along one ICESat-2 track, from shore
to shore, drawn in several ways.  Reads ATL03 (photons), ATL13 (water) and
ATL08 (land) granules that are already on disk: no internet, no login.  Only the
part of each file inside the area is read.  Results are never overwritten.

Heights: photon and land heights are taken above the geoid (EGM2008, from the
ATL03 file), and the water surface is measured from the photons in pieces of
0.05 deg latitude, so a long line does not tilt.  Photon depths are NOT corrected
for refraction (true depth ~ 0.75 x apparent); ATL13 depths already are.

Pictures (results/bathy, line_<YYYYMMDD_HHMM>_<kind>.png):
  overview  photons and ATL08 ground over the whole line, heights above the geoid
  depth     the water column, -12 ... +6 m from the water surface, ATL13 depths
  excess    the same with the usual photon profile of the water taken away, so the
            fixed receiver echoes fade and the bottom stands out
  shores    zoom on the south and north shores: bottom rising into the land
  map       map of the track coloured by depth (water) and height (land), next to
            one profile with a stretched height scale (land and bottom together)
plus line_<...>_profile.csv: ATL08 ground and ATL13 bottom points with heights.

Example (PowerShell, from the project folder):
    python bathy_line.py
    python bathy_line.py --lang ru
    python bathy_line.py --atl03 data/IceSat-2/ATL03_....h5 --atl13 ... --atl08 ...
"""
import argparse
import csv
import math
import os
import sys
from datetime import datetime, timedelta, timezone

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm, Normalize

import paths
from amsr3_map import read_shore
from track_depth import ECHOES, REFRACTION, water_stretches

BEAMS = ("gt1l", "gt1r", "gt2l", "gt2r", "gt3l", "gt3r")
ATLAS_EPOCH = datetime(2018, 1, 1, tzinfo=timezone.utc)   # delta_time origin (GPS, no new leap s)
DIR = "data/IceSat-2"
DEFAULTS = {"atl03": "ATL03_20250918230641_00672906_007_01.h5",
            "atl13": "ATL13_20250918192635_00652901_007_01.h5",
            "atl08": "ATL08_20250918230641_00672906_007_01.h5"}
BOX = (52.3, 55.2, 40.2, 42.7)       # W E S N, as the maps
PIECE = 0.05          # deg latitude; water surface measured per piece
SAME_PASS_S = 600     # ATL13 / ATL08 points within this time of the photons = same pass
MIN_COL = 50          # photons a column needs for the excess picture
EDGE_MARGIN = 0.005   # deg; stretch ends this close to the photon ends are not a shore
SHORE_ZOOM = 0.12     # deg on each side of a shore
EX_TOP = -0.4         # m; the excess picture shows only what lies below this (not the surface)
DRY_MIN = 0.3         # m above the water; lower ATL08 "ground" inside ATL13 water is not land
H_DEPTH = (-12.0, 6.0)
H_SHORE = (-8.0, 25.0)
WATER_STRIP, INK2, ECHO_COLOR = "#5b9bd5", "#666666", "#d6731e"
DEPTH_COLOR, GROUND_COLOR, SURF_COLOR = "#c0392b", "#8a5a2b", "#1f5fa8"
BEAM_COLORS = ("#1f77b4", "#2ca02c", "#9467bd")

TEXT = {
    "en": {
        "title": lambda when, kind: f"ICESat-2 along the track, {when}: {kind}",
        "overview": "photons and ground, whole line",
        "depth": "water column and bottom",
        "excess": "bottom with the usual water profile taken away",
        "shores": "south and north shores",
        "map": "track map and height / depth profile",
        "lat": "Latitude, °N", "lon": "Longitude, °E",
        "h_geoid": "Height above geoid, m",
        "h_app": "From the water surface, m (apparent)",
        "true": "True depth, m",
        "h_sym": "Height above water level, m\n(+ land, − depth; stretched scale)",
        "cbar": "Part of the photons in the column",
        "cbar_ex": "Photons above the usual water profile (part of column)",
        "water": "Water (ATL13)", "border": "water/land",
        "ground": "Ground (ATL08)", "surface": "Water surface (photons)",
        "dots": "ATL13 depth (drawn at depth / 0.75)", "bottom": "Bottom (ATL13 depth)",
        "echo": "Receiver echo depths (not the bottom)",
        "shore": "Shoreline (GSHHS)",
        "depth_c": "Depth, m (ATL13)", "land_c": "Height above water level, m (ATL08)",
        "south": "south shore", "north": "north shore", "noshore": "no shore inside the area",
        "beam": lambda b, n: f"{b}: {n} photons",
        "note": lambda wl: (f"Water surface {wl:+.2f} m above the geoid (EGM2008). "
                            "Photon heights not corrected for refraction: true depth ≈ 0.75 × apparent"),
        "note_ex": "Only water columns; red = more photons than usual at that depth (bottom or turbid layer)",
    },
    "ru": {
        "title": lambda when, kind: f"ICESat-2 вдоль трассы, {when}: {kind}",
        "overview": "фотоны и поверхность земли, вся трасса",
        "depth": "толща воды и дно",
        "excess": "дно (обычный профиль воды вычтен)",
        "shores": "южный и северный берега",
        "map": "карта трассы и профиль высот / глубин",
        "lat": "Широта, ° с. ш.", "lon": "Долгота, ° в. д.",
        "h_geoid": "Высота над геоидом, м",
        "h_app": "От поверхности воды, м (кажущ.)",
        "true": "Истинная глубина, м",
        "h_sym": "Высота над уровнем воды, м\n(+ суша, − глубина; растянутая шкала)",
        "cbar": "Доля фотонов в столбце",
        "cbar_ex": "Избыток фотонов над обычным профилем воды (доля столбца)",
        "water": "Вода (ATL13)", "border": "граница воды и суши",
        "ground": "Поверхность земли (ATL08)", "surface": "Поверхность воды (фотоны)",
        "dots": "Глубина ATL13 (нанесена как глубина / 0,75)", "bottom": "Дно (глубина ATL13)",
        "echo": "Ложные глубины: эхо приёмника (не дно)",
        "shore": "Береговая линия (GSHHS)",
        "depth_c": "Глубина, м (ATL13)", "land_c": "Высота над уровнем воды, м (ATL08)",
        "south": "южный берег", "north": "северный берег", "noshore": "в районе нет берега",
        "beam": lambda b, n: f"{b}: фотонов — {n}",
        "note": lambda wl: (f"Поверхность воды {wl:+.2f} м над геоидом (EGM2008). "
                            "Высоты фотонов даны без поправки за преломление: истинная глубина ≈ 0,75 × кажущейся"),
        "note_ex": "Только столбцы над водой; красным показано, где фотонов больше обычного для этой глубины (дно или мутный слой)",
    },
}


# ---------------------------------------------------------------- reading

def in_box(la, lo, box):
    w, e, s, n = box
    return (la >= s) & (la <= n) & (((lo - w) % 360.0) <= ((e - w) % 360.0))


def text(v):
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)


def valid(v, limit=1e4):
    v = np.asarray(v, float)
    return np.isfinite(v) & (np.abs(v) < limit)


def read_atl03(path, box):
    """Strong-beam photons in the area: {beam: dict(lat, h, conf, t, geoid_lat, geoid)}."""
    out = {}
    with h5py.File(path, "r") as f:
        beams = [b for b in BEAMS if b in f]
        strong = [b for b in beams if text(f[b].attrs.get("atlas_beam_type", "")) == "strong"] or beams
        for b in strong:
            g = f[b]
            sl = g["geolocation/reference_photon_lat"][:]
            so = g["geolocation/reference_photon_lon"][:]
            idx = np.nonzero(in_box(sl, so, box))[0]
            if not idx.size:
                continue
            runs = np.split(idx, np.nonzero(np.diff(idx) > 1000)[0] + 1)
            run = max(runs, key=len)                      # one pass through the area
            i0, i1 = run[0], run[-1] + 1
            beg = g["geolocation/ph_index_beg"][i0:i1].astype(np.int64)
            cnt = g["geolocation/segment_ph_cnt"][i0:i1].astype(np.int64)
            have = beg > 0                                # 1-based; 0 = no photons
            if not have.any():
                continue
            p0, p1 = beg[have].min() - 1, (beg[have] + cnt[have]).max() - 1
            la, lo = g["heights/lat_ph"][p0:p1], g["heights/lon_ph"][p0:p1]
            m = in_box(la, lo, box)
            d = {"lat": la[m].astype(float), "h": g["heights/h_ph"][p0:p1][m].astype(float),
                 "conf": g["heights/signal_conf_ph"][p0:p1].max(axis=1)[m],
                 "t": g["heights/delta_time"][p0:p1][m].astype(float)}
            if "geophys_corr/geoid" in g:
                geo, gl = g["geophys_corr/geoid"][i0:i1].astype(float), sl[i0:i1].astype(float)
                ok = valid(geo, 200)
                order = np.argsort(gl[ok])
                d["geoid_lat"], d["geoid"] = gl[ok][order], geo[ok][order]
            out[b] = d
    return out


def read_atl13(path, box, beams, tc):
    """ATL13 water segments of the same pass: {beam: dict(lat, lon, depth)}."""
    out = {}
    with h5py.File(path, "r") as f:
        for b in beams:
            if b + "/segment_lat" not in f:
                continue
            g = f[b]
            la, lo = g["segment_lat"][:].astype(float), g["segment_lon"][:].astype(float)
            m = in_box(la, lo, box)
            if "delta_time" in g:
                m &= np.abs(g["delta_time"][:] - tc) < SAME_PASS_S
            dep = np.full(la.size, np.nan)
            if "water_depth" in g:
                v = g["water_depth"][:].astype(float)
                bad = ~valid(v, 1e3)
                fill = g["water_depth"].attrs.get("_FillValue")
                if fill is not None:
                    bad |= v == float(np.asarray(fill).ravel()[0])
                dep = np.where(bad, np.nan, v)
            out[b] = {"lat": la[m], "lon": lo[m], "depth": dep[m]}
    return out


def read_atl08(path, box, beams, tc):
    """ATL08 ground heights (100 m segments, ellipsoidal) of the same pass: {beam: dict}."""
    out = {}
    with h5py.File(path, "r") as f:
        for b in beams:
            if b + "/land_segments/terrain/h_te_best_fit" not in f:
                continue
            g = f[b + "/land_segments"]
            la, lo = g["latitude"][:].astype(float), g["longitude"][:].astype(float)
            h = g["terrain/h_te_best_fit"][:].astype(float)
            m = in_box(la, lo, box) & valid(h)
            if "delta_time" in g:
                m &= np.abs(g["delta_time"][:] - tc) < SAME_PASS_S
            out[b] = {"lat": la[m], "lon": lo[m], "h": h[m]}
    return out


# ------------------------------------------------------------- heights

def geoid_at(d, lat):
    """Geoid height (m) at these latitudes, from the ATL03 segments of the beam."""
    if "geoid" not in d or not d["geoid"].size:
        return np.zeros_like(np.asarray(lat, float))
    return np.interp(lat, d["geoid_lat"], d["geoid"])


def mode_level(x):
    """Most common height (0.1 m bins), refined by the median around it."""
    med = np.median(x)
    x = x[np.abs(x - med) < 10]
    c, e = np.histogram(x, np.arange(x.min(), x.max() + 0.2, 0.1))
    top = e[c.argmax()]
    return float(np.median(x[(x >= top - 0.5) & (x <= top + 0.6)]))


def surface_pieces(lat, hg, conf, stretches):
    """Water surface (above geoid) per PIECE of latitude, from photons over ATL13 water."""
    wet = np.zeros(lat.size, bool)
    for lo, hi in stretches:
        wet |= (lat >= lo) & (lat <= hi)
    good = wet & (conf >= 4)
    if good.sum() < 200:
        good = wet
    if not good.any():
        return np.array([]), np.array([])
    k = np.floor(lat[good] / PIECE).astype(int)
    centres, levels = [], []
    for kk in np.unique(k):
        x = hg[good][k == kk]
        if x.size >= 50:
            centres.append((kk + 0.5) * PIECE)
            levels.append(mode_level(x))
    return np.array(centres), np.array(levels)


def main_stretch(st):
    return max(st, key=lambda s: s[1] - s[0]) if st else None


def shores(st, lat_lim):
    """South and north end of the longest water stretch, if inside the photon range."""
    ms = main_stretch(st)
    if ms is None:
        return None, None
    s = ms[0] if ms[0] > lat_lim[0] + EDGE_MARGIN else None
    n = ms[1] if ms[1] < lat_lim[1] - EDGE_MARGIN else None
    return s, n


# ---------------------------------------------------------------- drawing

def column_part(lat, y, xe, ye):
    """Photon counts per cell divided by the column total (all heights in ye)."""
    H, _, _ = np.histogram2d(lat, y, bins=[xe, ye])
    return H / H.sum(axis=1, keepdims=True).clip(1), H.sum(axis=1)


def density(ax, lat, y, xe, ye, vmin=1e-4, vmax=0.2):
    P, _ = column_part(lat, y, xe, ye)
    P[P == 0] = np.nan
    return ax.pcolormesh(xe, ye, P.T, norm=LogNorm(vmin, vmax), cmap="Blues", shading="flat", zorder=2)


def water_marks(ax, st, lat_lim, T, label=True, text_on=True):
    for i, (lo, hi) in enumerate(st):
        ax.axvspan(lo, hi, ymin=0.965, ymax=1, color=WATER_STRIP, lw=0, zorder=5,
                   label=T["water"] if (label and i == 0) else None)
        for x in (lo, hi):
            if lat_lim[0] + EDGE_MARGIN < x < lat_lim[1] - EDGE_MARGIN:
                ax.axvline(x, color=INK2, ls="--", lw=0.8, zorder=6)
                if text_on:
                    ax.text(x, 0.95, f"{T['border']} {x:.3f}° ", rotation=90, va="top", ha="right",
                            fontsize=7, color=INK2, transform=ax.get_xaxis_transform(), zorder=6)


def echo_lines(ax, T):
    for i, z in enumerate(ECHOES):
        ax.axhline(-z, color=ECHO_COLOR, lw=0.8, ls=":", zorder=3, label=T["echo"] if i == 0 else None)


def true_axis(ax, T):
    """Right axis with the true depth (0.75 x apparent) for the part below the surface."""
    sec = ax.secondary_yaxis("right", functions=(lambda y: y * REFRACTION, lambda y: y / REFRACTION))
    sec.set_yticks([-v for v in range(0, 10)])
    sec.set_yticklabels([str(v) for v in range(0, 10)])
    sec.set_ylabel(T["true"], fontsize=8)


def finish(fig, axes, T, when, kind, note, out):
    axes.flat[0].legend(fontsize=7, loc="lower left", frameon=False, markerscale=2)
    fig.suptitle(f"{T['title'](when, T[kind])}\n{note}", fontsize=10)
    with open(out, "xb") as fh:                   # "x": never overwrite
        fig.savefig(fh, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Written {out}")


def free_stem(stem, endings):
    s, i = stem, 2
    while any(os.path.exists(s + e) for e in endings):
        s, i = f"{stem}_{i}", i + 1
    return s


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description="ICESat-2 bathymetry and land heights along one track (files on disk)")
    for k, name in DEFAULTS.items():
        ap.add_argument("--" + k, default=f"{DIR}/{name}", help=f"{k.upper()} granule (default {DIR}/{name})")
    ap.add_argument("--box", nargs=4, type=float, default=list(BOX), metavar=("W", "E", "S", "N"),
                    help="area, deg (default 52.3 55.2 40.2 42.7)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en", help="language of the pictures")
    a = ap.parse_args()
    T = TEXT[a.lang]
    box = tuple(a.box)
    files = {}
    for k in DEFAULTS:
        p = getattr(a, k)
        p = p if os.path.isabs(p) or os.path.exists(p) else os.path.join(paths.HERE, p)
        if not os.path.basename(p).upper().startswith(k.upper() + "_"):
            sys.exit(f"--{k}: {p} is not an {k.upper()} file name")
        if not os.path.isfile(p):
            if k == "atl08":
                print(f"No ATL08 file ({p}): pictures without the ground line")
                p = None
            else:
                sys.exit(f"--{k}: {p} not found")
        files[k] = p

    print(f"Reading photons from {os.path.basename(files['atl03'])} (strong beams, area only) ...")
    ph = read_atl03(files["atl03"], box)
    if not ph:
        sys.exit("No ATL03 photons in the area.")
    tc = float(np.median(np.concatenate([d["t"] for d in ph.values()])))
    when_dt = ATLAS_EPOCH + timedelta(seconds=tc)
    when = f"{when_dt:%Y-%m-%d %H:%M} UTC"
    beams = list(ph)
    a13 = read_atl13(files["atl13"], box, beams, tc)
    a08 = read_atl08(files["atl08"], box, beams, tc) if files["atl08"] else {}
    if not any("geoid" in d for d in ph.values()):
        print("WARNING: no geoid in the ATL03 file - heights are above the ellipsoid")

    # heights above the geoid, water surface per piece, heights from the surface
    lat_lim = (min(d["lat"].min() for d in ph.values()), max(d["lat"].max() for d in ph.values()))
    wls = []
    for b, d in ph.items():
        d["hg"] = d["h"] - geoid_at(d, d["lat"])
        st = water_stretches(a13.get(b, {}).get("lat", np.array([])))
        d["st"] = st
        c, lv = surface_pieces(d["lat"], d["hg"], d["conf"], st)
        if not c.size:
            sys.exit(f"{b}: no water surface found (no ATL13 water in the area?)")
        d["surf"] = lambda x, c=c, lv=lv: np.interp(x, c, lv)
        d["rel"] = d["hg"] - d["surf"](d["lat"])
        d["wl"] = float(np.median(lv))
        wls.append(d["wl"])
        g8 = a08.get(b)
        if g8 is not None and g8["lat"].size:
            g8["hg"] = g8["h"] - geoid_at(d, g8["lat"])
            g8["rel"] = g8["hg"] - d["surf"](g8["lat"])
            # inside ATL13 water, ATL08 "ground" at or below DRY_MIN is the water surface or
            # bottom photons, not land: left out (dry flats inside the water mask stay)
            wet8 = np.zeros(g8["lat"].size, bool)
            for lo, hi_ in st:
                wet8 |= (g8["lat"] >= lo) & (g8["lat"] <= hi_)
            drop = wet8 & (g8["rel"] < DRY_MIN)
            for k in ("lat", "lon", "h", "hg", "rel"):
                g8[k] = g8[k][~drop]
            g8["dropped"] = int(drop.sum())
        s, n = shores(st, lat_lim)
        dep = a13.get(b, {}).get("depth", np.array([]))
        dep = dep[np.isfinite(dep)]
        print(f"  {b}: {d['lat'].size} photons {d['lat'].min():.3f}-{d['lat'].max():.3f} N; "
              f"water surface {d['wl']:+.2f} m above geoid (pieces {lv.min():+.2f} … {lv.max():+.2f}, "
              f"{len(lv)} pieces); shores {s if s is None else round(s, 3)} / {n if n is None else round(n, 3)}; "
              f"ATL13 depths {dep.size}" + (f" (median {np.median(dep):.2f}, max {dep.max():.2f} m)" if dep.size else "")
              + (f"; ATL08 ground {g8['lat'].size} segments, up to {g8['rel'].max():+.1f} m above water"
                 f" ({g8.get('dropped', 0)} over water left out)"
                 if g8 is not None and g8["lat"].size else "; no ATL08 ground"))
    wl = float(np.median(wls))
    note = T["note"](wl)
    xe = np.arange(lat_lim[0], lat_lim[1] + 0.0025, 0.0025)
    nb = len(beams)

    base = paths.new(f"line_{when_dt:%Y%m%d_%H%M}", "bathy")
    kinds = ("overview", "depth", "excess", "shores", "map")
    stem = free_stem(base, [f"_{k}.png" for k in kinds] + ["_profile.csv"])
    if stem != base:
        print(f"Earlier outputs exist; this run writes {os.path.basename(stem)}_*")

    # 1. overview: photons and ground above the geoid
    hi = wl + 20
    for g8 in a08.values():
        if g8["lat"].size:
            hi = max(hi, float(np.percentile(g8["hg"], 99.5)))
    ye = np.arange(wl - 15, hi + 15, 0.5)
    fig, axes = plt.subplots(nb, 1, figsize=(12, 3.2 * nb), sharex=True, squeeze=False, constrained_layout=True)
    im = None
    for ax, b in zip(axes[:, 0], beams):
        d = ph[b]
        im = density(ax, d["lat"], d["hg"], xe, ye, 1e-4, 0.3)
        g8 = a08.get(b)
        if g8 is not None and g8["lat"].size:
            ax.scatter(g8["lat"], g8["hg"], s=3, c=GROUND_COLOR, zorder=4, label=T["ground"])
        for lo, hi_ in d["st"]:
            x = np.linspace(lo, hi_, 50)
            ax.plot(x, d["surf"](x), color=SURF_COLOR, lw=0.8, zorder=4)
        water_marks(ax, d["st"], lat_lim, T)
        ax.set_ylim(ye[0], ye[-1])
        ax.set_xlim(*lat_lim)
        ax.set_ylabel(T["h_geoid"])
        ax.set_title(T["beam"](b, d["lat"].size), fontsize=9, loc="left")
    fig.colorbar(im, ax=axes[:, 0], shrink=0.6, label=T["cbar"])
    axes[-1, 0].set_xlabel(T["lat"])
    finish(fig, axes, T, when, "overview", note, f"{stem}_overview.png")

    # 2. depth: water column relative to the surface; 3. excess
    ye = np.arange(H_DEPTH[0], H_DEPTH[1] + 0.05, 0.1)
    for kind in ("depth", "excess"):
        fig, axes = plt.subplots(nb, 1, figsize=(12, 3.2 * nb), sharex=True, squeeze=False, constrained_layout=True)
        im = None
        for ax, b in zip(axes[:, 0], beams):
            d = ph[b]
            if kind == "depth":
                im = density(ax, d["lat"], d["rel"], xe, ye)
            else:
                P, tot = column_part(d["lat"], d["rel"], xe, ye)
                mid = (xe[:-1] + xe[1:]) / 2
                wet = np.zeros(mid.size, bool)
                for lo, hi_ in d["st"]:
                    wet |= (mid >= lo) & (mid <= hi_)
                wet &= tot >= MIN_COL
                ex = np.full(P.shape, np.nan)
                if wet.sum() >= 5:
                    ref = np.median(P[wet], axis=0)
                    ex[wet] = P[wet] - ref
                ex[~(ex > 0)] = np.nan
                ex[:, (ye[:-1] + ye[1:]) / 2 > EX_TOP] = np.nan      # below the surface only
                vmax = np.nanpercentile(ex, 99) if np.isfinite(ex).any() else 1.0
                im = ax.pcolormesh(xe, ye, ex.T, norm=Normalize(0, vmax), cmap="Reds", shading="flat", zorder=2)
            g8 = a08.get(b)
            if g8 is not None and g8["lat"].size:
                ax.scatter(g8["lat"], g8["rel"], s=3, c=GROUND_COLOR, zorder=4, label=T["ground"])
            w = a13.get(b)
            if w is not None:
                ok = np.isfinite(w["depth"])
                if kind == "depth":
                    ax.scatter(w["lat"][ok], -w["depth"][ok] / REFRACTION, s=5, c=DEPTH_COLOR, zorder=4,
                               label=T["dots"])
                else:        # open rings, so the red band under them stays visible
                    ax.scatter(w["lat"][ok], -w["depth"][ok] / REFRACTION, s=7, facecolors="none",
                               edgecolors="k", linewidths=0.4, zorder=4, label=T["dots"])
            echo_lines(ax, T)
            ax.axhline(0, color=SURF_COLOR, lw=0.6, zorder=3)
            water_marks(ax, d["st"], lat_lim, T)
            ax.set_ylim(*H_DEPTH)
            ax.set_xlim(*lat_lim)
            ax.set_ylabel(T["h_app"])
            true_axis(ax, T)
            ax.set_title(T["beam"](b, d["lat"].size), fontsize=9, loc="left")
        fig.colorbar(im, ax=axes[:, 0], shrink=0.6, label=T["cbar"] if kind == "depth" else T["cbar_ex"])
        axes[-1, 0].set_xlabel(T["lat"])
        finish(fig, axes, T, when, kind, note if kind == "depth" else f"{note}\n{T['note_ex']}",
               f"{stem}_{kind}.png")

    # 4. shores: zoom on the south and north ends of the main water stretch
    ye = np.arange(H_SHORE[0], H_SHORE[1] + 0.05, 0.1)
    fig, axes = plt.subplots(nb, 2, figsize=(12, 3.2 * nb), squeeze=False, constrained_layout=True)
    im = None
    for r, b in enumerate(beams):
        d = ph[b]
        for c, (key, x0) in enumerate(zip(("south", "north"), shores(d["st"], lat_lim))):
            ax = axes[r, c]
            if x0 is None:
                ax.text(0.5, 0.5, T["noshore"], ha="center", va="center", transform=ax.transAxes)
                ax.set_axis_off()
                continue
            lim = (x0 - SHORE_ZOOM, x0 + SHORE_ZOOM)
            m = (d["lat"] >= lim[0]) & (d["lat"] <= lim[1])
            xz = np.arange(lim[0], lim[1] + 0.0005, 0.0005)
            im = density(ax, d["lat"][m], d["rel"][m], xz, ye)
            g8 = a08.get(b)
            if g8 is not None and g8["lat"].size:
                ax.scatter(g8["lat"], g8["rel"], s=6, c=GROUND_COLOR, zorder=4, label=T["ground"])
            w = a13.get(b)
            if w is not None:
                ok = np.isfinite(w["depth"])
                ax.scatter(w["lat"][ok], -w["depth"][ok] / REFRACTION, s=6, c=DEPTH_COLOR, zorder=4, label=T["dots"])
            ax.axhline(0, color=SURF_COLOR, lw=0.6, zorder=3)
            water_marks(ax, d["st"], lim, T, label=(r == 0 and c == 0))
            ax.set_xlim(*lim)
            ax.set_ylim(*H_SHORE)
            ax.set_title(f"{b}, {T[key]} {x0:.3f}°", fontsize=9, loc="left")
            if c == 0:
                ax.set_ylabel(T["h_app"])
            if r == nb - 1:
                ax.set_xlabel(T["lat"])
    if im is not None:
        fig.colorbar(im, ax=axes, shrink=0.6, label=T["cbar"])
    finish(fig, axes, T, when, "shores", note, f"{stem}_shores.png")

    # 5. map + profile with a stretched height scale; and the CSV of these points
    rows = []
    fig = plt.figure(figsize=(15, 6.5), constrained_layout=True)
    gs = fig.add_gridspec(1, 2, width_ratios=[1, 1.7])
    axm, axp = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])
    shore_path = paths.find("kbg_shoreline_gshhs.csv", "shoreline")
    if os.path.exists(shore_path):
        axm.plot(*read_shore(shore_path), color="black", lw=0.8, label=T["shore"])
    dmax = max([float(np.nanpercentile(w["depth"], 99)) for w in a13.values()
                if np.isfinite(w["depth"]).any()] or [3.0])
    hmax = max([float(np.percentile(g["rel"], 99.5)) for g in a08.values() if "rel" in g and g["rel"].size] or [10.0])
    sc_w = sc_l = None
    for i, b in enumerate(beams):
        d, col = ph[b], BEAM_COLORS[i % len(BEAM_COLORS)]
        g8, w = a08.get(b), a13.get(b)
        if g8 is not None and "rel" in g8 and g8["lat"].size:
            o = np.argsort(g8["lat"])
            sc_l = axm.scatter(g8["lon"], g8["lat"], c=g8["rel"], s=4, cmap="YlOrBr", vmin=0, vmax=hmax, zorder=3)
            axp.plot(g8["lat"][o], g8["rel"][o], ".", ms=2, color=col, label=f"{b} {T['ground']}")
            rows += [("ATL08", b, f"{x:.6f}", f"{y:.6f}", f"{h:.2f}", f"{r:.2f}", "")
                     for x, y, h, r in zip(g8["lat"], g8["lon"], g8["hg"], g8["rel"])]
        if w is not None:
            ok = np.isfinite(w["depth"])
            sc_w = axm.scatter(w["lon"][ok], w["lat"][ok], c=w["depth"][ok], s=4, cmap="Blues", vmin=0,
                               vmax=dmax, zorder=4)
            axp.plot(w["lat"][ok], -w["depth"][ok], "o", ms=2, mfc="none", color=col, label=f"{b} {T['bottom']}")
            wlb = d["surf"](w["lat"][ok])
            rows += [("ATL13", b, f"{x:.6f}", f"{y:.6f}", f"{s_ - z:.2f}", f"{-z:.2f}", f"{z:.2f}")
                     for x, y, s_, z in zip(w["lat"][ok], w["lon"][ok], wlb, w["depth"][ok])]
        for x in shores(d["st"], lat_lim):
            if x is not None:
                axp.axvline(x, color=INK2, ls="--", lw=0.6)
    if sc_w is not None:
        fig.colorbar(sc_w, ax=axm, shrink=0.5, label=T["depth_c"], location="bottom")
    if sc_l is not None:
        fig.colorbar(sc_l, ax=axm, shrink=0.5, label=T["land_c"], location="bottom")
    w_, e_, s_, n_ = box
    axm.set_xlim(w_, e_)
    axm.set_ylim(s_, n_)
    axm.set_aspect(1 / math.cos(math.radians((s_ + n_) / 2)))
    axm.set_xlabel(T["lon"])
    axm.set_ylabel(T["lat"])
    axp.axhline(0, color=SURF_COLOR, lw=0.8)
    axp.set_yscale("symlog", linthresh=5)
    lo_, hi_ = axp.get_ylim()
    ticks = [t for t in (-20, -10, -5, -4, -3, -2, -1, 0, 1, 2, 5, 10, 20, 50, 100, 200, 500) if lo_ <= t <= hi_]
    axp.set_yticks(ticks)
    axp.set_yticklabels([str(t) for t in ticks])
    axp.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    axp.set_xlim(*lat_lim)
    axp.set_xlabel(T["lat"])
    axp.set_ylabel(T["h_sym"])
    axp.grid(True, color="#e7e7e7", lw=0.5)
    axp.legend(fontsize=7, loc="upper left", frameon=False, markerscale=3, ncol=2)
    fig.suptitle(f"{T['title'](when, T['map'])}\n{note}", fontsize=10)
    with open(f"{stem}_map.png", "xb") as fh:
        fig.savefig(fh, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Written {stem}_map.png")
    with open(f"{stem}_profile.csv", "x", newline="", encoding="utf-8-sig") as fh:
        wr = csv.writer(fh)
        wr.writerow(["source", "beam", "lat", "lon", "h_geoid_m", "height_above_water_m", "depth_true_m"])
        wr.writerows(rows)
    print(f"Written {stem}_profile.csv ({len(rows)} points)")


if __name__ == "__main__":
    main()
