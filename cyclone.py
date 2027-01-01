"""Path of a cyclone centre in ERA5 sea level pressure and the satellite passes over it, for
the Cyclone tab. Only the search for passes uses the internet (JAXA's catalogue, no data).

Centre = grid point with the lowest pressure of its surroundings (0.25 degree grid, so the
place moves in steps of up to about 25 km). Starting from the centre nearest to the given
place, the path is followed hour by hour, forward and back. In each step the new centre is
the one nearest to where the last movement leads, never farther than MAX_STEP km from the
last one. If there is none, the path ends. It can still go over to another low that is near
enough; long_steps finds the hours where the centre moves suspiciously far.

Input: the files of era5_get.py with pressure (variable msl), all in data/era5.

While ERA5 is still waiting, first_path gives a rough path from the JMA files of jra3q_get.py
(every 6 hours, 1.25 degree grid). It is only for looking: the passes need the ERA5 path.

Passes: AMSR2, AMSR3 and GMI. A pass counts if the centre, at its place at the time of the
pass, lies inside the outline of the pass in the catalogue (for GMI uncertain by about 25 km).
Up to EDGE_S before the first and after the last hour of the path the centre is taken at its
place at that hour, so a path of one single hour can have passes too.
The passes found are kept in data/cyclone_passes, one new file per search. The same path
gets its passes from there, without internet. No file there is ever replaced or deleted.

Graph: draw_pressure shows the pressure in the centre against time, with the largest fall in 24
hours and the limit for an explosive cyclone at that latitude (Sanders and Gyakum, 1980).

Saved cyclones: an accepted path is kept in data/cyclone_archive, one new file each time. The
newest file of a path counts; one with "removed" takes the path off the list. So no file there
is ever replaced or deleted either.
"""

import contextlib
import datetime as dt
import glob
import io
import json
import math
import os

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.dates import AutoDateLocator, DateFormatter
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

import coincidence
import jra3q_get
import pass_preview
import paths
from coincidence import R_EARTH

HOUR = 3600
START_KM = 500      # the first centre is looked for this far from the given place
FAR_KM = 200        # a first centre farther than this from the given place is reported: perhaps another low
MAX_STEP = 200      # longest way of the centre in one hour, on the grid
LONG_STEP = 100     # a longer way in one hour is reported: perhaps another low
JMA_STEP = 750      # the same in the 6 hours between two JMA times
JMA_MISS = 500      # JMA: farther than this from where the last movement leads is another low ...
SLOW_KM = 300       # ... unless it is this close to the last place: the cyclone has slowed down
SAME_KM = 100       # lows closer than this are one centre (the deepest counts)
NEAR_KM = 700       # another centre within this distance is reported ...
NEAR_HPA = 2        # ... if it is this much deeper than the mean 150-250 km around it
LOW_LAT = 20        # nearer to the equator than this the limit for an explosive cyclone is not used
JMA_NEAR = 250      # graph: a JMA centre this close to the ERA5 centre of the same hour is the same low
EDGE_S = 1800       # passes this long before the first or after the last hour of the path count too
AROUND_KM = 500     # a pass: which part of this circle around the centre does it cover?
TURN_S = 600        # GMI near 65 N or S: the ways north and south closer in time than this are one pass
SAVED = os.path.join(paths.HERE, "data", "cyclone_passes")     # the passes found, one file per search
ARCHIVE = os.path.join(paths.HERE, "data", "cyclone_archive")  # the accepted cyclones


class NoPath(Exception):
    """kind: "no_data" (no pressure for this place and hour) or "no_centre"."""

    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def distance(lat, lon, lats, lons):
    """Distance in km from one point to one or many points."""
    a, b = np.radians(lat), np.radians(lats)
    h = (np.sin((b - a) / 2) ** 2
         + np.cos(a) * np.cos(b) * np.sin(np.radians(np.asarray(lons) - lon) / 2) ** 2)
    return 2 * R_EARTH * np.arcsin(np.sqrt(np.minimum(h, 1)))


