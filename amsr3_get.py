"""Download only the area and the chosen channels of AMSR3, AMSR2 or GMI L1B passes from G-Portal.

For every pass in the period whose swath covers enough of the area, only the
needed pieces of the file are read on the JAXA SFTP server. The result is a
small .nc file (all chosen channels) and one .txt file per frequency. The whole
file is never downloaded, and no file is ever overwritten.

Nothing is downloaded twice: before connecting, the output folder (and the usual one, if
--out-dir names another) is searched for the same pass over the same or a larger area. Channels
found there are not downloaded again; if all are there, there is no login. Missing channels go
into a new file. A damaged or unfinished file does not count.

The connection is made by Windows' own ssh.exe, as for the working `sftp`
command. The server key must already be in known_hosts. Only ssh reads the key file.

Examples (from the project folder):
  python amsr3_get.py --start 2025-09-18 --search-only          (list the passes, no login)
  python amsr3_get.py --user NAME --key PATH --start 2025-09-18
  python amsr3_get.py --inst AMSR2 --user NAME --key PATH --start 2025-09-18
  python amsr3_get.py --inst GMI --user NAME --key PATH --start 2025-10-18
  python amsr3_get.py --user NAME --key PATH --start 2025-09-01 --end 2025-09-30 ^
         --box 52.3 55.2 40.2 42.7 --channels 6.925 10.25 89.0A --min-cover 90
  python amsr3_get.py --user NAME --key PATH --start 2025-09-18 --circle 53.6 41.3 60

Safety: the server key must be the recorded one (checked in known_hosts before connecting,
and only an ED25519 key is accepted); only the given key is offered; ssh never waits for
typed input; the file name from the catalogue is checked before use; a pass stops if it
needs more than --max-mb; results are written under a .part name first.
Errors: each problem is reported as a plain reason (texts in locales.py) plus the technical
details; only problems that may pass by themselves (no answer, connection cut) are retried.

Area: --box W E S N (degrees) or --circle LON LAT RADIUS_KM; default the Kara-Bogaz-Gol box.
--min-cover: smallest part of the area (%) that must have valid pixels of every chosen channel.
Output: folder data/amsr3_subsets (made if missing): amsr3_<YYYYMMDD_HHMM>_<A|D>.nc and
amsr3_<YYYYMMDD_HHMM>_<A|D>_<frequency>.txt (time = scan nearest the area centre);
_2, _3 ... are added if a name exists. For AMSR2: folder data/amsr2_subsets, names amsr2_...;
for GMI: folder data/gmi_subsets, names gmi_...

AMSR2 files store each channel in one or two large pieces, so a pass needs more traffic than
an AMSR3 pass. The 6.9-36.5 GHz positions are calculated from the 89 GHz ones, as in
amsr2_map.py. Pixels with radio interference are left out for AMSR3 and GMI, not for AMSR2.

GMI (version 08 files): the channels 10.65-89 GHz share the same pixel positions; there is no H
channel at 23.8 GHz. The channels at 166 and 183 GHz are not offered. One file holds a whole
orbit, so it can hold two passes over the area (A = going north, D = going south; not day and
night, GMI passes at any hour). Close to 65 N or S one pass can be cut in two at the turn.
"""
import argparse
import builtins
import io
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

import h5py
import numpy as np

import amsr2_map
import coincidence
import gmi_map
import paths
from amsr3_map import cols_for, coords, need, rfi_mask, scaled, scan_time
from locales import _T

# Instruments that can be downloaded.
# channels: name shown to the user -> channel code (as in the AMSR3 files; used in the results)
INSTRUMENTS = {
    "AMSR3": {
        "name": "AMSR3",
        "label": "AMSR3 (GOSAT-GW) L1B",
        "dataset": "31001001",                                   # G-Portal catalogue ID
        "folder": "/product/Standard/GGW/GGW.AMSR3/L1.L1B/01A/",  # SFTP folder (+ YYYY/MM/)
        "channels": {"6.925": "06", "7.3": "07", "10.25": "10u", "10.65": "10",
                     "18.7": "18", "23.8": "23", "36.42": "36", "89.0A": "89A", "89.0B": "89B"},
        "default": ["23.8", "36.42"],
        "file": r"GGWAM3_(\d{4})(\d\d)\d{6}[AD]\d{3}_[A-Za-z0-9]+\.nc",   # file name (year, month)
        "missing": "missing or radio interference",               # meaning of nan in the .txt
        "out": paths.folder("amsr3_subsets"),
    },
    "AMSR2": {
        "name": "AMSR2",
        "label": "AMSR2 (GCOM-W) L1B",
        "dataset": "11001001",
        "folder": "/product/Standard/GCOM-W/GCOM-W.AMSR2/L1B/2/",
        "channels": {"6.925": "06", "7.3": "07", "10.65": "10", "18.7": "18", "23.8": "23",
                     "36.5": "36", "89.0A": "89A", "89.0B": "89B"},
        "default": ["23.8", "36.5"],
        "file": r"GW1AM2_(\d{4})(\d\d)\d{6}_\d{3}[AD]_[A-Za-z0-9]+_\d+\.h5",
        "missing": "missing; radio interference is not marked",
        "out": paths.folder("amsr2_subsets"),
    },
    "GMI": {                                                      # catalogue: see gmi_search.py
        "name": "GMI",
        "label": "GMI (GPM) L1B",
        "folder": "/product/Standard/GPM/GPM.GMI/1B.GMI/08/",     # + YYYY/MM/DD/
        "channels": {"10.65": "10", "18.7": "18", "23.8": "23", "36.64": "36", "89.0": "89"},
        "default": ["23.8", "36.64"],
        "file": r"GPMCOR_GMI_(\d\d)(\d\d)(\d\d)\d{4}_\d{4}_\d{6}_1BS_G1B_08[A-Z]\.nc",  # yy, mm, dd
        "missing": "missing or radio interference",
        "out": paths.folder("gmi_subsets"),
    },
}
# GMI channel code -> place of V and H in S1/Tb (None = no such channel), place in S1/RFIFlag
GMI_S1 = {"10": (0, 1, 0), "18": (2, 3, 1), "23": (4, None, 2), "36": (5, 6, 3), "89": (7, 8, 4)}
# channel code -> frequency in the AMSR2 variable names (10.7 = the 10.65 GHz channel)
AMSR2_FREQ = {"06": "6.9", "07": "7.3", "10": "10.7", "18": "18.7", "23": "23.8", "36": "36.5"}
HOST = "sftp.gportal.jaxa.jp"
HOST_KEY = "SHA256:R4U9CMPo2RaB0ODvAxxUoyzVB7Fc0O3cPJIUclSp+rw"   # ED25519, recorded 14 Dec 2026
MAX_PASS_MB = 30    # a pass normally needs 1-3 MB (AMSR3, GMI) or 5-7 MB (AMSR2, 2 channels)
USER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]{0,63}")
KBG_BOX = [52.3, 55.2, 40.2, 42.7]
MARGIN = 0.3        # degrees read around the area (pixels near the edge also count)
KM = 111.32         # km per degree of latitude


# ---------------------------------------------------------------- errors

class GetError(Exception):
    """A problem with a known reason. kind: reason code (plain text in locales.py,
    "get_why"); detail: technical text for the "details" part."""

    def __init__(self, kind, detail=""):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


class Job:
    """A download that another thread can stop. lines: the messages, instead of printing them."""

    def __init__(self):
        self.lines, self.sftp, self._stop = [], None, threading.Event()

    def cancel(self):
        """Close the connection at once; run() then ends and returns what is done."""
        self._stop.set()
        self._close()

    def use(self, sftp):
        """The connection to close. If "cancel" came while it was being made, it is closed here."""
        self.sftp = sftp
        if self.cancelled():
            self._close()

    def _close(self):
        if self.sftp:
            try:
                self.sftp.p.kill()
            except OSError:                      # already ended
                pass

    def cancelled(self):
        return self._stop.is_set()

    def wait(self, seconds):
        self._stop.wait(seconds)


