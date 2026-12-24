"""Small maps for the list of passes in the Download tab: the strip of each pass across the area.

The strip is drawn from the outline of the pass in JAXA's catalogue, which the search has
already received: no login and no extra traffic. The edge of the strip is an estimate
(for GMI uncertain by about 25 km). Blue: strip, dark line: shoreline, red: area.

world_shoreline.npz: coastline and lakes of Natural Earth, 1:50 million (public domain,
naturalearthdata.com), in 0.01 degree; -32768 separates the lines.
"""

import base64
import io
import math
import os

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image

import coincidence

SHORELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "world_shoreline.npz")
WIDTH, HEIGHT = 600, 480         # picture size, pixels
HALF_KM = 1500.0                 # the map reaches this far west and east of the area centre
STRIP = np.array([150, 195, 240], np.float32)


def flat(lon, lat, centre):
    """coincidence.project for arrays: km on a flat map centred on the area."""
    c, e, n = coincidence.frame(centre)
    p, l = np.radians(lat), np.radians(lon)
    v = np.stack([np.cos(p) * np.cos(l), np.cos(p) * np.sin(l), np.sin(p)])
    d = np.arccos(np.clip(np.tensordot(c, v, 1), -1, 1))
    k = coincidence.R_EARTH / np.sinc(d / np.pi)
    return k * np.tensordot(e, v, 1), k * np.tensordot(n, v, 1)


def half_size(area):
    """Half width and half height of the map, km: a large area gets a larger map."""
    W, E, S, N = area.bbox
    x = (E - W) / 2 * coincidence.KM * math.cos(math.radians(area.centre[1]))
    y = (N - S) / 2 * coincidence.KM
    hx = max(HALF_KM, 1.5 * x, 1.5 * y * WIDTH / HEIGHT)
    return hx, hx * HEIGHT / WIDTH


def lines_layer(area):
    """Shoreline and area outline on a transparent picture (the same for all passes)."""
    hx, hy = half_size(area)
    with np.load(SHORELINE) as f:
        lon, lat = f["lon"].astype(float), f["lat"].astype(float)
    lon[lon == -32768] = np.nan
    x, y = flat(lon / 100, lat / 100, area.centre)
    far = np.hypot(x, y) > 3 * math.hypot(hx, hy)    # the other side of the globe
    x[far] = np.nan
    fig = Figure(figsize=(WIDTH / 100, HEIGHT / 100), dpi=100)
    canvas = FigureCanvasAgg(fig)
    fig.patch.set_alpha(0)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-hx, hx)
    ax.set_ylim(-hy, hy)
    ax.axis("off")
    ax.plot(x, y, color="#333333", lw=1.4)
    if area.circle:
        a = np.linspace(0, 2 * np.pi, 121)
        x, y = area.circle[2] * np.cos(a), area.circle[2] * np.sin(a)
    else:
        W, E, S, N = area.bbox
        s = np.linspace(0, 1, 50)
        x, y = flat(np.concatenate([W + s * (E - W), E + 0 * s, E - s * (E - W), W + 0 * s]),
                    np.concatenate([S + 0 * s, S + s * (N - S), N + 0 * s, N - s * (N - S)]),
                    area.centre)
    ax.plot(x, y, color="#d00000", lw=3)
    canvas.draw()
    return np.asarray(canvas.buffer_rgba()).astype(np.float32)


def strip_mask(outline, area):
    """Which pixels of the map lie inside the pass. outline: list of parts, each a list of
    rings [(lon, lat), ...]. None if no part can be drawn."""
    hx, hy = half_size(area)
    x = ((np.arange(WIDTH) + 0.5) / WIDTH * 2 - 1) * hx
    y = (1 - (np.arange(HEIGHT) + 0.5) / HEIGHT * 2) * hy
    mask, drawn = np.zeros((HEIGHT, WIDTH), bool), False
    for rings in outline:
        found = coincidence.flat_edges(rings, area.centre, -hy, hy)
        if found is None:
            continue
        edges, swap = found
        part = np.full(mask.shape, swap)
        for x1, y1, x2, y2 in edges:              # count outline crossings to the east
            rows = (y1 > y) != (y2 > y)
            part[rows] ^= x < (x1 + (y[rows] - y1) * (x2 - x1) / (y2 - y1))[:, None]
        mask |= part
        drawn = True
    return mask if drawn else None


def pictures(area, passes):
    """One small map per pass, as text that a browser shows as a picture (data URL).
    None for a pass without an outline in the catalogue."""
    lines, out = lines_layer(area), []
    alpha = lines[..., 3:] / 255
    for p in passes:
        mask = strip_mask(p["outline"], area)
        if mask is None:
            out.append(None)
            continue
        rgb = np.where(mask[..., None], STRIP, np.float32(255))
        rgb = rgb * (1 - alpha) + lines[..., :3] * alpha
        png = io.BytesIO()
        Image.fromarray(rgb.round().astype(np.uint8)).quantize(32).save(png, "PNG")
        out.append("data:image/png;base64," + base64.b64encode(png.getvalue()).decode("ascii"))
    return out