class Pressure:
    """The pressure files, read one hour at a time. Use with "with". Another quantity of ERA5:
    var is its name in the files, unit the number its values are divided by."""

    def __init__(self, names, var="msl", unit=100):
        import h5py
        self.var, self.unit = var, unit
        self.files, self.hours, self.bad = [], {}, []
        for name in names:
            try:
                f = h5py.File(name, "r")
            except OSError:                       # damaged or still being written
                self.bad.append(name)
                continue
            if not all(k in f for k in (var, "valid_time", "latitude", "longitude")):
                f.close()                         # an ERA5 file without this quantity
                continue
            self.files.append(f)
            grid = f, f["latitude"][:].astype(float), f["longitude"][:].astype(float)
            for i, t in enumerate(f["valid_time"][:]):
                self.hours.setdefault(int(t), []).append((*grid, i))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for f in self.files:
            f.close()

    def field(self, t, lat, lon):
        """lats, lons, hPa (or the other quantity) at the hour t (seconds since 1970) from a
        file that covers the point, or None."""
        for f, lats, lons, i in self.hours.get(t, ()):
            if lats.min() <= lat <= lats.max() and (lon - lons[0]) % 360 <= lons[-1] - lons[0]:
                return lats, lons, f[self.var][i].astype(float) / self.unit
        return None


class JmaPressure:
    """The same for the files anl_surf125.YYYYMMDDHH (or .nc) of JMA (JRA-3Q), every 6 hours."""

    def __init__(self, names):
        self.hours, self.bad, self.kept = {}, [], {}
        for name in names:
            try:
                when = dt.datetime.strptime(os.path.basename(name).removesuffix(".nc"), "anl_surf125.%Y%m%d%H")
            except ValueError:                    # the fine grid, or an unfinished file
                continue
            self.hours[int(when.replace(tzinfo=dt.timezone.utc).timestamp())] = name

    def field(self, t, lat, lon):
        """The part of the globe around the point, or None."""
        if t not in self.hours:
            return None
        if t not in self.kept:
            try:
                self.kept[t] = jra3q_get.read_pressure(self.hours[t])
            except (OSError, ValueError):
                self.bad.append(self.hours[t])
                self.kept[t] = None
        if self.kept[t] is None:
            return None
        lats, lons, p = self.kept[t]
        rows = np.nonzero(abs(lats - lat) <= 25)[0]
        n, step = len(lons), 360 / len(lons)
        cols = round((lon - lons[0]) / step) + np.arange(-int(40 / step), int(40 / step) + 1)
        return lats[rows], lons[0] + cols * step, p[np.ix_(rows, cols % n)]


def centres(lats, lons, p):
    """All centres of one hour, deepest first: [(lat, lon, hPa)]. The outer row of the
    area cannot be judged and is left out."""
    c, low = p[1:-1, 1:-1], np.ones((p.shape[0] - 2, p.shape[1] - 2), bool)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            if i or j:
                q = p[1 + i:p.shape[0] - 1 + i, 1 + j:p.shape[1] - 1 + j]
                low &= (c < q) if (i, j) < (0, 0) else (c <= q)   # of two equal points one counts
    out = []
    for hpa, i, j in sorted((c[i, j], i + 1, j + 1) for i, j in zip(*np.nonzero(low))):
        if not out or distance(lats[i], lons[j], *np.array(out).T[:2]).min() >= SAME_KM:
            out.append((float(lats[i]), float(lons[j]), float(hpa)))
    return out


def other_near(field, found, here):
    """Distance (km), pressure, lat and lon of the nearest other clear centre, or None."""
    lats, lons, p = field
    for km, (lat, lon, hpa) in sorted((distance(*here[:2], c[0], c[1]), c) for c in found if c != here):
        if km > NEAR_KM:
            return None
        d = distance(lat, lon, lats[:, None], lons[None, :])
        if p[(d > 150) & (d < 250)].mean() - hpa >= NEAR_HPA:
            return float(km), hpa, lat, lon
    return None


