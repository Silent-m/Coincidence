"""Maps of the areas saved by the Download tab or amsr3_get.py (data/amsr3_subsets,
data/amsr2_subsets, data/gmi_subsets), for the Map tab (not started by itself).

The files of AMSR3, AMSR2 and GMI have the same layout, so one drawing serves all three.
Same picture as amsr3_map.py: one row per channel, V and H, shoreline, ICESat-2 track.
The file is opened read-only and never changed.
"""

import os
import re
from datetime import datetime, timedelta, timezone

import h5py
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

import coincidence
from amsr3_map import (CMAP, POLS, RFI_COLOR, SHORE_COLOR, TEXT, area_name, draw_track,
                       read_track, shoreline, track_label)

NAME = r"(amsr3|amsr2|gmi)_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)_([AD])"  # file name: date, time, A/D
NUM = r"(-?[\d.]+(?:e[+-]?\d+)?)"  # a number as written by "%g"
BOX = re.compile(rf"box W {NUM} E {NUM} S {NUM} N {NUM}")
CIRCLE = re.compile(rf"circle centre {NUM} ([EW]) {NUM} ([NS]), radius {NUM} km")
# text inside the picture
MISSING = {"en": "Missing or radio interference", "ru": "Нет данных или радиопомехи"}
MISSING_AMSR2 = {"en": "Missing", "ru": "Нет данных"}  # AMSR2 files do not mark interference
NO_CHANNEL = {"en": "This file has no {} channel at this frequency",
              "ru": "На этой частоте в файле нет канала {}"}


def read_box(text):
    """[W, E, S, N] of the area written in the file; for a circle the rectangle around it."""
    m = BOX.search(text)
    if m:
        return [float(x) for x in m.groups()]
    m = CIRCLE.search(text)
    if not m:
        raise ValueError(f"area not understood: {text}")
    lon, ew, lat, ns, r = m.groups()
    lon = float(lon) * (1 if ew == "E" else -1)
    lat = float(lat) * (1 if ns == "N" else -1)
    return list(coincidence.Area(circle=[lon, lat, float(r)]).bbox)


def info(nc):
    """What a file holds: (channels, box). channels: list of (channel code, frequency), from low
    to high frequency; box: [W, E, S, N]."""
    with h5py.File(nc, "r") as f:
        chans = {}
        for name, ds in f.items():
            m = re.fullmatch(r"Tb_Ch(\w+)[VH]", name)
            if m:  # long_name: "brightness temperature 18.7 GHz V"
                chans[m.group(1)] = re.search(r"([\d.]+[AB]?) GHz", _text(ds.attrs["long_name"])).group(1)
        if not chans:
            raise ValueError("no brightness temperatures in the file")
        box = read_box(_text(f.attrs["area"]))
    return sorted(chans.items(), key=lambda c: (ghz(c[1]), c[1])), box


def _text(v):
    return v.decode() if isinstance(v, bytes) else str(v)


def ghz(freq):
    """Frequency as a number: "89.0A" -> 89.0."""
    return float(freq.rstrip("AB"))


