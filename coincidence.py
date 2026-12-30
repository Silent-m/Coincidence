#!/usr/bin/env python3
"""
coincidence.py - dates on which AMSR2 (GCOM-W) and AMSR3 (GOSAT-GW)
observed the same area close in time.

The JAXA G-Portal catalogue is searched (no account needed for searching) for
L1B half-orbit granules of both sensors that touch the area.  Granules are
paired by pass direction, the overpass time of each is estimated, and every
pair is written to a CSV file with its time gap.

The area is a point (--lat --lon, a small box of +-half-box around it), a box
(--box W E S N) or a circle (--circle LON LAT RADIUS_KM).  With --min-cover a
pass is kept only if at least that part of the area (%) lies inside the outline
of the pass given by the catalogue (rough; the exact coverage is known only
from the data).

Usage (PowerShell):
    python coincidence.py --lat 41.3 --lon 53.6                # 2025-08-11 .. today, 0-10 min
    python coincidence.py --lat 41.3 --lon 53.6 --min-gap 5 --max-gap 20
    python coincidence.py --lat 41.3 --lon 53.6 --start 2026-01-01 --end 2026-03-31
    python coincidence.py --box 52.3 55.2 40.2 42.7 --min-cover 90 --start 2025-09-01 --end 2025-10-31
    python coincidence.py --circle 53.6 41.3 60 --min-cover 100
    python coincidence.py --lat 41.3 --lon 53.6 --probe        # show raw catalogue records

Only the Python standard library is used.

Overpass time is ESTIMATED from the granule start/end times and the latitude
of the point (accuracy about 1-2 min).  The exact time is the Scan Time
stored in the downloaded files.
"""
import argparse
import csv
import gzip
import http.client
import io
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime, timedelta, timezone

import paths

BASE = "https://csw.gportal.jaxa.jp"                # G-Portal catalogue (since Oct 2026)
AMSR2_ID = {"L1B": "11001001", "L1R": "11001002"}   # G-Portal dataset IDs
AMSR3_ID = {"L1B": "31001001", "L1R": "31001002"}
INCLINATION = {"AMSR2": 98.19, "AMSR3": 98.06}      # orbit inclination, deg
HALF_ORBIT_MIN = (45.0, 56.0)   # a full half-orbit scene lasts ~49-51 min
PAIR_WINDOW_MIN = 100.0         # same-direction passes farther apart are not a pair
SEARCH_MARGIN = timedelta(hours=3)   # asked before and after the period: a pass just after
                                # midnight belongs to a file that began the day before
RECEIVED = 0                    # bytes received from the catalogue in this run
KM = 111.32                     # km per degree of latitude
R_EARTH = 6371.0                # km
MAX_REPLY = 50_000_000          # largest catalogue reply accepted, bytes (after unpacking)
MAX_PAGES = 100                 # most pages of 100 records asked for one month
GRID_POINTS = 900               # about this many test points over the area for coverage


# ----------------------------------------------------------------- HTTP

class _SameHost(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to https on the catalogue's own host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = urllib.parse.urlsplit(newurl)
        if new.scheme != "https" or new.hostname != urllib.parse.urlsplit(BASE).hostname:
            sys.exit(f"G-Portal catalogue: redirect to another address refused\n  {newurl[:300]}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_SameHost)


NO_BOX = "this circle crosses the 180 meridian or a pole: choose a smaller radius or another centre"


def get_json(path, params=None, tries=4, check=lambda: None):
    """check: called before each request; it can stop the search by raising an exception."""
    global RECEIVED
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "coincidence/1.0",
                                               "Accept-Encoding": "gzip"})   # less traffic
    for attempt in range(1, tries + 1):
        check()
        try:
            with _opener.open(req, timeout=120) as resp:
                raw = resp.read(MAX_REPLY + 1)
                RECEIVED += len(raw)
                if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(MAX_REPLY + 1)
                if len(raw) > MAX_REPLY:
                    sys.exit(f"G-Portal catalogue: reply larger than {MAX_REPLY / 1e6:g} MB\n  {url}")
                return json.loads(raw.decode("utf-8"))
        except (OSError, http.client.HTTPException, ValueError,
                EOFError, zlib.error) as exc:      # network, broken reply, bad JSON
            if attempt == tries:
                sys.exit(f"G-Portal request failed: {exc}\n  {url}")
            time.sleep(5 * attempt)