def _walk(data, first, step, reach=MAX_STEP, miss=math.inf):
    """Follow the centre from the row `first`; step: seconds to the next time, forward or back.
    reach: longest way (km) in one step; miss: farthest from where the last movement leads.
    Returns the new rows and why the path ends: "data", "edge", "faded" or "unsure" (JMA only)."""
    rows, last, move = [], first, (0.0, 0.0)
    while True:
        t = last["t"] + step
        if t not in data.hours:
            return rows, "data"
        field = data.field(t, last["lat"], last["lon"])
        if field is None:
            return rows, "edge"
        found = centres(*field)
        near = [c for c in found if distance(last["lat"], last["lon"], c[0], c[1]) <= reach]
        if not near:
            lats, lons, _ = field
            km = 111 * min(last["lat"] - lats.min(), lats.max() - last["lat"])
            side = (last["lon"] - lons[0]) % 360
            km = min(km, 111 * math.cos(math.radians(last["lat"])) * min(side, lons[-1] - lons[0] - side))
            return rows, "edge" if km < reach else "faded"
        goal = last["lat"] + move[0], last["lon"] + move[1]
        here = min(near, key=lambda c: distance(*goal, c[0], c[1]))
        if rows and distance(*goal, here[0], here[1]) > miss:
            here = min(near, key=lambda c: distance(last["lat"], last["lon"], c[0], c[1]))
            if distance(last["lat"], last["lon"], here[0], here[1]) > SLOW_KM:
                return rows, "unsure"
        move = here[0] - last["lat"], (here[1] - last["lon"] + 180) % 360 - 180
        last = {"t": t, "lat": here[0], "lon": here[1], "hpa": here[2],
                "near": other_near(field, found, here)}
        rows.append(last)


def follow(names, lat, lon, when):
    """Path of the centre nearest to lat, lon at the hour nearest to `when` (UTC).
    Returns {"rows": in order of time, "start": index of the first centre, "km": its distance
    from the given place, "begin", "end": why the path ends there, "bad": unreadable files}."""
    with Pressure(names) as data:
        return _path(data, lat, lon, when, HOUR)


def first_path(names, lat, lon, when):
    """The same from the JMA files, every 6 hours. ImportError if eccodes is missing."""
    return _path(JmaPressure(names), lat, lon, when, 6 * HOUR, JMA_STEP, JMA_MISS)


def _path(data, lat, lon, when, step, *limits):
    t = round(when.replace(tzinfo=dt.timezone.utc).timestamp() / step) * step
    field = data.field(t, lat, lon)
    if field is None:
        raise NoPath("no_data")
    found = centres(*field)
    km, here = min(((float(distance(lat, lon, c[0], c[1])), c) for c in found),
                   default=(math.inf, None))
    if km > START_KM:
        raise NoPath("no_centre")
    first = {"t": t, "lat": here[0], "lon": here[1], "hpa": here[2],
             "near": other_near(field, found, here)}
    before, begin = _walk(data, first, -step, *limits)
    after, end = _walk(data, first, step, *limits)
    return {"rows": before[::-1] + [first] + after, "start": len(before), "km": km,
            "begin": begin, "end": end, "bad": data.bad}


def long_steps(rows):
    """Where the centre moves more than LONG_STEP km in one hour: [(begin, end, longest way in km)],
    hours in a row joined. Only steps of one hour count, so the JMA path has none."""
    out = []
    for a, b in zip(rows, rows[1:]):
        km = float(distance(a["lat"], a["lon"], b["lat"], b["lon"]))
        if b["t"] - a["t"] != HOUR or km <= LONG_STEP:
            continue
        if out and out[-1][1] == a["t"]:
            out[-1] = out[-1][0], b["t"], max(out[-1][2], km)
        else:
            out.append((a["t"], b["t"], km))
    return out


def utc(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc)


def at(path, t):
    """The centre at the time t (s), between the hours of the path: {"lat", "lon", "hpa", "other"}.
    other: (lat, lon, hPa) of the second centre, or None."""
    rows = path["rows"]
    ts = [r["t"] for r in rows]
    lons = np.degrees(np.unwrap(np.radians([r["lon"] for r in rows])))
    lon = float(np.interp(t, ts, lons))
    k = min(max(int(np.searchsorted(ts, t, "right")) - 1, 0), len(rows) - 1)
    a, b = rows[k]["near"], rows[min(k + 1, len(rows) - 1)]["near"]
    w = min(max((t - ts[k]) / HOUR, 0), 1)
    if a and b and distance(*a[2:], *b[2:]) <= MAX_STEP:         # the same second centre in both hours
        turn = (b[3] - a[3] + 180) % 360 - 180
        other = a[2] + w * (b[2] - a[2]), a[3] + w * turn, a[1] + w * (b[1] - a[1])
    else:
        c = b if w > 0.5 else a
        other = (c[2], c[3], c[1]) if c else None
    return {"lat": float(np.interp(t, ts, [r["lat"] for r in rows])), "lon": (lon + 180) % 360 - 180,
            "hpa": float(np.interp(t, ts, [r["hpa"] for r in rows])), "other": other}