def draw_map(nc, shore_path, track_path, box, lang="en", channels=None):
    """Draw the map, one row per channel, V and H. Returns (figure, default output name).
    channels: list of (channel code, frequency) as given by info(); default all in the file."""
    W, E, S, N = box
    channels = channels or info(nc)[0]
    T = TEXT.get(lang, TEXT["en"])
    m = re.search(NAME, os.path.basename(nc))
    way = f" ({T['dir'][m.group(7)]})" if m else ""

    data = {}
    with h5py.File(nc, "r") as f:
        inst = _text(f.attrs["title"]).split()[0]
        for ch, _ in channels:
            lat, lon = f[f"Latitude_P{ch}"][:].astype(float), f[f"Longitude_P{ch}"][:].astype(float)
            for p in POLS:
                if f"Tb_Ch{ch}{p}" in f:  # GMI has no H channel at 23.8 GHz
                    data[ch, p] = lon, lat, f[f"Tb_Ch{ch}{p}"][:].astype(float)
        # time of the scan passing closest to the centre of the area
        lat, lon = f[f"Latitude_P{channels[0][0]}"][:], f[f"Longitude_P{channels[0][0]}"][:]
        d2 = (lat - (S + N) / 2) ** 2 + ((lon - (W + E) / 2) * np.cos(np.radians((S + N) / 2))) ** 2
        secs = float(f["scan_time"][np.unravel_index(np.nanargmin(d2), d2.shape)[0]])
    if not any(((x >= W) & (x <= E) & (y >= S) & (y <= N)).any() for x, y, _ in data.values()):
        raise SystemExit("This file does not cover the area.")
    when = ""
    if np.isfinite(secs):
        when = f"{datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=secs):%Y-%m-%d %H:%M} UTC"

    shore = shoreline(shore_path, box, T)
    track = None
    if track_path.lower() != "none":
        if os.path.exists(track_path):
            track = read_track(track_path)
        else:
            print(f"Track file {track_path} not found - map drawn without it")

    cmap = plt.get_cmap(CMAP).copy()
    cmap.set_bad(RFI_COLOR)  # missing pixels grey
    height = 4.75 * len(channels)
    fig, axes = plt.subplots(len(channels), 2, figsize=(11, height),
                             constrained_layout=True, squeeze=False)
    gaps = False
    handles, labels = [], []
    for i, (ch, freq) in enumerate(channels):
        for j, p in enumerate(POLS):
            ax = axes[i, j]
            if (ch, p) not in data:
                ax.axis("off")
                ax.text(0.5, 0.5, NO_CHANNEL.get(lang, NO_CHANNEL["en"]).format(p), ha="center",
                        va="center", transform=ax.transAxes)
                continue
            lon, lat, tb = data[ch, p]
            on_map = (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N)
            in_map = on_map & np.isfinite(tb)
            gaps |= bool((on_map & ~in_map).any())
            vmin, vmax = (np.min(tb[in_map]), np.max(tb[in_map])) if in_map.any() else (None, None)
            if np.isfinite(lon).all() and np.isfinite(lat).all():
                im = ax.pcolormesh(lon, lat, tb, shading="nearest", cmap=cmap, vmin=vmin, vmax=vmax)
            else:
                ok = np.isfinite(lon) & np.isfinite(lat)
                im = ax.scatter(lon[ok], lat[ok], c=tb[ok], s=40, marker="s", cmap=cmap,
                                vmin=vmin, vmax=vmax, plotnonfinite=True)
            fig.colorbar(im, ax=ax, shrink=0.85, label=T["cbar"])
            if shore is not None:
                ax.plot(*shore[:2], color=SHORE_COLOR, lw=1.0, label=shore[2])
            if track is not None:
                draw_track(ax, track, track_label(track_path, T))
            ax.set_xlim(W, E)
            ax.set_ylim(S, N)
            ax.set_aspect(1 / np.cos(np.radians((S + N) / 2)))
            ax.set_title(T["panel"](T["ghz"](freq), p))
            ax.set_xlabel(T["lon"])
            ax.set_ylabel(T["lat"])
            if not handles:
                handles, labels = ax.get_legend_handles_labels()

    if gaps:
        handles.append(Patch(color=RFI_COLOR))
        text = MISSING_AMSR2 if inst == "AMSR2" else MISSING
        labels.append(text.get(lang, text["en"]))
    if handles:
        fig.legend(handles, labels, loc="lower center", ncol=2, markerscale=6, frameon=False,
                   bbox_to_anchor=(0.5, -0.4 / height))  # 0.4 inch under the maps
    fig.suptitle(f"{inst} L1B, {when}{way} - {area_name(box, lang)}\n{T['note']}")

    stem = os.path.splitext(os.path.basename(nc))[0]
    return fig, f"{stem}_area_{'-'.join(fr for _, fr in channels)}.png"