# ---------------------------------------------------------------- area

class Area:
    """Box (W, E, S, N in degrees) or circle (centre lon, lat in degrees, radius in km)."""

    def __init__(self, box=None, circle=None):
        if circle is not None:
            lon, lat, r = map(float, circle)
            if not (-180 <= lon <= 180 and -85 <= lat <= 85 and 0 < r <= 2000):
                raise ValueError("circle: lon -180..180, lat -85..85, radius 1-2000 km")
            self.circle = (lon, lat, r)
            dlat = math.degrees(r / R_EARTH)
            if abs(lat) + dlat < 90:             # the exact edges of the circle on the sphere
                dlon = math.degrees(math.asin(math.sin(r / R_EARTH) / math.cos(math.radians(lat))))
            else:                                # over a pole: no exact edges, only for the small maps
                dlon = r / (KM * math.cos(math.radians(lat)))
            self.bbox = (lon - dlon, lon + dlon, lat - dlat, lat + dlat)
            self.centre = (lon, lat)
        else:
            W, E, S, N = map(float, box)
            if not (-180 <= W < E <= 180 and -90 <= S < N <= 90):
                raise ValueError("box: West < East, South < North")
            self.circle = None
            self.bbox = (W, E, S, N)
            self.centre = ((W + E) / 2, (S + N) / 2)

    def one_box(self):
        """True if the catalogues can be asked with one box: not across the 180 meridian or a pole."""
        W, E, S, N = self.bbox
        return self.circle is None or (-180 <= W and E <= 180 and -90 < S and N < 90)

    def contains(self, lon, lat):
        """True if one point (degrees) lies in the area."""
        if self.circle is None:
            W, E, S, N = self.bbox
            return W <= lon <= E and S <= lat <= N
        x, y = project(lon, lat, self.centre)
        return math.hypot(x, y) <= self.circle[2]

    def text(self):
        if self.circle is None:
            return "box W %g E %g S %g N %g" % self.bbox
        lon, lat, r = self.circle
        return "circle centre %g %s %g %s, radius %g km" % (
            abs(lon), "E" if lon >= 0 else "W", abs(lat), "N" if lat >= 0 else "S", r)


def unit(lon, lat):
    """Point on the unit sphere."""
    p, l = math.radians(lat), math.radians(lon)
    return math.cos(p) * math.cos(l), math.cos(p) * math.sin(l), math.sin(p)


def frame(centre):
    """Centre, east and north directions of a flat map centred on the area."""
    l0, p0 = math.radians(centre[0]), math.radians(centre[1])
    return (unit(*centre), (-math.sin(l0), math.cos(l0), 0.0),
            (-math.sin(p0) * math.cos(l0), -math.sin(p0) * math.sin(l0), math.cos(p0)))


def project_unit(v, fr):
    """Position in km on a flat map centred on the area (azimuthal equidistant: true
    distance and direction from the centre). Works across the date line and near the
    poles. None for the point opposite the centre."""
    c, e, n = fr
    d = math.acos(max(-1.0, min(1.0, v[0] * c[0] + v[1] * c[1] + v[2] * c[2])))
    if d < 1e-12:
        return 0.0, 0.0
    if math.pi - d < 1e-6:
        return None
    k = R_EARTH * d / math.sin(d)
    return (k * (v[0] * e[0] + v[1] * e[1] + v[2] * e[2]),
            k * (v[0] * n[0] + v[1] * n[1] + v[2] * n[2]))


def project(lon, lat, centre):
    return project_unit(unit(lon, lat), frame(centre))


