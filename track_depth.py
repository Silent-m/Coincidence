"""Depth picture along an ICESat-2 track, from the CSV files written by bathy_test.py.

With a photons file (bathy_test.py run with ATL03): photon density per latitude column
(darker = more photons) against the height above the water surface, one panel per strong
beam, and the ATL13 depths as red dots. Without one (run with --skip-atl03): the ATL13
depths alone. Water stretches from ATL13 are marked (blue strip along the top on the photon picture,
shading on the depth picture), water/land borders dashed.

Example:
    python track_depth.py --track bathy_20250918_2311_atl13.csv
    python track_depth.py --track bathy_20250918_2311_2_atl13.csv --lang ru

The photons file is found from the track name (..._atl13.csv -> ..._photons.csv).
Output: depth_<YYYYMMDD_HHMM>[_n].png in results/bathy (never overwritten).
Photon heights are NOT corrected for refraction (true depth ~ 0.75 x apparent);
ATL13 depths are already corrected, so on the photon picture they are drawn at
depth / 0.75 to sit on the same scale.
"""

import argparse
import os
import re

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm

import paths
from amsr3_map import save_png

REFRACTION = 0.75          # true depth ~ 0.75 x apparent depth
ECHOES = (2.3, 4.2)        # apparent depths of the receiver echoes, m
WATER_GAP = 0.02           # deg; same as bathy_test.py: shorter gaps between ATL13 segments bridged
EDGE_MARGIN = 0.005        # deg; stretch ends this close to the picture edge are not a shore
LAT_STEP = 0.0025          # deg, width of one photon column
H_STEP = 0.1               # m, height of one photon cell
H_RANGE = (-12.0, 1.5)     # m above the water surface, photon picture
WATER_FILL, WATER_STRIP = "#eaf2fc", "#5b9bd5"   # water: shading (depths only) / strip on top (photons)
DEPTH_COLOR, ECHO_COLOR, INK2 = "#c0392b", "#d6731e", "#666666"

TEXT = {
    "en": {
        "title": lambda when: f"ICESat-2 along the track, {when}",
        "title_ph": "photon density (log) and ATL13 depths",
        "title_13": "ATL13 depths (no photon file for this track)",
        "beam": lambda b, n: f"{b}: {n} ATL13 depths",
        "lat": "Latitude, °N",
        "h_app": "From the surface, m (apparent)",
        "depth": "Depth, m (ATL13)",
        "cbar": "Part of the photons in the column",
        "water": "Water (ATL13)",
        "border": "water/land",
        "dots_ph": "ATL13 depth (drawn at depth / 0.75)",
        "dots_13": "ATL13 depth",
        "echo": "Receiver echo depths (not the bottom)",
        "note_ph": "Photon heights not corrected for refraction: true depth ≈ 0.75 × apparent",
        "note_13": "ATL13 depths are corrected for refraction",
    },
    "ru": {
        "title": lambda when: f"ICESat-2 вдоль трассы, {when}",
        "title_ph": "плотность фотонов (лог. шкала) и глубины ATL13",
        "title_13": "глубины ATL13 (для этой трассы нет файла фотонов)",
        "beam": lambda b, n: f"{b}: глубин ATL13 — {n}",
        "lat": "Широта, ° с. ш.",
        "h_app": "От поверхности, м (кажущ.)",
        "depth": "Глубина, м (ATL13)",
        "cbar": "Доля фотонов в столбце",
        "water": "Вода (ATL13)",
        "border": "граница воды и суши",
        "dots_ph": "Глубина ATL13 (нанесена как глубина / 0,75)",
        "dots_13": "Глубина ATL13",
        "echo": "Ложные глубины: эхо приёмника (не дно)",
        "note_ph": "Высоты фотонов даны без поправки за преломление: истинная глубина ≈ 0,75 × кажущейся",
        "note_13": "В глубины ATL13 внесена поправка за преломление",
    },
}


def photons_for(track):
    """Photons file of the same bathy_test.py run, or None."""
    p = re.sub(r"_atl13\.csv$", "_photons.csv", track)
    return p if p != track and os.path.exists(p) else None


def water_stretches(lat, gap=WATER_GAP):
    """ATL13 segment latitudes -> [(south, north)] water stretches (as in bathy_test.py)."""
    la = np.sort(lat[np.isfinite(lat)])
    if not la.size:
        return []
    cut = np.nonzero(np.diff(la) >= gap)[0]
    return [(float(la[i]), float(la[j])) for i, j in zip(np.r_[0, cut + 1], np.r_[cut, la.size - 1])]


def strong_beams(a13):
    """Per beam pair (gt1, gt2, gt3) the beam with more ATL13 segments = the strong one."""
    n = a13["beam"].value_counts()
    out = []
    for pair in ("gt1", "gt2", "gt3"):
        have = [b for b in (pair + "l", pair + "r") if b in n]
        if have:
            out.append(max(have, key=lambda b: n[b]))
    return out