_thread = threading.local()                      # .job: the Job of this thread, if it has one


def print(*args, **kwargs):
    """As the usual print, but the messages of a Job go to its list."""
    job = getattr(_thread, "job", None)
    if job:
        job.lines.append(" ".join(map(str, args)))
    else:
        builtins.print(*args, **kwargs)


RETRY = {"no_connect", "server_cut", "timeout"}   # may pass by themselves: try again later

# ssh's own messages -> reason (first match wins)
SSH_SIGNS = [
    (r"REMOTE HOST IDENTIFICATION HAS CHANGED|Host key for \S+ has changed|"
     r"no matching host key type", "host_changed"),
    (r"Host key verification failed|No \S+ host key is known", "host_unknown"),
    (r"UNPROTECTED PRIVATE KEY FILE|bad permissions", "key_open"),
    (r"not accessible|No such file", "no_key"),
    (r"invalid format|passphrase|error in libcrypto", "key_bad"),
    (r"Permission denied", "key_refused"),
    (r"Could not resolve hostname|Name or service not known|No such host is known", "no_dns"),
    (r"timed out|Connection refused|Connection reset|banner exchange|Connection closed|"
     r"Network is unreachable|kex_exchange_identification", "no_connect"),
]


def ssh_reason(lines):
    text = "\n".join(lines)
    for pattern, kind in SSH_SIGNS:
        if re.search(pattern, text, re.IGNORECASE):
            return kind
    return None


def why(kind, lang="en"):
    """Plain explanation of a reason code (same text as in the interface)."""
    return _T[lang]["get_why"](kind)


# ------------------------------------------------------------------ area

class Area(coincidence.Area):
    """Box (W, E, S, N in degrees) or circle (centre lon, lat in degrees, radius in km);
    defined in coincidence.py. inside() also takes numpy arrays."""

    def inside(self, lon, lat):
        if self.circle is None:
            W, E, S, N = self.bbox
            return (lon >= W) & (lon <= E) & (lat >= S) & (lat <= N)
        lon0, lat0, r = self.circle
        p1, p2 = np.radians(lat0), np.radians(lat)
        a = (np.sin((p2 - p1) / 2) ** 2
             + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon - lon0) / 2) ** 2)
        return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1))) <= r


def km_xy(lon, lat, centre):
    """Positions in km from the area centre (flat approximation)."""
    lon0, lat0 = centre
    return (lon - lon0) * KM * math.cos(math.radians(lat0)), (lat - lat0) * KM


def coverage(area, lon, lat, valid):
    """Part of the area (0..1) that has a valid pixel nearby. A grid of points is laid
    over the area; a point counts if a valid pixel is closer than 0.6 x the pixel
    diagonal (the pixel spacing is measured on the data)."""
    x, y = km_xy(lon, lat, area.centre)
    a = np.nanmedian(np.hypot(np.diff(x, axis=1), np.diff(y, axis=1)))   # along the scan
    b = np.nanmedian(np.hypot(np.diff(x, axis=0), np.diff(y, axis=0)))   # scan to scan
    ok = valid & np.isfinite(x) & np.isfinite(y)
    if not ok.any() or not (np.isfinite(a) and np.isfinite(b)):
        return 0.0
    limit = 0.6 * math.hypot(a, b)
    W, E, S, N = area.bbox
    x0, y0 = km_xy(W, S, area.centre)
    x1, y1 = km_xy(E, N, area.centre)
    step = max(2.0, math.sqrt((x1 - x0) * (y1 - y0) / 4000))   # at most ~4000 points
    gx, gy = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step))
    glon = area.centre[0] + gx / (KM * math.cos(math.radians(area.centre[1])))
    glat = area.centre[1] + gy / KM
    keep = area.inside(glon, glat)
    gx, gy = gx[keep].astype(np.float32), gy[keep].astype(np.float32)
    if gx.size == 0:
        return 0.0
    px, py = x[ok].astype(np.float32), y[ok].astype(np.float32)
    near = (px > x0 - limit) & (px < x1 + limit) & (py > y0 - limit) & (py < y1 + limit)
    px, py = px[near], py[near]
    if px.size == 0:
        return 0.0
    hit = np.zeros(gx.size, bool)
    for i in range(0, gx.size, 256):
        d2 = (gx[i:i + 256, None] - px) ** 2 + (gy[i:i + 256, None] - py) ** 2
        hit[i:i + 256] = d2.min(axis=1) <= limit ** 2
    return float(hit.mean())


# ------------------------------------------------------------- catalogue

def pass_name(inst, p):
    """AMSR2 / AMSR3 pass at fixed hours (day / night), GMI at any hour."""
    names = ("ascending", "descending") if inst["name"] == "GMI" else ("day  ", "night")
    return names[p["dir"] != "A"]


def find_gmi(area, start, end):
    """The same list as find_passes, for GMI: up to two passes per orbit file."""
    import gmi_search                             # needs earthaccess: only loaded for GMI
    try:
        files, skipped = gmi_search.jaxa_files(area, start.date(), (end - timedelta(days=1)).date())
    except SystemExit as e:
        raise GetError("catalogue", str(e)) from None
    grid, passes = coincidence.make_grid(area), []
    for begin, stop, name, _, _, rings in files:
        found = gmi_search.passes_in(rings, area, grid)
        if found is None:
            skipped += 1
            continue
        for asc, _ in found:
            t = gmi_search.gmi_time(begin, stop, area.centre[1], asc)
            if start <= t < end:
                passes.append({"t": t, "dir": "A" if asc else "D", "id": os.path.splitext(name)[0],
                               "url": name, "begin": begin, "end": stop,
                               "outline": [[r] for r in gmi_search.half_near(rings, area, asc)]})
    if skipped:
        print(f"  {skipped} file(s) skipped (no time or no usable outline in the catalogue)")
    return sorted(passes, key=lambda p: p["t"])


def find_passes(inst, area, start, end):
    """Passes (one per granule) whose footprint touches the area, with the
    estimated time over the area inside [start, end)."""
    passes = find_gmi(area, start, end) if inst["name"] == "GMI" else find_amsr(inst, area, start, end)
    print(f"{len(passes)} passes over the area ({area.text()}), "
          f"{start:%Y-%m-%d} .. {end - timedelta(days=1):%Y-%m-%d}; "
          f"catalogue traffic {coincidence.RECEIVED / 1e6:.2f} MB")
    for p in passes:
        print(f"  {p['t']:%Y-%m-%d %H:%M}  {pass_name(inst, p)}  {p['id']}")
    return passes


def find_amsr(inst, area, start, end):
    W, E, S, N = area.bbox
    bbox = "%.3f,%.3f,%.3f,%.3f" % (W, S, E, N)
    feats = []
    for t0, t1 in coincidence.month_chunks(start, end):
        try:
            feats += coincidence.get_records(inst["dataset"], bbox, t0 - coincidence.SEARCH_MARGIN,
                                             t1 + coincidence.SEARCH_MARGIN)
        except SystemExit as e:                  # no answer, or an unusable reply
            raise GetError("catalogue", str(e)) from None
    return coincidence.to_passes(feats, inst["name"], area.centre[1], period=(start, end))