def make_grid(area):
    """Test points over the area for the coverage: (centre, [(x, y) km, ...])."""
    W, E, S, N = area.bbox
    lat_c = area.centre[1]
    w = (E - W) * KM * math.cos(math.radians(lat_c))
    h = (N - S) * KM
    step = math.sqrt(w * h / GRID_POINTS)
    nx, ny = max(1, round(w / step)), max(1, round(h / step))
    pts = []
    for j in range(ny):
        lat = S + (j + 0.5) * (N - S) / ny
        for i in range(nx):
            lon = W + (i + 0.5) * (E - W) / nx
            if area.contains(lon, lat):
                pts.append(project(lon, lat, area.centre))
    return area.centre, pts


def outline_rings(feature):
    """Outline of a granule from the catalogue record: list of rings [(lon, lat), ...],
    or None if the record has no usable outline (GeoJSON Polygon or MultiPolygon)."""
    g = feature.get("geometry") if isinstance(feature, dict) else None
    if not isinstance(g, dict):
        return None
    coords = g.get("coordinates")
    polys = {"Polygon": [coords], "MultiPolygon": coords}.get(g.get("type"))
    rings = []
    try:
        for poly in polys:
            for ring in poly:
                pts = [(float(v[0]), float(v[1])) for v in ring]
                if len(pts) < 3 or any(not (-360 <= x <= 360 and -90 <= y <= 90)
                                       for x, y in pts):
                    return None
                rings.append(pts)
    except (TypeError, ValueError, IndexError):
        return None
    return rings or None


SEGMENT_KM = 200    # outline edges are cut into pieces of at most this length on the flat map


def _edge(va, pa, vb, pb, fr, out, depth=0):
    """Projected points of the edge va -> vb (a great circle), vb not included. The edge is
    cut in halves until each piece is short on the flat map: far from the area the map
    stretches, and one long straight line there could cut across the area."""
    if pa is None or pb is None:
        raise ValueError("outline passes through the point opposite the area")
    if depth >= 14 or (pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2 <= SEGMENT_KM ** 2:
        out.append(pa)
        return
    m = [a + b for a, b in zip(va, vb)]
    r = math.sqrt(sum(x * x for x in m))
    if r < 1e-9:                                # opposite points: no defined edge
        raise ValueError("outline edge between opposite points")
    m = [x / r for x in m]
    pm = project_unit(m, fr)
    _edge(va, pa, m, pm, fr, out, depth + 1)
    _edge(m, pm, vb, pb, fr, out, depth + 1)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _arcs_cross(a1, a2, b1, b2):
    """Do the great-circle arcs a1-a2 and b1-b2 cross?"""
    n1, n2 = _cross(a1, a2), _cross(b1, b2)
    m = _cross(n1, n2)
    r = math.sqrt(_dot(m, m))
    if r < 1e-12:
        return False
    for s in (1, -1):
        x = (s * m[0] / r, s * m[1] / r, s * m[2] / r)
        if (_dot(_cross(a1, x), n1) >= 0 and _dot(_cross(x, a2), n1) >= 0
                and _dot(_cross(b1, x), n2) >= 0 and _dot(_cross(x, b2), n2) >= 0):
            return True
    return False


def _inside_on_sphere(p, vrings):
    """Is point p inside the outline? Counted on the globe: crossings of the arc from p to a
    reference point that lies far from the whole outline (taken as outside)."""
    dense = []
    for ring in vrings:
        for a, b in zip(ring, ring[1:] + ring[:1]):
            k = max(1, int(math.degrees(math.acos(max(-1.0, min(1.0, _dot(a, b)))))))
            for i in range(k):
                v = [a[j] * (k - i) + b[j] * i for j in range(3)]
                r = math.sqrt(_dot(v, v)) or 1.0
                dense.append((v[0] / r, v[1] / r, v[2] / r))
    cands = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)
             if (x, y, z) != (0, 0, 0)]
    cands = [tuple(c / math.sqrt(_dot((x, y, z), (x, y, z))) for c in (x, y, z))
             for x, y, z in cands]
    cands = [c for c in cands if _dot(c, p) > -0.99]          # arc p -> c must be defined
    ref = min(cands, key=lambda c: max(_dot(c, d) for d in dense))
    n = sum(_arcs_cross(p, ref, a, b)
            for ring in vrings for a, b in zip(ring, ring[1:] + ring[:1]))
    return n % 2 == 1