def _boxes(rows):
    """Box(es) around the path and AROUND_KM on each side; two if it crosses the 180 meridian."""
    lat = np.array([r["lat"] for r in rows])
    lon = np.degrees(np.unwrap(np.radians([r["lon"] for r in rows])))
    d = AROUND_KM / coincidence.KM
    south, north = max(lat.min() - d, -90), min(lat.max() + d, 90)
    d /= max(math.cos(math.radians(max(abs(south), abs(north)))), 0.01)
    west, east = lon.min() - d, lon.max() + d
    if east - west >= 360:
        parts = [(-180, 180)]
    else:
        west, east = (west + 180) % 360 - 180, (west + 180) % 360 - 180 + east - west
        parts = [(west, east)] if east <= 180 else [(west, 180), (-180, east - 360)]
    return [coincidence.Area(box=(float(w), float(e), float(south), float(north))) for w, e in parts]


def _covered(outline, grid):
    """For each test point: is it inside one of the parts of the outline? None: no usable outline."""
    flags = [f for f in (coincidence.inside_flags(rings, grid) for rings in outline) if f]
    return [any(f) for f in zip(*flags)] if flags else None


class Cancelled(Exception):
    """The search was cancelled."""


def find_passes(path, stopped=lambda: False):
    """Passes of AMSR2, AMSR3 and GMI over the moving centre, in time order, and the number of
    files without a usable outline. Stops (SystemExit) if JAXA's catalogue fails.
    stopped: asked before each request to the catalogue; if it says True, Cancelled is raised."""
    import gmi_search                             # slow to start: only loaded for the search
    rows = path["rows"]
    ts = np.array([r["t"] for r in rows], float)
    lats, hpas = np.array([r["lat"] for r in rows]), np.array([r["hpa"] for r in rows])
    lons = np.degrees(np.unwrap(np.radians([r["lon"] for r in rows])))
    first, last = utc(rows[0]["t"] - EDGE_S), utc(rows[-1]["t"] + EDGE_S)
    out, unknown = [], 0

    def meet(clock):
        """Time (s) at which the satellite reaches the latitude of the moving centre.
        clock: latitude -> time of the pass there. None: more than EDGE_S outside the path."""
        lat = lats[len(lats) // 2]
        for _ in range(5):                        # the satellite is far faster than the centre
            t = clock(lat).timestamp()
            lat = float(np.interp(t, ts, lats))
        return t if ts[0] - EDGE_S <= t <= ts[-1] + EDGE_S else None

    def place(t):
        lon = float(np.interp(t, ts, lons))
        return (lon + 180) % 360 - 180, float(np.interp(t, ts, lats))

    def add(inst, t, p, outline, full):
        """Keep the pass p (id, dir, url, begin, end as for the Download tab) if the centre is
        inside. False: not kept; None: no usable outline."""
        centre = place(t)
        inside = _covered(outline, (centre, [(0.0, 0.0)]))
        if not inside or not inside[0]:
            return inside and False
        area = _around(*centre)
        flags = _covered(outline, coincidence.make_grid(area))
        out.append({**p, "t": utc(t), "inst": inst, "outline": outline,
                    "lat": centre[1], "lon": centre[0], "hpa": float(np.interp(t, ts, hpas)),
                    "cover": sum(flags) / len(flags), "full": full, "area": area})
        return True

    def go_on():
        if stopped():
            raise Cancelled

    boxes = _boxes(rows)
    with contextlib.redirect_stdout(io.StringIO()):
        for inst, dataset in (("AMSR2", coincidence.AMSR2_ID["L1B"]),
                              ("AMSR3", coincidence.AMSR3_ID["L1B"])):
            feats = []
            for b in boxes:
                feats += coincidence.search(dataset, b.bbox, first, last, inst, coincidence.SEARCH_MARGIN, go_on)
            for p in coincidence.to_passes(feats, inst, float(lats.mean())):
                t = meet(lambda lat: coincidence.overpass_time(p["begin"], p["end"], p["dir"], lat,
                                                               coincidence.INCLINATION[inst]))
                if t is not None and add(inst, t, p, p["outline"], p["full"]) is None:
                    unknown += 1

        files, skipped = {}, [0]
        for b in boxes:
            found, n = gmi_search.jaxa_files(b, first.date(), last.date(), go_on)
            files.update({f[2]: f for f in found})
            skipped.append(n)
        unknown += max(skipped)                   # across the 180 meridian both boxes give the same files
    for begin, end, name, _, _, rings in files.values():
        if not rings:
            unknown += 1
            continue
        full = gmi_search.ORBIT_MIN[0] <= (end - begin).total_seconds() / 60 <= gmi_search.ORBIT_MIN[1]
        t = {up: meet(lambda lat: gmi_search.gmi_time(begin, end, lat, up)) for up in (True, False)}
        turn = None not in t.values() and t[False] - t[True] < TURN_S
        for up in (True, False):
            if t[up] is None:
                continue
            here = coincidence.Area(circle=(*place(t[up]), 1))
            outline = [[r] for way in ((True, False) if turn else (up,))
                       for r in gmi_search.half_near(rings, here, way)]
            p = {"id": os.path.splitext(name)[0], "url": name, "dir": "A" if up else "D",
                 "begin": begin, "end": end}
            if add("GMI", t[up], p, outline, full):
                break                             # one orbit passes the centre once
    return sorted(out, key=lambda p: p["t"]), unknown


# ─── passes kept on the disk ──────────────────────────────────────────────────
def _around(lon, lat):
    """The circle around the centre at the time of a pass."""
    return coincidence.Area(circle=(lon, max(-85, min(85, lat)), AROUND_KM))


def _path_id(path):
    """What the passes depend on: the hours, places and pressures of the path, and the settings."""
    return {"path": [[int(r["t"])] + [round(float(r[k]), 3) for k in ("lat", "lon", "hpa")] for r in path["rows"]],
            "around_km": AROUND_KM, "edge_s": EDGE_S}


def _saved_stem(path, folder=None, kind="passes"):
    first, last = utc(path["rows"][0]["t"]), utc(path["rows"][-1]["t"])
    return os.path.join(folder or SAVED, f"{kind}_{first:%Y%m%d%H}_{last:%Y%m%d%H}")


def _write_new(stem, data):
    """Write data to a new file (_2, _3 ... if the name exists). Returns its path."""
    text = json.dumps(data, ensure_ascii=False)
    os.makedirs(os.path.dirname(stem), exist_ok=True)
    n = 1
    while True:
        out = f"{stem}_{n}.json" if n > 1 else f"{stem}.json"
        try:
            with open(out, "x", encoding="utf-8") as f:        # "x": never replaces a file
                f.write(text)
            return out
        except FileExistsError:
            n += 1


def save_passes(path, passes, unknown):
    """Write the result of find_passes to a new file (_2, _3 ... if the name exists). Returns its path."""
    times = ("t", "begin", "end")
    data = {**_path_id(path), "searched": dt.datetime.now(dt.timezone.utc).isoformat(), "unknown": int(unknown),
            "passes": [{k: v.isoformat() if k in times else v for k, v in p.items() if k != "area"}
                       for p in passes]}
    return _write_new(_saved_stem(path), data)


def load_passes(path):
    """The newest saved search for exactly this path: (passes, unknown, time of the search), or None.
    Files that are damaged or belong to another path are passed over."""
    want, best = _path_id(path), None
    for name in glob.glob(glob.escape(_saved_stem(path)) + "*.json"):
        try:
            with open(name, encoding="utf-8") as f:
                d = json.load(f)
            if any(d[k] != v for k, v in want.items()):
                continue
            when = dt.datetime.fromisoformat(d["searched"])
            if best and when <= best[2]:
                continue
            passes = [{**p, **{k: dt.datetime.fromisoformat(p[k]) for k in ("t", "begin", "end")},
                       "area": _around(p["lon"], p["lat"])} for p in d["passes"]]
            best = passes, int(d["unknown"]), when
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return best


# ─── saved cyclones ───────────────────────────────────────────────────────────
def archive_files():
    """The files the list of saved cyclones is made from."""
    return sorted(glob.glob(os.path.join(glob.escape(ARCHIVE), "cyclone_*.json"))
                  + glob.glob(os.path.join(glob.escape(SAVED), "passes_*.json")))


def _key(path):
    return json.dumps(_path_id(path)["path"])


def _entry(rows, **more):
    return {"rows": rows, "low": min(rows, key=lambda r: r["hpa"]), "name": "", "given": None, "path": None, **more}


def saved_cyclones():
    """The saved cyclones in order of time: {"rows", "low": row with the lowest pressure, "name",
    "given": (lat, lon, time) or None, "path"}. Cyclones that only have a saved list of passes
    (searched before there was an archive) are there too, with "path" None. Damaged files are passed over."""
    newest, old = {}, {}
    for name in archive_files():
        try:
            with open(name, encoding="utf-8") as f:
                d = json.load(f)
            if os.path.dirname(name) == SAVED:
                rows = [dict(zip(("t", "lat", "lon", "hpa"), r)) for r in d["path"]]
                old[_key({"rows": rows})] = _entry(rows)
                continue
            path, when = d["path"], dt.datetime.fromisoformat(d["saved"])
            key = _key(path)
            if key in newest and when <= newest[key][0]:
                continue
            given = (*d["given"][:2], dt.datetime.fromisoformat(d["given"][2])) if d["given"] else None
            whole = {k: path[k] for k in ("rows", "start", "km", "begin", "end")} if path.get("begin") else None
            newest[key] = when, None if d["removed"] else _entry(
                path["rows"], name=str(d["name"]), given=given, path=whole and {**whole, "bad": []})
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            continue
    found = [e for _, e in newest.values() if e] + [e for k, e in old.items() if k not in newest]
    return sorted(found, key=lambda e: (e["rows"][0]["t"], e["rows"][-1]["t"]))


def _archive(path, name, given, removed):
    return _write_new(_saved_stem(path, ARCHIVE, "cyclone"), {
        "saved": dt.datetime.now(dt.timezone.utc).isoformat(), "removed": removed, "name": name,
        "given": given and [float(given[0]), float(given[1]), given[2].isoformat()],
        "path": {k: v for k, v in path.items() if k != "bad"}})


def save_cyclone(path, name, given):
    """Put an accepted path on the list. Nothing is written if it is there already and has no new name."""
    key = _key(path)
    for e in saved_cyclones():
        if e["path"] and _key(e) == key and name in ("", e["name"]):
            return None
    return _archive(path, name, given, False)


def remove_cyclone(entry):
    """Take a cyclone off the list: a new file says so. All data stay."""
    return _archive(entry["path"] or {"rows": entry["rows"]}, entry["name"], entry["given"], True)


def saved_path(entry, names):
    """The path of a saved cyclone. If only its hours and places were kept, it is followed again in the
    ERA5 files; if that does not give the same path, the kept hours are used, without second centres."""
    if entry["path"]:
        return entry["path"]
    rows = entry["rows"]
    for r in (entry["low"], rows[len(rows) // 2], rows[0]):
        try:
            path = follow(names, r["lat"], r["lon"], utc(r["t"]))
        except (NoPath, OSError, KeyError, ValueError):
            continue
        if _key(path) == _key(entry):
            return path
    return {"rows": [{**r, "near": None} for r in rows], "start": rows.index(entry["low"]), "km": 0.0,
            "begin": "kept", "end": "kept", "bad": []}


def largest_fall(rows):
    """The largest fall of the pressure in 24 hours on the path: {"a", "b": first and last row, "hpa",
    "lat": mean latitude of these hours (without sign), "limit": fall of an explosive cyclone there
    (24 hPa x sin(lat) / sin(60)), "ratio": fall / limit}. Below LOW_LAT degrees the limit goes to
    zero and has no meaning: "limit" and "ratio" are None. None if the path is shorter than 24 hours."""
    by_time = {r["t"]: r for r in rows}
    pairs = [(r, by_time[r["t"] + 24 * HOUR]) for r in rows if r["t"] + 24 * HOUR in by_time]
    if not pairs:
        return None
    a, b = max(pairs, key=lambda p: p[0]["hpa"] - p[1]["hpa"])
    lat = abs(float(np.mean([r["lat"] for r in rows if a["t"] <= r["t"] <= b["t"]])))
    fall = float(a["hpa"] - b["hpa"])
    limit = 24 * math.sin(math.radians(lat)) / math.sin(math.radians(60)) if lat >= LOW_LAT else None
    return {"a": a, "b": b, "hpa": fall, "lat": lat, "limit": limit, "ratio": fall / limit if limit else None}


def jma_points(rows, names):
    """JMA pressure of the same low at the hours of the path, every 6 hours: [(t, hPa)]. The centre nearest
    to the ERA5 centre counts, if it is within JMA_NEAR km. ImportError if eccodes is missing."""
    data, out = JmaPressure(names), []
    for r in rows:
        field = data.field(r["t"], r["lat"], r["lon"])
        if field is None:
            continue
        km, hpa = min(((float(distance(r["lat"], r["lon"], c[0], c[1])), c[2]) for c in centres(*field)),
                      default=(math.inf, None))
        if km <= JMA_NEAR:
            out.append((r["t"], hpa))
    return out


def draw_pressure(path, jma, T):
    """Graph of the pressure in the centre against time (UTC). jma: from jma_points; T: the texts."""
    rows, fall = path["rows"], largest_fall(path["rows"])
    times, hpa = [utc(r["t"]) for r in rows], [r["hpa"] for r in rows]
    fig = Figure(figsize=(9, 5.2), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    ax.plot(times, hpa, "-o", color="#C2185B", lw=1.8, ms=3, zorder=3, label=T["cg_era5"])
    if jma:
        ax.plot([utc(t) for t, _ in jma], [p for _, p in jma], "D", ms=7, mfc="none", mec="#1565C0",
                mew=1.6, zorder=4, label=T["cg_jma"])
    low = int(np.argmin(hpa))
    ax.plot(times[low], hpa[low], "s", ms=11, mfc="none", mec="black", mew=1.6, zorder=5,
            label=T["cg_lowest"](hpa[low], f"{times[low]:%d.%m %H:%M}"))
    if fall and fall["hpa"] > 0:
        a, b = fall["a"], fall["b"]
        ends = utc(a["t"]), utc(b["t"])
        ax.axvspan(*ends, color="#FF8F00", alpha=0.13, lw=0, zorder=0, label=T["cg_window"](fall["hpa"]))
        if fall["limit"] is not None:
            ax.plot(ends, [a["hpa"], a["hpa"] - fall["limit"]], "--", color="0.35", lw=1.6, zorder=2,
                    label=T["cg_limit"](fall["limit"], fall["lat"]))
        ax.plot(ends, [a["hpa"], b["hpa"]], "o", ms=8, mfc="#FF8F00", mec="black", zorder=5)
    ax.margins(x=0.02, y=0.07)
    places = AutoDateLocator(minticks=4, maxticks=9, tz=dt.timezone.utc)
    ax.xaxis.set_major_locator(places)
    ax.xaxis.set_major_formatter(DateFormatter("%d.%m\n%H:%M", tz=dt.timezone.utc))
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.yaxis.set_major_formatter("{x:.0f}")
    ax.grid(color="0.88", lw=0.7)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlabel(T["cg_time"](f"{times[0]:%Y}"))
    ax.set_ylabel(T["cg_axis"])
    fig.legend(loc="outside lower center", ncols=2, fontsize=9, frameon=False)
    return fig


def base_map(ax, mid, middle, half, label=None):
    """Degree lines and shoreline on a flat map around the place mid (lon, lat). The map shows
    `half` km on each side of the point `middle` (x, y in km). The shoreline is the last line drawn."""
    x0, y0 = middle
    ax.set(xlim=(x0 - half, x0 + half), ylim=(y0 - half, y0 + half), aspect="equal", xticks=[], yticks=[])
    # degree lines with their numbers at the lower and left side
    for d in range(-85, 86, 5):
        gx, gy = pass_preview.flat(np.linspace(mid[0] - 80, mid[0] + 80, 321), np.full(321, float(d)), mid)
        ax.plot(gx, gy, color="0.85", lw=0.7, zorder=1)
        k = np.argmin(abs(gx - (x0 - half)))
        if abs(gy[k] - y0) < half:
            ax.annotate(f"{abs(d)}°{'N' if d > 0 else 'S' if d else ''}", (0, gy[k]), (-4, 0), ha="right",
                        va="center", xycoords=("axes fraction", "data"), textcoords="offset points")
    for d in range(int(mid[0] // 10) * 10 - 80, int(mid[0] // 10) * 10 + 90, 10):
        gx, gy = pass_preview.flat(np.full(341, float(d)), np.linspace(-85, 85, 341), mid)
        ax.plot(gx, gy, color="0.85", lw=0.7, zorder=1)
        k, e = np.argmin(abs(gy - (y0 - half))), (d + 180) % 360 - 180
        if abs(gx[k] - x0) < half:
            ax.annotate(f"{abs(e)}°{'E' if 0 < e else 'W' if -180 < e < 0 else ''}", (gx[k], 0), (0, -4),
                        ha="center", va="top", xycoords=("data", "axes fraction"), textcoords="offset points")
    with np.load(pass_preview.SHORELINE) as f:
        slon, slat = f["lon"].astype(float), f["lat"].astype(float)
    slon[slon == -32768] = np.nan
    sx, sy = pass_preview.flat(slon / 100, slat / 100, mid)
    sx[np.hypot(sx, sy) > 4 * half + 500] = np.nan               # the other side of the globe
    ax.plot(sx, sy, color="#333333", lw=0.9, zorder=2, label=label)


def draw_path(path, T, dots="cy_hourly"):
    """Map of the path with the shoreline. T: the texts; dots: the text for the centres. Returns the figure."""
    rows = path["rows"]
    lat, lon = np.array([r["lat"] for r in rows]), np.array([r["lon"] for r in rows])
    lon = np.degrees(np.unwrap(np.radians(lon)))                  # across the 180 meridian
    mid = float((lon.min() + lon.max()) / 2), float((lat.min() + lat.max()) / 2)
    x, y = pass_preview.flat(lon, lat, mid)
    half = max(np.ptp(x), np.ptp(y)) / 2 + 400
    x0, y0 = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2

    fig = Figure(figsize=(9, 8.2), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    base_map(ax, mid, (x0, y0), half, T["cy_shore"])

    ax.plot(x, y, "-", color="#C2185B", lw=1.6, zorder=3)
    ax.plot(x, y, "o", color="#C2185B", ms=3.5, zorder=3, label=T[dots])
    s = path["start"]
    ax.plot(x[s], y[s], "*", ms=17, mfc="#FF8F00", mec="black", zorder=5, label=T["cy_start"])
    low = int(np.argmin([r["hpa"] for r in rows]))
    ax.plot(x[low], y[low], "s", ms=11, mfc="none", mec="black", mew=1.6, zorder=5, label=T["cy_lowest"])
    marks = [0, len(rows) - 1] + [k for k, r in enumerate(rows) if utc(r["t"]).hour % 6 == 0]
    placed = []                                                   # labels only where there is room
    for k in marks:
        if any(math.hypot(x[k] - a, y[k] - b) < half / 7 for a, b in placed):
            continue
        placed.append((x[k], y[k]))
        ax.plot(x[k], y[k], "o", ms=7, mfc="white", mec="#C2185B", mew=1.6, zorder=4)
        ax.annotate(f"{utc(rows[k]['t']):%d.%m %H:%M}\n{rows[k]['hpa']:.0f} {T['cy_hpa']}", (x[k], y[k]),
                    (12, 0), textcoords="offset points", va="center", fontsize=9, zorder=6,
                    bbox=dict(fc="white", ec="none", alpha=0.75, pad=1))
    ax.legend(loc="upper left", fontsize=9)
    return fig