def draw_depth(track, photons=None, lang="en"):
    """Draw the picture. Returns (figure, default output name).
    photons: photons CSV, or None to look for it next to the track file ("none" = do not)."""
    T = TEXT.get(lang, TEXT["en"])
    if photons is None:
        photons = photons_for(track)
    elif photons == "none":
        photons = None
    a13 = pd.read_csv(track, encoding="utf-8-sig", usecols=lambda c: c in ("beam", "lat", "water_depth"))
    if "water_depth" not in a13:
        a13["water_depth"] = np.nan
    ph = None
    if photons:
        ph = pd.read_csv(photons, encoding="utf-8-sig", usecols=["beam", "lat", "h_above_surface_m"])
        beams = [b for b in ("gt1l", "gt1r", "gt2l", "gt2r", "gt3l", "gt3r") if b in set(ph["beam"])]
        lat_lim = (ph["lat"].min(), ph["lat"].max())
        print(f"Photons: {len(ph)} from {photons}")
    else:
        beams = strong_beams(a13)
        lat_lim = (a13["lat"].min(), a13["lat"].max())
        print("No photons file for this track - ATL13 depths only")
    if not beams:
        raise SystemExit("No beam in the track file.")

    fig, axes = plt.subplots(len(beams), 1, figsize=(11, 3.0 * len(beams)), sharex=True,
                             squeeze=False, constrained_layout=True)
    dmax = np.nanmax(a13["water_depth"]) if a13["water_depth"].notna().any() else 5.0
    im = None
    for ax, b in zip(axes[:, 0], beams):
        seg = a13[a13["beam"] == b]
        dep = seg[seg["water_depth"].notna()]
        for i, (lo, hi) in enumerate(water_stretches(seg["lat"].to_numpy(float))):
            if ph is not None:   # photons cover the whole panel: water as a strip along the top
                ax.axvspan(lo, hi, ymin=0.965, ymax=1, color=WATER_STRIP, lw=0, zorder=5,
                           label=T["water"] if i == 0 else None)
            else:
                ax.axvspan(lo, hi, color=WATER_FILL, lw=0, zorder=0, label=T["water"] if i == 0 else None)
            for x in (lo, hi):
                if lat_lim[0] + EDGE_MARGIN < x < lat_lim[1] - EDGE_MARGIN:
                    ax.axvline(x, color=INK2, ls="--", lw=0.8, zorder=1)
                    ax.text(x, 0.98, f"{T['border']} {x:.3f}° ", rotation=90, va="top", ha="right",
                            fontsize=7, color=INK2, transform=ax.get_xaxis_transform())
        if ph is not None:
            p = ph[ph["beam"] == b]
            H, xe, ye = np.histogram2d(p["lat"], p["h_above_surface_m"],
                                       bins=[np.arange(lat_lim[0], lat_lim[1] + LAT_STEP, LAT_STEP),
                                             np.arange(H_RANGE[0], H_RANGE[1] + H_STEP / 2, H_STEP)])
            H = H / H.sum(axis=1, keepdims=True).clip(1)      # part of the photons per column
            H[H == 0] = np.nan                               # empty cells stay see-through
            im = ax.pcolormesh(xe, ye, H.T, norm=LogNorm(1e-4, 0.2), cmap="Blues", shading="flat", zorder=2)
            for i, z in enumerate(ECHOES):
                ax.axhline(-z, color=ECHO_COLOR, lw=0.8, ls=":", zorder=3, label=T["echo"] if i == 0 else None)
            ax.scatter(dep["lat"], -dep["water_depth"] / REFRACTION, s=6, c=DEPTH_COLOR, zorder=4,
                       label=T["dots_ph"])
            ax.set_ylim(*H_RANGE)
            ax.set_ylabel(T["h_app"])
        else:
            for i, z in enumerate(ECHOES):
                ax.axhline(z * REFRACTION, color=ECHO_COLOR, lw=0.8, ls=":", zorder=3,
                           label=T["echo"] if i == 0 else None)
            ax.scatter(dep["lat"], dep["water_depth"], s=6, c=DEPTH_COLOR, zorder=4, label=T["dots_13"])
            ax.set_ylim(max(dmax * 1.1, 4.0), 0)              # depth grows downwards
            ax.set_ylabel(T["depth"])
        ax.set_xlim(*lat_lim)
        ax.set_title(T["beam"](b, len(dep)), fontsize=9, loc="left")
        print(f"  {b}: {len(seg)} ATL13 segments, {len(dep)} depths")
    if im is not None:
        fig.colorbar(im, ax=axes[:, 0], shrink=0.6, label=T["cbar"])
    axes[0, 0].legend(fontsize=8, loc="lower left", frameon=False, markerscale=2)
    axes[-1, 0].set_xlabel(T["lat"])

    m = re.search(r"(\d{8})_(\d{4})", os.path.basename(track))
    when = f"{m[1][:4]}-{m[1][4:6]}-{m[1][6:]} {m[2][:2]}:{m[2][2:]} UTC" if m else ""
    kind = T["title_ph"] if ph is not None else T["title_13"]
    fig.suptitle(f"{T['title'](when)}: {kind}\n{T['note_ph'] if ph is not None else T['note_13']}")
    stem = re.sub(r"^bathy_|_atl13\.csv$", "", os.path.basename(track))
    return fig, f"depth_{stem}.png"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--track", required=True, help="ATL13 CSV from bathy_test.py")
    ap.add_argument("--photons", help='photons CSV (default: found from the track name; "none" = not used)')
    ap.add_argument("--out", help="output PNG (default depth_<date>_<time>.png)")
    ap.add_argument("--lang", choices=["en", "ru"], default="en", help="language of the text in the picture")
    a = ap.parse_args()
    track = paths.find(a.track, "bathy")
    photons = a.photons if a.photons in (None, "none") else paths.find(a.photons, "bathy")
    fig, out = draw_depth(track, photons, a.lang)
    save_png(fig, paths.new(a.out or out, "bathy"))


if __name__ == "__main__":
    main()