def flat_edges(rings, centre, ylo, yhi):
    """Outline (rings [(lon, lat), ...]) on the flat map around centre: (edges between the
    heights ylo and yhi in km, swap). A point is inside if an odd number of edges lies to the
    east of it; swap: inside and outside are exchanged. None if there is no usable outline.
    Edges are taken as great circles."""
    if not rings:
        return None
    fr = frame(centre)
    edges = []
    vrings = [[unit(x, y) for x, y in ring] for ring in rings]
    try:
        for vs in vrings:
            ps = [project_unit(v, fr) for v in vs]
            xy = []
            for k in range(len(vs)):
                _edge(vs[k], ps[k], vs[(k + 1) % len(vs)], ps[(k + 1) % len(vs)], fr, xy)
            for (x1, y1), (x2, y2) in zip(xy, xy[1:] + xy[:1]):
                if min(y1, y2) <= yhi and max(y1, y2) >= ylo and y1 != y2:
                    edges.append((x1, y1, x2, y2))
    except ValueError:
        return None
    # On the flat map the point opposite the area is the whole outer rim. If the outline
    # contains that point (possible for areas near the poles), inside and outside swap.
    opp = tuple(-c for c in fr[0])
    swap = (any(_dot(v, opp) > 0.866 for vs in vrings for v in vs)
            and _inside_on_sphere(opp, vrings))
    return edges, swap


def inside_flags(rings, grid):
    """For each test point of the grid (from make_grid): is it inside the outline (rings
    [(lon, lat), ...])? None if there is no usable outline."""
    centre, pts = grid
    found = pts and flat_edges(rings, centre, min(y for _, y in pts), max(y for _, y in pts))
    if not found:
        return None
    edges, swap = found
    flags = []
    for x, y in pts:                            # count outline crossings to the east
        inside = swap
        for x1, y1, x2, y2 in edges:
            if (y1 > y) != (y2 > y) and x1 + (y - y1) * (x2 - x1) / (y2 - y1) > x:
                inside = not inside
        flags.append(inside)
    return flags


def outline_cover(feature, grid):
    """Part of the area (0..1) inside the granule outline, or None if the record has
    no usable outline. grid: result of make_grid."""
    flags = inside_flags(outline_rings(feature), grid)
    return None if flags is None else sum(flags) / len(flags)


# -------------------------------------------------------------- search