def remote_path(inst, p):
    """SFTP path built from the granule name only (the catalogue text is not trusted)."""
    name = os.path.basename(str(p["url"]).split(":", 1)[-1]) or str(p["id"])
    ending = inst["file"][-3:]                   # ".nc" or ".h5"
    if not name.endswith(ending):
        name += ending
    m = re.fullmatch(inst["file"], name)
    if not m:
        raise GetError("bad_name", f"unexpected granule name: {name[:200]!r}")
    if inst["name"] == "GMI":                    # two-digit year; one folder per day
        return f"{inst['folder']}20{m.group(1)}/{m.group(2)}/{m.group(3)}/{name}"
    return f"{inst['folder']}{m.group(1)}/{m.group(2)}/{name}"


# ------------------------------------------------------------------ SFTP
# Minimal read-only SFTP client on top of `ssh -s ... sftp` (as in sftp_partial_probe.py).

REQ = 32768          # bytes per read request (the size the sftp program uses)
TIMEOUT = 60         # seconds without a reply before giving up
MAX_MSG = 1 << 20    # largest server message accepted (real ones are <= ~32 KiB)
INIT, VERSION, OPEN, CLOSE, READ, STAT = 1, 2, 3, 4, 5, 17
STATUS, HANDLE, DATA, ATTRS = 101, 102, 103, 105
EOF = 1


def sstr(b):
    return struct.pack(">I", len(b)) + b


class Sftp:
    def __init__(self, cmd, debug=False):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, bufsize=0)
        self.said = deque(maxlen=40)    # ssh's own messages, kept to explain a failure
        self.timed_out = False
        threading.Thread(target=self._stderr, args=(debug,), daemon=True).start()
        self.rid = 0
        self.nbytes = 0      # file bytes received
        self.nreads = 0      # pieces asked for (each costs about one round trip)

    def hello(self):
        """First SFTP message; the answer means the login is complete."""
        try:
            self._send(struct.pack(">BI", INIT, 3))
            typ, _ = self._recv()
            if typ != VERSION:
                raise ConnectionError("unexpected first reply from the server")
        except Exception:
            self.p.kill()
            raise

    def _stderr(self, debug):
        for raw in self.p.stderr:
            line = raw.decode("utf-8", "replace").rstrip()
            self.said.append(line)
            if debug:
                print("  ssh:", line, flush=True)

    def _kill(self):
        self.timed_out = True
        self.p.kill()

    def drop(self):
        """Close the connection at once. Needed after a failed read: replies to the other
        requests may still come and would be taken for answers about the next file."""
        try:
            self.p.kill()
            self.p.wait(timeout=10)
        except Exception:
            pass

    def alive(self):
        return self.p.poll() is None

    def _send(self, payload):
        self.p.stdin.write(struct.pack(">I", len(payload)) + payload)
        self.p.stdin.flush()

    def _exact(self, n):
        buf = bytearray()
        while len(buf) < n:
            part = self.p.stdout.read(n - len(buf))
            if not part:
                if self.timed_out:
                    raise ConnectionError("no reply from the server in %d s" % TIMEOUT)
                raise ConnectionError("connection closed")
            buf += part
        return bytes(buf)

    def _recv(self):
        timer = threading.Timer(TIMEOUT, self._kill)
        timer.start()
        try:
            n, = struct.unpack(">I", self._exact(4))
            if not 5 <= n <= MAX_MSG:                 # nonsense length: stop, do not allocate
                self.p.kill()
                raise ConnectionError(f"bad message from the server (length {n})")
            data = self._exact(n)
        finally:
            timer.cancel()
        return data[0], data[1:]

    def _ask(self, typ, body):
        self.rid += 1
        self._send(struct.pack(">BI", typ, self.rid) + body)
        return self.rid

    @staticmethod
    def _status(body):
        code, n = struct.unpack(">II", body[4:12])
        return code, body[12:12 + n].decode("utf-8", "replace")

    def size(self, path):
        self._ask(STAT, sstr(path.encode()))
        typ, body = self._recv()
        if typ != ATTRS:
            raise FileNotFoundError("stat failed: %s" % self._status(body)[1])
        flags, = struct.unpack(">I", body[4:8])
        return struct.unpack(">Q", body[8:16])[0] if flags & 1 else None

    def open(self, path):
        self._ask(OPEN, sstr(path.encode()) + struct.pack(">II", 1, 0))   # read only
        typ, body = self._recv()
        if typ != HANDLE:
            raise FileNotFoundError("open failed: %s" % self._status(body)[1])
        n, = struct.unpack(">I", body[4:8])
        return body[8:8 + n]

    def close(self, handle):
        self._ask(CLOSE, sstr(handle))
        self._recv()

    def read(self, handle, offset, size, together=16):
        """Bytes [offset, offset + size); up to `together` requests in flight.
        After any error the connection is closed."""
        try:
            return self._read(handle, offset, size, together)
        except Exception:
            self.drop()
            raise

    def _read(self, handle, offset, size, together):
        self.nreads += 1
        out = bytearray(size)
        todo = [(o, min(REQ, offset + size - o)) for o in range(offset, offset + size, REQ)]
        waiting = {}
        end = offset + size
        while todo or waiting:
            while todo and len(waiting) < together:
                o, n = todo.pop(0)
                waiting[self._ask(READ, sstr(handle) + struct.pack(">QI", o, n))] = (o, n)
            typ, body = self._recv()
            rid, = struct.unpack(">I", body[:4])
            if rid not in waiting:
                raise ConnectionError(f"reply to a request that was not sent ({rid})")
            o, n = waiting.pop(rid)
            if typ == DATA:
                got, = struct.unpack(">I", body[4:8])
                if not 0 < got <= n or len(body) < 8 + got:
                    raise ConnectionError("server sent more (or less) than asked for")
                out[o - offset:o - offset + got] = body[8:8 + got]
                self.nbytes += got
                if got < n:                          # short reply: ask for the rest
                    todo.insert(0, (o + got, n - got))
            elif typ == STATUS and self._status(body)[0] == EOF:
                end = min(end, o)
            else:
                raise OSError("read failed: %s" % self._status(body)[1])
        return bytes(out[:end - offset])

    def quit(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


def tool(name):
    """Path of ssh or ssh-keygen. Windows' own OpenSSH folder comes first: a search by name
    would take a program of that name lying in the current folder."""
    own = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "OpenSSH", name + ".exe")
    return own if os.path.isfile(own) else shutil.which(name)


def check_inputs(user, key):
    """User name and key file, before anything is sent. The key file is not opened here:
    only ssh reads it."""
    if not tool("ssh"):
        raise GetError("no_ssh", "ssh not found on PATH")
    if not USER_RE.fullmatch(user or ""):
        raise GetError("bad_user", f"user name {str(user)[:70]!r}")
    if not key or not os.path.isfile(key):
        raise GetError("no_key", f"no file {str(key)[:300]!r}")
    if key.lower().endswith(".ppk"):
        raise GetError("ppk_key", key)
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        inside = os.path.commonpath([here, os.path.abspath(key)]) == here
    except ValueError:                           # another drive: not inside
        inside = False
    if inside:
        print("WARNING: the key file is inside the project folder; keep it outside, "
              "so it can never reach GitHub.", flush=True)


def check_host_key(host, port, expected):
    """Every ED25519 key of the server in known_hosts must be the recorded one (ssh then
    refuses any other). If this cannot be checked, the run stops."""
    keygen = tool("ssh-keygen")
    if not keygen:
        raise GetError("host_nocheck", "ssh-keygen not found on PATH")
    name = host if port == 22 else f"[{host}]:{port}"
    try:
        r = subprocess.run([keygen, "-F", name, "-l"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GetError("host_nocheck", f"{type(e).__name__}: {e}") from None
    found = {fp for line in r.stdout.splitlines() if "ED25519" in line
             for fp in re.findall(r"SHA256:[A-Za-z0-9+/=]+", line)}
    if not found:
        raise GetError("host_unknown", f"no ED25519 key for {name} in known_hosts")
    if found != {expected}:
        raise GetError("host_changed", f"known_hosts: {', '.join(sorted(found))}; recorded: {expected}")


def ssh_command(user, key, host=HOST, port=22, debug=False):
    # StrictHostKeyChecking + ED25519 only: the server key must be the one in known_hosts
    # (checked against the recorded one first). IdentitiesOnly: only this key is offered.
    # BatchMode: ssh never waits for typed input.
    return [tool("ssh")] + (["-v"] if debug else []) + [
        "-i", key, "-p", str(port), "-oBatchMode=yes", "-oIdentitiesOnly=yes",
        "-oStrictHostKeyChecking=yes", "-oHostKeyAlgorithms=ssh-ed25519",
        "-oForwardX11=no", "-oForwardAgent=no", "-oClearAllForwardings=yes",
        "-oPermitLocalCommand=no", "-oServerAliveInterval=15",
        "-l", user, "-s", "--", host, "sftp"]


def connect(cmd, tries, wait, debug=False, job=None):
    """Log in. JAXA sometimes drops the first greeting: such failures are tried again
    after `wait` s; others (key refused, unknown server key ...) stop at once."""
    job = job or Job()
    for k in range(1, tries + 1):
        if job.cancelled():
            raise GetError("cancelled")
        t0 = time.time()
        print(f"Connecting, try {k} of {tries} at {time.strftime('%H:%M:%S')}", flush=True)
        try:
            s = Sftp(cmd, debug)
        except OSError as e:                             # ssh could not be started
            raise GetError("no_ssh", f"{type(e).__name__}: {e}") from None
        job.use(s)
        try:
            s.hello()
            print(f"  login OK ({time.time() - t0:.1f} s)", flush=True)
            return s
        except Exception as e:
            if job.cancelled():
                raise GetError("cancelled") from None
            time.sleep(0.3)                              # let ssh's last words arrive
            said = list(s.said)
            kind = ssh_reason(said) or ("timeout" if "no reply" in str(e) else "server_cut")
            detail = "\n".join([f"{type(e).__name__}: {e}"] + said[-8:])
            print(f"  failed after {time.time() - t0:.1f} s: {why(kind)}", flush=True)
            if kind not in RETRY or k == tries:
                raise GetError(kind, detail) from None
            print(f"  waiting {wait} s", flush=True)
            job.wait(wait)                               # "cancel" ends the waiting


class RemoteFile(io.RawIOBase):
    """Read-only file on the SFTP server for h5py; read in 4 KiB blocks (little extra
    traffic), each kept once read."""
    BLOCK = 4096

    def __init__(self, sftp, handle, size, max_bytes):
        self.s, self.h, self.size, self.pos, self.cache = sftp, handle, size, 0, {}
        self.max_bytes, self.got, self.error = max_bytes, 0, None

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos

    def readinto(self, b):
        n = min(len(b), max(0, self.size - self.pos))
        if n == 0:
            return 0
        B = self.BLOCK
        first, last = self.pos // B, (self.pos + n - 1) // B
        missing = [k for k in range(first, last + 1) if k not in self.cache]
        i = 0
        while i < len(missing):                       # neighbouring blocks in one go
            j = i
            while j + 1 < len(missing) and missing[j + 1] == missing[j] + 1:
                j += 1
            off = missing[i] * B
            ln = min((missing[j] + 1) * B, self.size) - off
            if self.got + ln > self.max_bytes:
                self.error = GetError("too_much", f"more than {self.max_bytes / 1e6:g} MB")
                raise self.error
            try:
                data = self.s.read(self.h, off, ln)
            except Exception as e:
                self.error = e
                raise
            self.got += ln
            for k in range(missing[i], missing[j] + 1):
                self.cache[k] = data[(k - missing[i]) * B:(k - missing[i] + 1) * B]
            i = j + 1
        buf = b"".join(self.cache[k] for k in range(first, last + 1))
        start = self.pos - first * B
        b[:n] = buf[start:start + n]
        self.pos += n
        return n


# --------------------------------------------------------- one pass

def orbit_angle(lat):
    """Angle along the orbit (deg) at a nadir latitude; it changes evenly from scan to scan."""
    s = math.sin(math.radians(lat)) / math.sin(math.radians(coincidence.INCLINATION["AMSR3"]))
    return math.degrees(math.asin(max(-1.0, min(1.0, s))))


def amsr2_coords(f, ch, rows, cols):
    """AMSR2 pixel positions of one channel: 89 GHz as stored, the lower frequencies
    calculated from 89A and the co-registration parameters in the file."""
    ab = "89B" if ch == "89B" else "89A"
    lat, lon = (amsr2_map.need(f, name.replace("89A", ab))[rows].astype(float)
                for name in (amsr2_map.LAT89A, amsr2_map.LON89A))
    bad = (np.abs(lat) > 90) | (np.abs(lon) > 360)
    lat[bad], lon[bad] = np.nan, np.nan
    if not ch.startswith("89"):
        k = amsr2_map.COREG_KEY[AMSR2_FREQ[ch]]
        a1, a2 = (amsr2_map.coreg(f, f"CoRegistrationParameter{x}").get(k) for x in ("A1", "A2"))
        if a1 is None or a2 is None:             # positions would be 5-7 km off: stop
            raise GetError("bad_file", f"no co-registration parameters for {k}")
        lat, lon = amsr2_map.low_freq_coords(lat, lon, a1, a2)
    c = cols_for(ch, cols)
    return lat[:, c], lon[:, c]


def amsr2_tb(f, ch, pol, rows, cols):
    freq = f"89.0GHz-{ch[-1]}" if ch.startswith("89") else f"{AMSR2_FREQ[ch]}GHz"
    return amsr2_map.scaled(amsr2_map.need(f, f"Brightness Temperature ({freq},{pol})"),
                            rows, cols_for(ch, cols))


def amsr2_block(f, area, p):
    """Same result as find_block, for AMSR2. Positions are stored in pieces of 539 scans, so
    single scans cost as much as a whole piece: the first guess is the estimated time."""
    n, w = amsr2_map.need(f, amsr2_map.LAT89A).shape
    W, E, S, N = area.bbox
    mid = round((p["t"] - p["begin"]) / (p["end"] - p["begin"]) * n)
    half = 100 + int((N - S) / 2 * KM / 10)        # ~10 km per scan; 40 scans = 1 min
    r0, r1 = max(0, min(mid, n) - half), min(n, max(mid, 0) + half + 1)
    while True:
        lat, lon = amsr2_coords(f, "23", slice(r0, r1), slice(0, w // 2))
        ok = ((lat >= S - MARGIN) & (lat <= N + MARGIN)
              & (lon >= W - MARGIN) & (lon <= E + MARGIN))
        rows = np.where(ok.any(axis=1))[0]
        whole = r0 == 0 and r1 == n
        if not rows.size:
            nadir = lat[:, lat.shape[1] // 2]
            if whole or np.nanmin(nadir) <= area.centre[1] <= np.nanmax(nadir):
                return None                        # right latitude, but no pixel near the area
            r0, r1 = 0, n                          # the guess was wrong: look at all scans
            continue
        if (rows[0] == 0 and r0 > 0) or (rows[-1] == r1 - r0 - 1 and r1 < n):
            r0, r1 = max(0, r0 - 300), min(n, r1 + 300)        # area reaches the window edge
            continue
        cols = np.where(ok.any(axis=0))[0]
        rs, cs = slice(r0 + rows[0], r0 + rows[-1] + 1), slice(cols[0], cols[-1] + 1)
        return rs, cs, lat[rows[0]:rows[-1] + 1, cs], lon[rows[0]:rows[-1] + 1, cs]


def gmi_coords(f, rows, cols):
    lat, lon = (gmi_map.need(f, f"S1/{x}")[rows, cols].astype(float) for x in ("Latitude", "Longitude"))
    bad = (np.abs(lat) > 90) | (np.abs(lon) > 360)
    lat[bad], lon[bad] = np.nan, np.nan
    return lat, lon


def gmi_block(f, area, p):
    """Same result as find_block, for GMI. The file holds a whole orbit from its southern end:
    the first half goes north, the second half south; only the half of this pass is searched,
    starting at the estimated time."""
    n, w = gmi_map.need(f, "S1/Latitude").shape
    W, E, S, N = area.bbox
    first, last = (0, n // 2) if p["dir"] == "A" else (n // 2, n)
    mid = round((p["t"] - p["begin"]) / (p["end"] - p["begin"]) * n)
    half = 100 + int((N - S) / 2 * KM / 10)        # ~13 km per scan; 32 scans = 1 min
    r0, r1 = max(first, min(mid, last) - half), min(last, max(mid, first) + half + 1)
    while True:
        lat, lon = gmi_coords(f, slice(r0, r1), slice(0, w))
        ok = ((lat >= S - MARGIN) & (lat <= N + MARGIN)
              & (lon >= W - MARGIN) & (lon <= E + MARGIN))
        rows = np.where(ok.any(axis=1))[0]
        if not rows.size:
            nadir = lat[:, w // 2]
            if (r0, r1) == (first, last) or np.nanmin(nadir) <= area.centre[1] <= np.nanmax(nadir):
                return None                        # right latitude, but no pixel near the area
            r0, r1 = first, last                   # the guess was wrong: look at the whole half
            continue
        if (rows[0] == 0 and r0 > first) or (rows[-1] == r1 - r0 - 1 and r1 < last):
            r0, r1 = max(first, r0 - 300), min(last, r1 + 300)  # area reaches the window edge
            continue
        cols = np.where(ok.any(axis=0))[0]
        rs, cs = slice(r0 + rows[0], r0 + rows[-1] + 1), slice(cols[0], cols[-1] + 1)
        return rs, cs, lat[rows[0]:rows[-1] + 1, cs], lon[rows[0]:rows[-1] + 1, cs]


def gmi_tb(f, ch, pol, rows, cols):
    """Tb of one GMI channel, nan = missing; None if GMI has no such channel."""
    tb = gmi_map.need(f, "S1/Tb")
    if tb.shape[2] != gmi_map.NCHAN:
        raise GetError("bad_file", f"S1/Tb has shape {tb.shape}")
    k = GMI_S1[ch][pol == "H"]
    if k is None:
        return None
    t = tb[rows, cols, k].astype(float)
    t[~((t > 0) & (t <= 400))] = np.nan            # missing = -9999.9
    return t


def gmi_rfi(f, ch, rows, cols):
    """True where the file marks radio interference (RFIFlag above 0)."""
    return gmi_map.need(f, "S1/RFIFlag")[rows, cols, GMI_S1[ch][2]] > 0


def find_block(f, area):
    """Scans and pixels around the area (MARGIN added), with few reads: the scan whose
    nadir is at the area's latitude is found in a few steps (the orbit angle changes
    evenly from scan to scan), then only scans near it are read.
    Returns (rows, cols, lat23, lon23) or None if no pixel is near the area."""
    lat_v, lon_v = need(f, "Latitude_P23"), need(f, "Longitude_P23")
    n, w = lat_v.shape
    W, E, S, N = area.bbox
    lat0 = area.centre[1]

    def near(lat, lon):
        return ((lat >= S - MARGIN) & (lat <= N + MARGIN)
                & (lon >= W - MARGIN) & (lon <= E + MARGIN))

    def nadir(k):
        v = float(lat_v[k, w // 2])
        return orbit_angle(v) if abs(v) <= 90 else math.nan

    g0 = orbit_angle(lat0)
    lo, hi = 0, n - 1
    a, b = nadir(lo), nadir(hi)
    r0, r1 = 0, n                         # fallback: all scans
    if np.isfinite(a) and np.isfinite(b) and a != b and (a - g0) * (b - g0) <= 0:
        for _ in range(8):
            k = lo + round((g0 - a) / (b - a) * (hi - lo)) if b != a else lo
            k = min(max(k, lo + 1), hi - 1)
            if hi - lo <= 1:
                break
            v = nadir(k)
            if not np.isfinite(v):
                break
            if abs(v - g0) < 0.05:
                lo = k
                break
            if (a - g0) * (v - g0) <= 0:
                hi, b = k, v
            else:
                lo, a = k, v
        half = 60 + int((N - S) / 2 * KM / 10)     # ~10 km per scan
        r0, r1 = max(0, lo - half), min(n, lo + half + 1)
    else:
        print("  area latitude outside the pass: reading all positions")
    while True:
        lat = lat_v[r0:r1].astype(float)
        lon = lon_v[r0:r1].astype(float)
        bad = (np.abs(lat) > 90) | (np.abs(lon) > 360)
        lat[bad], lon[bad] = np.nan, np.nan
        ok = near(lat, lon)
        if not ok.any():
            return None
        rows = np.where(ok.any(axis=1))[0]
        if (rows[0] == 0 and r0 > 0) or (rows[-1] == r1 - r0 - 1 and r1 < n):
            r0, r1 = max(0, r0 - 300), min(n, r1 + 300)        # area reaches the window edge
            continue
        cols = np.where(ok.any(axis=0))[0]
        rs, cs = slice(r0 + rows[0], r0 + rows[-1] + 1), slice(cols[0], cols[-1] + 1)
        return rs, cs, lat[rows[0]:rows[-1] + 1, cs], lon[rows[0]:rows[-1] + 1, cs]


def estimate_mb(inst, chans, area):
    """Rough traffic for one pass, MB. From sizes measured on AMSR2 and GMI files and on one small
    area (280 km high, AMSR3 and GMI); for larger areas not measured."""
    km = (area.bbox[3] - area.bbox[2] + 2 * MARGIN) * KM
    n, large = len(chans), km > 600                  # large: more scans are read to find the area
    if inst["name"] == "AMSR2":                      # whole channels, positions in 4 pieces
        n89 = sum(c.startswith("89") for c in chans)
        return 1.6 * (n - n89) + 3.2 * n89 + 1.65 * (3 if large else 2) * (2 if "89.0B" in chans else 1)
    if inst["name"] == "GMI":                        # all channels together, pieces of 129 scans
        return 0.95 * (2 if large else 1) + 1.8 * (1 + km / 1300)
    return 0.3 * (5.5 if large else 1) + 0.33 * n * (km / 7.7 + 50) / 90


def free_stem(stem, endings):
    """stem, or stem_2, stem_3 ... so that no output file of the pass exists yet
    (finished or unfinished)."""
    n, out = 1, stem
    while any(os.path.exists(out + e) or os.path.exists(out + e + ".part") for e in endings):
        n += 1
        out = f"{stem}_{n}"
    return out


def read_area(text):
    """The Area written by Area.text(), or None."""
    num = r"(-?[\d.]+(?:e[+-]?\d+)?)"
    b = re.fullmatch(f"box W {num} E {num} S {num} N {num}", text)
    c = re.fullmatch(f"circle centre {num} ([EW]) {num} ([NS]), radius {num} km", text)
    try:
        if b:
            return Area(box=b.groups())
        if c:
            return Area(circle=(float(c[1]) * (1 if c[2] == "E" else -1),
                                float(c[3]) * (1 if c[4] == "N" else -1), c[5]))
    except ValueError:
        pass
    return None


def holds(big, small):
    """True if the area `small` lies completely in the area `big`."""
    W, E, S, N = small.bbox
    if big.circle is None:
        if small.circle is not None:             # exact edges of the circle on the sphere
            lon, lat, r = small.circle
            a = r / 6371.0
            x = math.sin(a) / math.cos(math.radians(lat))
            if x >= 1 or abs(lat) + math.degrees(a) >= 90:
                return False                     # the circle reaches a pole
            dlon, dlat = math.degrees(math.asin(x)), math.degrees(a)
            W, E, S, N = lon - dlon, lon + dlon, lat - dlat, lat + dlat
        w, e, s, n = big.bbox
        return w <= W and E <= e and s <= S and N <= n
    if small.circle is not None:
        if big.circle == small.circle:
            return True
        lon, lat, r = small.circle
        rest = big.circle[2] - r
        return rest > 0 and bool(Area(circle=(*big.circle[:2], rest)).inside(lon, lat))
    x, y = np.linspace(W, E, 200), np.linspace(S, N, 200)     # the four sides of the box
    return bool(big.inside(x, S).all() and big.inside(x, N).all()
                and big.inside(W, y).all() and big.inside(E, y).all())


def saved_files(folders):
    """The finished area files in the folders: [(path, source file, area)]. Files that
    cannot be read are left out."""
    out, seen = [], set()
    for folder in folders:
        folder = os.path.abspath(folder)
        if os.path.normcase(folder) in seen or not os.path.isdir(folder):
            continue
        seen.add(os.path.normcase(folder))
        for name in sorted(os.listdir(folder)):
            if not name.lower().endswith(".nc"):
                continue
            path = os.path.join(folder, name)
            try:
                with h5py.File(path, "r") as f:
                    src, text = (v.decode() if isinstance(v, bytes) else str(v)
                                 for v in (f.attrs["source_file"], f.attrs["area"]))
            except Exception:                    # damaged, or not a file of this program
                continue
            area = read_area(text)
            if area:
                out.append((path, src, area))
    return out


def good_channels(path, inst, chans):
    """Those of the channels that the file holds complete (every value is read)."""
    good = []
    try:
        with h5py.File(path, "r") as f:
            for name in chans:
                ch = inst["channels"][name]
                names = [f"Tb_Ch{ch}V", f"Tb_Ch{ch}H", f"Latitude_P{ch}", f"Longitude_P{ch}"]
                if inst["name"] == "GMI" and GMI_S1[ch][1] is None:
                    del names[1]                 # GMI has no 23.8 GHz H
                try:
                    shapes = {f[n][()].shape for n in names}
                except Exception:                # not in the file, or damaged
                    continue
                if len(shapes) == 1 and 0 not in shapes.pop():
                    good.append(name)
    except Exception:
        pass
    return good


def already_there(inst, p, area, chans, saved):
    """{channel: path} for the channels of this pass that are saved for the same or a larger
    area. saved: from saved_files()."""
    try:
        src = os.path.basename(remote_path(inst, p))
    except GetError:                             # bad name: reported when the pass is read
        return {}
    area = read_area(area.text()) or area        # rounded as in the files
    found = []
    for path, name, big in saved:
        if name != src or not holds(big, area):
            continue
        if inst["name"] == "GMI":                # one file can hold two passes: A or D in the name
            m = re.search(r"_([AD])(?:_\d+)?\.nc$", os.path.basename(path))
            if not m or m[1] != p["dir"]:
                continue
        found.append((path, good_channels(path, inst, chans)))
    have = {}
    for path, good in sorted(found, key=lambda x: -len(x[1])):    # as few files as possible
        for name in good:
            have.setdefault(name, path)
    return {c: have[c] for c in chans if c in have}


def have_text(have):
    """[(channels, file name)] for messages, one entry per file."""
    files = {}
    for name, path in have.items():
        files.setdefault(path, []).append(name)
    return [(", ".join(names), os.path.basename(path)) for path, names in files.items()]


def read_pass(sftp, inst, p, area, chans, min_cover, max_mb):
    """Read one pass over SFTP. Returns ("no_pixel" | "low_cover", text) or
    ("ok", data needed by write_pass)."""
    path = remote_path(inst, p)
    amsr2, gmi = inst["name"] == "AMSR2", inst["name"] == "GMI"
    time_of = amsr2_map.scan_time if amsr2 else gmi_map.scan_time if gmi else scan_time
    try:
        size = sftp.size(path)
        handle = sftp.open(path)
    except FileNotFoundError as e:
        raise GetError("not_found", f"{path}: {e}") from None
    rf = RemoteFile(sftp, handle, size or 0, max_mb * 1e6)
    try:
        with h5py.File(rf, "r") as f:
            blk = (amsr2_block(f, area, p) if amsr2 else gmi_block(f, area, p) if gmi
                   else find_block(f, area))
            if blk is None:
                return "no_pixel", "no pixel in the area"
            rows, cols, lat23, lon23 = blk
            geo = coverage(area, lon23, lat23, np.isfinite(lat23))
            if geo * 100 < min_cover:
                return "low_cover", f"the swath covers {geo:.0%} of the area"
            d2 = km_xy(lon23, lat23, area.centre)
            d2 = d2[0] ** 2 + d2[1] ** 2
            when = time_of(f, rows.start + int(np.unravel_index(np.nanargmin(d2), d2.shape)[0]))
            times = [time_of(f, r) for r in range(rows.start, rows.stop)]
            data, cover = {}, {}
            for name in chans:
                ch = inst["channels"][name]
                lat, lon = (lat23, lon23) if gmi else (amsr2_coords if amsr2 else coords)(f, ch, rows, cols)
                tb = {}
                for pol in ("V", "H"):
                    t = (amsr2_tb(f, ch, pol, rows, cols) if amsr2 else
                         gmi_tb(f, ch, pol, rows, cols) if gmi else
                         scaled(need(f, f"Tb_Ch{ch}{pol}"), rows, cols_for(ch, cols)))
                    if t is None:                # GMI has no 23.8 GHz H
                        tb[pol] = None
                        continue
                    if t.shape != lat.shape:
                        raise GetError("bad_file", f"Tb_Ch{ch}{pol} {t.shape} vs positions {lat.shape}")
                    rfi = (None if amsr2 else gmi_rfi(f, ch, rows, cols) if gmi
                           else rfi_mask(f, ch, pol, rows, cols))
                    if rfi is not None and rfi.any():
                        t[rfi] = np.nan
                        print(f"  {name} GHz {pol}: {int(rfi.sum())} pixels with radio interference left out")
                    tb[pol] = t
                data[name] = (ch, lat, lon, tb["V"], tb["H"])
                valid = np.isfinite(tb["V"])
                if tb["H"] is not None:
                    valid &= np.isfinite(tb["H"])
                cover[name] = coverage(area, lon, lat, valid)
    except GetError:
        raise
    except SystemExit as e:                     # need(): a variable is missing
        raise GetError("bad_file", str(e)) from None
    except Exception as e:
        if isinstance(rf.error, GetError):      # traffic limit, kept by RemoteFile
            raise rf.error from None
        if rf.error is not None or not sftp.alive():
            raise                                # connection problem: run() decides
        raise GetError("bad_file", f"{type(e).__name__}: {e}") from None
    finally:
        try:
            if sftp.alive():
                sftp.close(handle)
        except Exception:
            pass
    if not any(area.inside(lon, lat).any() for _, lat, lon, _, _ in data.values()):
        return "no_pixel", "no pixel centre inside the area (very small area)"
    print("  valid data cover: " + ", ".join(f"{k} GHz {v:.0%}" for k, v in cover.items()))
    low = min(cover.values())
    if low * 100 < min_cover:
        return "low_cover", "valid data cover " + ", ".join(f"{k} GHz {v:.0%}" for k, v in cover.items())
    return "ok", dict(src=os.path.basename(path), when=when, times=times, rows=rows, cols=cols,
                      data=data, cover=cover, low=low)


def write_pass(r, p, area, out_dir, inst):
    """Write the .nc and the .txt files of one pass. Each file is written under a
    .part name and gets its real name only when all are complete; never overwrites. The .nc
    comes last: it marks the pass as downloaded. If a name cannot be given, all go away again."""
    rows, cols, data, cover, times = r["rows"], r["cols"], r["data"], r["cover"], r["times"]
    # keep only the scans and pixels with a pixel inside the area
    keep_r, keep_c = np.zeros(rows.stop - rows.start, bool), np.zeros(cols.stop - cols.start, bool)
    for ch, lat, lon, v, h in data.values():
        ins = area.inside(lon, lat)
        keep_r |= ins.any(axis=1)
        c = ins.any(axis=0)
        keep_c |= c.reshape(-1, 2).any(axis=1) if c.size == 2 * keep_c.size else c
    rr, cc = np.where(keep_r)[0], np.where(keep_c)[0]
    r_sl, c_sl = slice(rr[0], rr[-1] + 1), slice(cc[0], cc[-1] + 1)
    scans = np.arange(rows.start, rows.stop)[r_sl]
    pixels = np.arange(cols.start, cols.stop)[c_sl]
    times = times[r_sl]

    when = r["when"] or p["t"]
    endings = [".nc"] + [f"_{k}.txt" for k in data]
    stem = free_stem(os.path.join(out_dir, f"{inst['name'].lower()}_{when:%Y%m%d_%H%M}_{p['dir']}"), endings)
    parts, named = [], []
    try:
        part = stem + ".nc.part"
        parts.append(part)
        with h5py.File(part, "x") as g:              # "x": never overwrite
            g.attrs["title"] = f"{inst['name']} L1B brightness temperatures over the area"
            g.attrs["source_file"] = r["src"]
            g.attrs["area"] = area.text()
            g.attrs["coverage_percent"] = round(r["low"] * 100, 1)
            g.attrs["created_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            dims = {"scan": scans, "pixel": pixels}
            if any(d[1].shape[1] != keep_c.size for d in data.values()):
                dims["pixel89"] = np.arange(2 * pixels[0], 2 * pixels[-1] + 2)
            for dname, vals in dims.items():
                g.create_dataset(dname, data=vals.astype("i4"))
                g[dname].make_scale(dname)
                g[dname].attrs["long_name"] = f"{dname} number in the source file"
            secs = np.array([(t.replace(tzinfo=timezone.utc).timestamp() if t else np.nan)
                             for t in times])
            g.create_dataset("scan_time", data=secs)
            g["scan_time"].attrs["units"] = "seconds since 1970-01-01 00:00:00 UTC"
            g["scan_time"].dims[0].attach_scale(g["scan"])
            for name, (ch, lat, lon, v, h) in data.items():
                is89 = lat.shape[1] != keep_c.size
                cs = slice(2 * c_sl.start, 2 * c_sl.stop) if is89 else c_sl
                for vname, arr, units in ((f"Tb_Ch{ch}V", v, "K"), (f"Tb_Ch{ch}H", h, "K"),
                                          (f"Latitude_P{ch}", lat, "degrees_north"),
                                          (f"Longitude_P{ch}", lon, "degrees_east")):
                    if arr is None:              # GMI has no 23.8 GHz H
                        continue
                    ds = g.create_dataset(vname, data=arr[r_sl, cs].astype("f4"),
                                          compression="gzip", compression_opts=4)
                    ds.attrs["units"] = units
                    if vname.startswith("Tb"):
                        ds.attrs["long_name"] = f"brightness temperature {name} GHz {vname[-1]}"
                    ds.dims[0].attach_scale(g["scan"])
                    ds.dims[1].attach_scale(g["pixel89" if is89 else "pixel"])

        for name, (ch, lat, lon, v, h) in data.items():
            is89 = lat.shape[1] != keep_c.size
            cs = slice(2 * c_sl.start, 2 * c_sl.stop) if is89 else c_sl
            pix = np.arange(2 * cols.start, 2 * cols.stop)[cs] if is89 else pixels
            la, lo, vv = lat[r_sl, cs], lon[r_sl, cs], v[r_sl, cs]
            hh = None if h is None else h[r_sl, cs]
            ins = area.inside(lo, la)
            part = f"{stem}_{name}.txt.part"
            parts.append(part)
            with open(part, "x", encoding="utf-8", newline="\n") as fh:
                fh.write(f"# {inst['name']} L1B  {r['src']}\n")
                fh.write(f"# {name} GHz; area: {area.text()}; covered {cover[name] * 100:.0f} %\n")
                fh.write(f"# Tb in K, nan = {inst['missing']}\n")
                fh.write("scan pixel time_utc lat lon Tb_V" + ("" if hh is None else " Tb_H") + "\n")
                for i, j in zip(*np.where(ins)):
                    t = times[i].strftime("%Y-%m-%dT%H:%M:%S") if times[i] else "nan"
                    fh.write(f"{scans[i]:5d} {pix[j]:4d} {t} {la[i, j]:9.4f} {lo[i, j]:9.4f} "
                             f"{vv[i, j]:7.2f}" + ("" if hh is None else f" {hh[i, j]:7.2f}") + "\n")
        for part in parts[1:] + parts[:1]:            # all complete: give the real names
            final = part[:-len(".part")]
            if os.path.exists(final):
                raise FileExistsError(final)
            os.rename(part, final)
            named.append(final)
        return named[-1:] + named[:-1]                # the .nc first
    except Exception as e:
        for part in parts + named:                    # only files of this run
            try:
                os.remove(part)
            except OSError:
                pass
        raise GetError("write", f"{type(e).__name__}: {e}") from None


# -------------------------------------------------------------- run

def _there(inst, p, have):
    """Record of a pass whose channels are all saved already."""
    print(f"{p['t']:%Y-%m-%d %H:%M} {pass_name(inst, p).strip()}  already there: "
          + ", ".join(name for _, name in have_text(have)), flush=True)
    return {"pass": p, "status": "have", "kind": "", "detail": "", "files": [], "have": have}


def run(user, key, area, chans, min_cover, passes, inst=INSTRUMENTS["AMSR3"], out_dir=None,
        tries=3, wait=120, debug=False, host=HOST, port=22, host_key=HOST_KEY,
        max_mb=MAX_PASS_MB, job=None):
    """Download the area of every pass in `passes`. job: a Job, if another thread may stop it;
    then the finished passes stay, the pass being read leaves no file, and "left" in the summary
    is the number of passes not downloaded.
    Returns a summary: {"files": [...], "passes": [{"pass", "status", "kind", "detail",
    "files", "have"}], "mb": ..., "login": True if the server was used}; status is "written",
    "have" (all channels already saved: not downloaded), "skipped" (kind no_pixel / low_cover)
    or "failed" (kind = reason code). "have" of a pass = {channel: file} already saved. If the connection is lost and a new login fails, the
    remaining passes are "failed" too. Raises GetError if nothing can be done at all
    (first login fails, key refused, unknown server key ...)."""
    out = {"files": [], "passes": [], "mb": 0.0, "login": False, "left": 0}
    job = job or Job()
    if not passes:
        print("No pass to download.")
        return out
    out_dir = out_dir or inst["out"]
    saved = saved_files([out_dir, inst["out"]])
    haves = [already_there(inst, p, area, chans, saved) for p in passes]
    if all(len(h) == len(set(chans)) for h in haves):         # nothing to download: no login
        for p, have in zip(passes, haves):
            out["passes"].append(_there(inst, p, have))
        print(f"Done: all {len(passes)} passes are already there. Nothing downloaded.", flush=True)
        return out
    check_inputs(user, key)
    if host_key:
        check_host_key(host, port, host_key)
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as e:
        raise GetError("write", f"{out_dir}: {e}") from None
    cmd = ssh_command(user, key, host, port, debug)
    t0, got = time.time(), 0
    lost, s = None, None                         # lost: GetError of a later login that failed
    try:
        s = connect(cmd, tries, wait, debug, job)
        out["login"] = True
    except GetError:
        if not job.cancelled():
            raise
    try:
        for i, (p, have) in enumerate(zip(passes, haves), 1):
            todo = [c for c in chans if c not in have]
            if not todo:
                out["passes"].append(_there(inst, p, have))
                continue
            if job.cancelled():
                out["left"] += 1
                continue
            print(f"[{i}/{len(passes)}] {p['t']:%Y-%m-%d %H:%M} "
                  f"{pass_name(inst, p).strip()}  {p['id']}", flush=True)
            b0, n0, ta = s.nbytes, s.nreads, time.time()
            rec = {"pass": p, "status": "failed", "kind": "other", "detail": "", "files": [],
                   "have": have}
            for names, name in have_text(have):
                print(f"  {names} GHz already there: {name}")
            if lost:
                rec.update(kind=lost.kind, detail="not tried: no connection any more")
                out["passes"].append(rec)
                print("  not tried: no connection any more", flush=True)
                continue
            for attempt in (1, 2):
                try:
                    if not s.alive():                   # lost before: log in again
                        got += s.nbytes
                        s.nbytes = s.nreads = b0 = n0 = 0
                        s.quit()
                        try:
                            s = connect(cmd, tries, wait, debug, job)
                        except GetError as e:
                            lost = e
                            raise
                    status, r = read_pass(s, inst, p, area, todo, min_cover, max_mb)
                    if status == "ok":
                        rec.update(status="written", kind="", files=write_pass(r, p, area, out_dir, inst))
                        print("  written " + ", ".join(os.path.basename(x) for x in rec["files"]))
                    else:
                        rec.update(status="skipped", kind=status, detail=r)
                        print(f"  {r} - skipped")
                    break
                except GetError as e:
                    if job.cancelled():
                        break
                    rec.update(kind=e.kind, detail=e.detail)
                    print(f"  FAILED: {why(e.kind)}", flush=True)
                    break
                except Exception as e:                  # connection lost during the pass
                    if job.cancelled():
                        break
                    rec.update(kind="server_cut" if not s.timed_out else "timeout",
                               detail="\n".join([f"{type(e).__name__}: {e}"] + list(s.said)[-5:]))
                    print(f"  FAILED: {type(e).__name__}: {e}", flush=True)
                    s.drop()                            # never go on with a doubtful connection
            if job.cancelled() and rec["status"] == "failed":     # stopped in this pass
                out["left"] += 1
                continue
            out["passes"].append(rec)
            out["files"] += rec["files"]
            print(f"  read {(s.nbytes - b0) / 1e6:.2f} MB in {s.nreads - n0} pieces, "
                  f"{time.time() - ta:.0f} s", flush=True)
    finally:
        if s:
            got += s.nbytes
            s.quit()
        out["mb"] = got / 1e6
    n = {k: sum(r["status"] == k for r in out["passes"]) for k in ("written", "have", "skipped", "failed")}
    if out["left"]:
        print(f"Cancelled: {out['left']} passes not downloaded.")
    print(f"Done: {n['written']} written, {n['have']} already there, {n['skipped']} skipped, {n['failed']} failed "
          f"of {len(passes)} passes; {len(out['files'])} files in {out_dir}; "
          f"read {out['mb']:.2f} MB in {time.time() - t0:.0f} s. Nothing overwritten.", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--inst", choices=list(INSTRUMENTS), default="AMSR3",
                    help="instrument (default AMSR3)")
    ap.add_argument("--user", help="G-Portal user name")
    ap.add_argument("--key", help="path to the private key (read only by ssh)")
    ap.add_argument("--start", required=True, help="first day, UTC (YYYY-MM-DD)")
    ap.add_argument("--end", help="last day, UTC (default = first day)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--box", nargs=4, type=float, metavar=("W", "E", "S", "N"),
                   help="area box, degrees (default Kara-Bogaz-Gol)")
    g.add_argument("--circle", nargs=3, type=float, metavar=("LON", "LAT", "KM"),
                   help="area circle: centre (degrees) and radius (km)")
    ap.add_argument("--channels", nargs="+", metavar="GHZ",
                    help="frequencies, GHz (default 23.8 and 36.42 for AMSR3, 36.5 for AMSR2, "
                         "36.64 for GMI): "
                         + "; ".join(f"{k}: {' '.join(v['channels'])}" for k, v in INSTRUMENTS.items()))
    ap.add_argument("--min-cover", type=float, default=90,
                    help="smallest part of the area with valid data, %% (5-100, default 90)")
    ap.add_argument("--out-dir", help="default data/amsr3_subsets, data/amsr2_subsets or data/gmi_subsets")
    ap.add_argument("--search-only", action="store_true", help="list the passes and stop (no login)")
    ap.add_argument("--tries", type=int, default=3, help="connection tries (default 3)")
    ap.add_argument("--wait", type=int, default=120, help="seconds between tries (default 120)")
    ap.add_argument("--max-mb", type=float, default=MAX_PASS_MB,
                    help=f"stop a pass that needs more than this, MB (default {MAX_PASS_MB})")
    ap.add_argument("--debug", action="store_true", help="let ssh print its connection steps")
    a = ap.parse_args()

    inst = INSTRUMENTS[a.inst]
    chans = list(dict.fromkeys(a.channels or inst["default"]))
    unknown = [c for c in chans if c not in inst["channels"]]
    if unknown:
        sys.exit(f"{a.inst} has no channel {', '.join(unknown)}; choose from: {' '.join(inst['channels'])}")
    if not 5 <= a.min_cover <= 100:
        sys.exit("--min-cover must be 5-100")
    if a.tries < 1 or a.wait < 0 or a.max_mb <= 0:
        sys.exit("--tries must be 1 or more, --wait 0 or more, --max-mb above 0")
    try:
        area = Area(circle=a.circle) if a.circle else Area(box=a.box or KBG_BOX)
        if not area.one_box():
            raise ValueError(coincidence.NO_BOX)
    except ValueError as e:
        sys.exit(str(e))
    day = lambda s: datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    try:
        start = day(a.start)
        end = day(a.end or a.start) + timedelta(days=1)
    except ValueError:
        sys.exit("dates must look like 2025-09-18")
    if end <= start:
        sys.exit("--end is before --start")
    try:
        passes = find_passes(inst, area, start, end)
        if a.search_only:
            return
        if not (a.user and a.key):
            sys.exit("--user and --key are needed to download (or use --search-only)")
        res = run(a.user, a.key, area, chans, a.min_cover, passes, inst, a.out_dir,
                  a.tries, a.wait, a.debug, max_mb=a.max_mb)
    except GetError as e:
        sys.exit(f"\nSTOPPED: {why(e.kind)}\n\nTechnical details:\n{e.detail}")
    failed = [r for r in res["passes"] if r["status"] == "failed"]
    if failed:
        print(f"\n{len(failed)} passes failed:")
        for r in failed:
            print(f"  {r['pass']['t']:%Y-%m-%d %H:%M}  {why(r['kind'])}\n      {r['detail']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