def parse_time(text):
    """'2023-01-01T01:21:56.94Z' -> aware UTC datetime (fraction dropped)."""
    return datetime.strptime(text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def month_chunks(start, end):
    t = start
    while t < end:
        nxt = (t.replace(day=1) + timedelta(days=32)).replace(day=1)
        yield t, min(nxt, end)
        t = min(nxt, end)


def get_records(dataset_id, bbox, t0, t1, check=lambda: None):
    """All catalogue records of a dataset in one period. Stops (SystemExit) if the
    catalogue fails, its reply makes no sense or records are missing. check: see get_json."""
    feats, index, total = [], 1, 0
    for _ in range(MAX_PAGES):
        page = get_json("/csw", {
            "service": "CSW", "version": "3.0.0", "request": "GetRecords",
            "outputFormat": "application/json",
            "datasetId": dataset_id, "bbox": bbox,
            "startTime": t0.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "endTime": t1.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "count": 100, "startIndex": index}, check=check)
        try:
            got = page.get("features") or []
            count = (page.get("properties") or {}).get("numberOfRecordsMatched")
            matched = int(count or 0)
            if not all(isinstance(f, dict) for f in got):
                raise TypeError("a record is not an object")
        except (AttributeError, TypeError, ValueError) as exc:
            sys.exit(f"G-Portal catalogue: unexpected reply ({exc}): {str(page)[:200]}")
        if (got and not matched) or (count is None and "features" not in page):
            sys.exit(f"G-Portal catalogue: no total number of records in the reply: {str(page)[:200]}")
        feats.extend(got)
        index += len(got)
        total = max(total, matched)
        if index > total:
            return feats
        if not got:
            sys.exit(f"G-Portal catalogue: incomplete reply, {len(feats)} of {total} records")
    sys.exit(f"G-Portal catalogue: more than {MAX_PAGES} pages for one month - stopped")


def search(dataset_id, box, start, end, label, margin=timedelta(0), check=lambda: None):
    """All granules of a dataset whose footprint touches the box (W, E, S, N).
    margin: time asked in addition before and after. check: see get_json."""
    W, E, S, N = box
    bbox = "%.3f,%.3f,%.3f,%.3f" % (W, S, E, N)
    feats = []
    for t0, t1 in month_chunks(start, end):
        feats += get_records(dataset_id, bbox, t0 - margin, t1 + margin, check)
        print(f"  {label} {t0:%Y-%m}: {len(feats)} granules so far", flush=True)
    return feats


# ------------------------------------------------------------- passes

def overpass_time(begin, end, direction, lat, incl):
    """Time at which a half-orbit scene (pole to pole) reaches latitude lat."""
    s = math.sin(math.radians(lat)) / math.sin(math.radians(incl))
    u = math.degrees(math.asin(max(-1.0, min(1.0, s))))      # argument of latitude
    frac = (u + 90.0) / 180.0 if direction == "A" else (90.0 - u) / 180.0
    return begin + (end - begin) * frac


def to_passes(feats, sensor, lat, grid=None, period=None):
    """Catalogue records -> one pass per (direction, start minute).
    period (first, last): only passes with their time over the area in [first, last).
    grid (from make_grid): also the part of the area inside the outline ("cover")."""
    best = {}
    skipped = 0
    for f in feats:
        p = f.get("properties") or {}
        gpp = p.get("gpp") or {}
        gid = str(p.get("identifier") or "")
        try:
            begin, end = parse_time(p["beginPosition"]), parse_time(p["endPosition"])
        except (KeyError, ValueError, TypeError):
            skipped += 1
            continue
        m = re.search(r"_\d{3}([AD])_", gid)
        if m:
            direction = m.group(1)
        else:
            direction = str(gpp.get("orbitDirection") or "")[:1].upper()
        if direction not in ("A", "D"):
            skipped += 1
            continue
        t = overpass_time(begin, end, direction, lat, INCLINATION[sensor])
        if period and not period[0] <= t < period[1]:
            continue
        minutes = (end - begin).total_seconds() / 60.0
        full = HALF_ORBIT_MIN[0] <= minutes <= HALF_ORBIT_MIN[1]
        rec = {
            "id": gid, "dir": direction, "begin": begin, "end": end,
            "t": t,
            "full": full,
            "quality": str(gpp.get("totalQualityCode") or ""),
            "url": str((p.get("product") or {}).get("fileName") or ""),
            "cover": outline_cover(f, grid) if grid else None,
            "outline": [outline_rings(f)],       # for the small map in the Download tab
        }
        key = (direction, begin.strftime("%Y%m%d%H%M"))
        if key not in best or gid > best[key]["id"]:      # keep the latest version
            best[key] = rec
    passes = sorted(best.values(), key=lambda r: r["t"])
    if skipped:
        print(f"  {sensor}: {skipped} records skipped (no time or pass direction)")
    if passes:
        days = max(1.0, (passes[-1]["t"] - passes[0]["t"]).total_seconds() / 86400.0)
        if len(passes) / days > 3.5:
            print(f"  WARNING {sensor}: {len(passes) / days:.1f} granules per day - the "
                  "catalogue area filter looks ineffective; results would be unreliable.")
    return passes


def pair_up(p2, p3):
    pairs = []
    for a in p2:
        for b in p3:
            if a["dir"] != b["dir"]:
                continue
            gap = (b["t"] - a["t"]).total_seconds() / 60.0
            if abs(gap) <= PAIR_WINDOW_MIN:
                pairs.append((a, b, gap))
    return sorted(pairs, key=lambda x: x[0]["t"])


def find_pairs(area, start, end, level="L1B", min_cover=0.0, amsr3_id=None):
    """Search both sensors over the area and pair the passes. A pass is left out if
    less than min_cover % of the area is inside its outline (a pass without an
    outline in the catalogue is kept). A pair belongs to the day of its AMSR2 pass; its
    AMSR3 pass may lie just outside the period. Stops (SystemExit) if the catalogue fails."""
    ids = {"AMSR2": AMSR2_ID[level], "AMSR3": amsr3_id or AMSR3_ID[level]}
    print(f"Datasets: AMSR2 {ids['AMSR2']}, AMSR3 {ids['AMSR3']}  ({level})")
    print(f"Area: {area.text()}   Period: {start:%Y-%m-%d} .. {end - timedelta(days=1):%Y-%m-%d}"
          + (f"   at least {min_cover:g} % of the area inside each pass" if min_cover > 0 else ""),
          flush=True)
    grid = make_grid(area)
    window = timedelta(minutes=PAIR_WINDOW_MIN)
    periods = {"AMSR2": (start, end), "AMSR3": (start - window, end + window)}
    passes = {}
    for sensor in ("AMSR2", "AMSR3"):
        feats = search(ids[sensor], area.bbox, start, end, sensor, SEARCH_MARGIN)
        ps = to_passes(feats, sensor, area.centre[1], grid, periods[sensor])
        known = sum(p["cover"] is not None for p in ps)
        passes[sensor] = [p for p in ps if p["cover"] is None or p["cover"] * 100 >= min_cover]
        print(f"  {sensor}: {len(ps)} overpasses, outline in the catalogue for {known}"
              + (f"; {len(ps) - len(passes[sensor])} left out (less than {min_cover:g} % of "
                 f"the area inside), {len(passes[sensor])} kept" if min_cover > 0 else ""),
              flush=True)
    return pair_up(passes["AMSR2"], passes["AMSR3"])


def write_pairs(out, pairs, area, min_gap=0.0, max_gap=10.0):
    """Write all pairs to a new CSV (out, or out with _2, _3 ...). Returns (name, close pairs)."""
    fmt = "%Y-%m-%d %H:%M"
    pct = lambda p: "" if p["cover"] is None else f"{p['cover'] * 100:.0f}"
    out = free_name(out)                     # never overwrite an earlier result
    close = []
    with open(out, "x", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["date_utc", "pass", "amsr2_utc", "amsr3_utc", "gap_min_amsr3_minus_amsr2",
                    "close", "note", "amsr2_quality", "amsr3_quality",
                    "amsr2_granule", "amsr3_granule", "amsr2_file", "amsr3_file",
                    "amsr2_cover_pct", "amsr3_cover_pct", "area"])
        for a, b, gap in pairs:
            note = "" if (a["full"] and b["full"]) else "partial scene: time estimate unreliable"
            is_close = min_gap <= abs(gap) <= max_gap
            if is_close:
                close.append((a, b, gap, note))
            w.writerow([a["t"].strftime("%Y-%m-%d"),
                        "day (asc)" if a["dir"] == "A" else "night (desc)",
                        a["t"].strftime(fmt), b["t"].strftime(fmt), f"{gap:+.1f}",
                        "yes" if is_close else "no", note, a["quality"], b["quality"],
                        a["id"], b["id"], a["url"], b["url"], pct(a), pct(b), area.text()])
    return out, close


# --------------------------------------------------------------- main

def free_name(path):
    """path, or name_2.ext, name_3.ext ... so that an existing file is never overwritten."""
    base, ext = os.path.splitext(path)
    p, i = path, 2
    while os.path.exists(p):
        p, i = f"{base}_{i}{ext}", i + 1
    return p


def main():
    ap = argparse.ArgumentParser(description="AMSR2/AMSR3 near-simultaneous overpasses of an area")
    ap.add_argument("--lat", type=float, help="point: latitude, deg N")
    ap.add_argument("--lon", type=float, help="point: longitude, deg E")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--box", nargs=4, type=float, metavar=("W", "E", "S", "N"),
                   help="area box, degrees (instead of --lat --lon)")
    g.add_argument("--circle", nargs=3, type=float, metavar=("LON", "LAT", "KM"),
                   help="area circle: centre (degrees) and radius (km) (instead of --lat --lon)")
    ap.add_argument("--min-cover", type=float, default=0.0,
                    help="smallest part of the area inside the outline of a pass, %% (0-100, default 0)")
    ap.add_argument("--start", default="2025-08-11", help="first day, UTC (default 2025-08-11)")
    ap.add_argument("--end", default=None, help="last day, UTC (default today)")
    ap.add_argument("--min-gap", type=float, default=0.0, help="smallest wanted time gap, minutes (default 0)")
    ap.add_argument("--max-gap", type=float, default=10.0, help="largest wanted time gap, minutes (default 10)")
    ap.add_argument("--level", choices=["L1B", "L1R"], default="L1B")
    ap.add_argument("--half-box", type=float, default=0.1, help="point: half size of the search box, deg (default 0.1)")
    ap.add_argument("--amsr3-id", default=None, help="G-Portal dataset ID of AMSR3 (default: 31001001 / 31001002)")
    ap.add_argument("--out", default="amsr2_amsr3_pairs.csv")
    ap.add_argument("--probe", action="store_true", help="print raw catalogue records for 2 days and stop")
    args = ap.parse_args()

    point = args.lat is not None or args.lon is not None
    if (args.box or args.circle) and point:
        ap.error("give either --lat --lon, or --box, or --circle")
    if not (args.box or args.circle) and (args.lat is None or args.lon is None):
        ap.error("give --lat and --lon, or --box, or --circle")
    if not 0 <= args.min_cover <= 100:
        ap.error("--min-cover must be 0-100")
    try:
        if args.circle:
            area = Area(circle=args.circle)
        elif args.box:
            area = Area(box=args.box)
        else:
            h = args.half_box
            area = Area(box=(args.lon - h, args.lon + h, args.lat - h, args.lat + h))
        if not area.one_box():
            raise ValueError(NO_BOX)
    except ValueError as e:
        ap.error(str(e))

    day = lambda s: datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    try:
        start = day(args.start)
        end = (day(args.end) if args.end else
               datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)) + timedelta(days=1)
    except ValueError:
        ap.error("dates must look like 2025-09-18")
    if end <= start:
        ap.error("the last day (--end, default today) is before the first day (--start)")

    if args.probe:
        ids = {"AMSR2": AMSR2_ID[args.level], "AMSR3": args.amsr3_id or AMSR3_ID[args.level]}
        for sensor in ("AMSR2", "AMSR3"):
            feats = search(ids[sensor], area.bbox, start, start + timedelta(days=2), sensor)
            print(f"\n=== {sensor}: {len(feats)} granules in 2 days ===")
            for f in feats:
                p = f.get("properties") or {}
                print("  ", p.get("identifier"), p.get("beginPosition"), p.get("endPosition"))
            if feats:
                print(json.dumps(feats[0], indent=1, ensure_ascii=False)[:6000])
                rings = outline_rings(feats[0])
                print("\nOutline of the first record: "
                      + (f"{len(rings)} ring(s), {sum(len(r) for r in rings)} points"
                         if rings else "none usable"))
        return

    pairs = find_pairs(area, start, end, args.level, args.min_cover, args.amsr3_id)
    out, close = write_pairs(paths.new(args.out, "pairs"), pairs, area, args.min_gap, args.max_gap)

    print(f"\n{len(pairs)} same-direction pairs, {len(close)} with a gap of {args.min_gap:g}-{args.max_gap:g} min:")
    for a, b, gap, note in close:
        print(f"  {a['t']:%Y-%m-%d}  {'day  ' if a['dir'] == 'A' else 'night'}  "
              f"AMSR2 {a['t']:%H:%M}  AMSR3 {b['t']:%H:%M}  gap {gap:+5.1f} min  {note}")
    print(f"\nAll pairs written to {out}  (catalogue traffic {RECEIVED / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
