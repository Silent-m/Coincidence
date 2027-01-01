"""Download Meteosat infrared images (0 degree service), only one channel over an area.

Source: EUMETSAT Data Store, "High Rate SEVIRI Level 1.5 Image Data - MSG - 0 degree". A whole
image is about 140 MB, so EUMETSAT's Data Tailor first cuts out the channel IR 10.8 um and the
area; only this part (about 1-2 MB) is downloaded. One image every 15 minutes, about 3 km below
the satellite. Its use: clouds over the Atlantic, Europe and Africa, which Himawari-9 does not see.

The image made nearest to the given time over the area is taken. The real size is shown before
the download, and the program asks; --yes answers for you. Nothing is downloaded twice, but a saved
file that cannot be read does not count as downloaded.

Needs a free EUMETSAT account. The key and the secret (https://api.eumetsat.int/api-key/) are
asked at run time. They are kept only if "Remember keys and passwords on this computer" is ticked
in the interface (see logins.py).

Example (from the project folder; times are UTC):
  python meteosat_get.py --time "2026-10-14 04:24" --box -58 8 48 70

--box W E S N in degrees; west is minus.
Output: data/meteosat/<satellite>_<start of the image>_IR_108_W.._E.._S.._N...nat. A file that
is already there is never replaced.
Credit to show with the data: copyright (year) EUMETSAT.
"""
import argparse
import datetime as dt
import getpass
import glob
import json
import math
import os
import sys
import time

import requests

import cyclone_map
import logins
import paths

API = "https://api.eumetsat.int"
COLLECTION = "EO:EUM:DAT:MSG:HRSEVIRI"
UTC = dt.timezone.utc
TIMEOUT = 120
WAIT = 45 * 60                                   # seconds to wait for the cut
PAUSE = 15                                       # seconds before asking again when the server did not answer
_used = []                                       # the key and the secret of this run, for a new pass


class Failed(Exception):
    """This image could not be downloaded; the text says why."""


def utc_time(text):
    return dt.datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


def answer(r, doing):
    """The answer of the server if it is good."""
    if r.status_code >= 400:
        text = " ".join(r.text.split())[:500]
        raise Failed(f"{doing}: the server answered {r.status_code} {r.reason}. {text}")
    return r


def ask(url, headers, **more):
    """The answer of the server to one question, or None if it did not answer or is busy (5xx).
    If the pass has run out (401), a new one is put into headers and the question is asked once more."""
    try:
        r = requests.get(url, headers=headers, timeout=TIMEOUT, **more)
        if r.status_code == 401 and renew(headers):
            r.close()
            r = requests.get(url, headers=headers, timeout=TIMEOUT, **more)
    except (requests.ConnectionError, requests.Timeout, Failed):      # Failed: no new pass, server busy
        return None
    if r.status_code >= 500:
        r.close()
        return None
    return r


def find_image(when, lon, lat):
    """(name, start) of the image made nearest to this time at this place, or None. No login."""
    half = dt.timedelta(minutes=30)
    r = answer(requests.get(f"{API}/data/search-products/1.0.0/os", timeout=TIMEOUT, params={
        "format": "json", "pi": COLLECTION, "c": 20, "dtstart": f"{when - half:%Y-%m-%dT%H:%M:%SZ}",
        "dtend": f"{when + half:%Y-%m-%dT%H:%M:%SZ}"}), "search")
    found = []
    for image in r.json()["features"]:
        start = dt.datetime.fromisoformat(image["properties"]["date"].split("/")[0].replace("Z", "+00:00"))
        here = cyclone_map.meteosat_time(lon, lat, start.timestamp())
        found.append((abs(here - when.timestamp()), image["id"], start))
    if not found or min(found)[0] > cyclone_map.MAX_AGE["clouds"]:
        return None
    return min(found)[1:]


def saved(name, start, box):
    """Path of a saved file of this image that covers the box and can be read, or None."""
    for p in glob.glob(os.path.join(glob.escape(paths.folder("meteosat")), "MSG*.nat")):
        m = cyclone_map.METEOSAT_NAME.search(p)
        if m and m[1] == name[:4] and m[2] == f"{start:%Y%m%dT%H%M%S}":
            w, e, s, n = map(int, m.groups()[2:])
            if w <= box[0] and e >= box[1] and s <= box[2] and n >= box[3]:
                try:
                    cyclone_map.read_meteosat(p)
                    return p
                except cyclone_map.BROKEN as e:
                    print(f"  {os.path.basename(p)}  cannot be read, not counted: {type(e).__name__}: {e}")
    return None


def get_token(key, secret):
    """A pass for one hour, or None if the key or the secret is refused."""
    r = requests.post(f"{API}/token", auth=(key, secret), timeout=TIMEOUT,
                      data={"grant_type": "client_credentials", "validity_period": 3600})
    if r.status_code in (400, 401, 403):
        return None
    return answer(r, "login").json()["access_token"]


def renew(headers):
    """Put a new pass into headers. Returns False if there is no key or it is refused."""
    token = get_token(*_used) if _used else None
    if token:
        print("  new EUMETSAT pass (the old one had run out)")
        headers["Authorization"] = f"Bearer {token}"
    return bool(token)


def login():
    """The kept key and secret, or those typed now. Returns the headers for the requests."""
    kept = logins.use("eumetsat")
    if kept:
        token = get_token(*kept)
        if token:
            _used[:] = kept
            return {"Authorization": f"Bearer {token}"}
        print("The saved EUMETSAT key was refused.")
    if not sys.stdin or not sys.stdin.isatty():
        raise Failed("EUMETSAT authentication failed: no saved key that works, and none can be typed here")
    print("EUMETSAT key and secret: https://api.eumetsat.int/api-key/")
    key = input("Consumer key: ").strip()
    secret = getpass.getpass("Consumer secret (not shown while you type): ").strip()
    token = get_token(key, secret)
    if not token:
        raise Failed("EUMETSAT authentication failed: the key or the secret was refused")
    _used[:] = key, secret
    if logins.remembered():
        print("Key and secret saved in the Windows Credential Manager." if logins.save("eumetsat", key, secret)
              else "Windows did not save the key and the secret; they will be asked again.")
    return {"Authorization": f"Bearer {token}"}


def order(headers, name, box):
    """Ask EUMETSAT to cut out the channel and the area. Returns the number of the order."""
    west, east, south, north = box
    chain = {"product": "HRSEVIRI", "format": "msgnative", "filter": {"bands": ["channel_9"]},
             "roi": {"NSWE": [north, south, west, east]}}
    print("  sending the order")                 # gui.py reads this line: now "Cancel" waits for the order number
    time.sleep(0.5)                              # a "Cancel" at this moment still comes before the order
    r = requests.post(f"{API}/epcs/customisations", headers=headers, timeout=TIMEOUT,
                      params={"access_token": headers["Authorization"].split()[1]},
                      files={"product_paths": f"{API}/data/download/1.0.0/collections/"
                                              f"{requests.utils.quote(COLLECTION, safe='')}/products/{name}",
                             "chain_config": json.dumps(chain)})
    if r.status_code == 400:                     # say which formats the server knows: a wrong name is refused here
        known = requests.get(f"{API}/epcs/formats", headers=headers, timeout=TIMEOUT, params={"product": "HRSEVIRI"})
        if known.ok:
            print("  formats EUMETSAT offers: " + ", ".join(str(k.get("id")) for k in known.json().get("data", [])))
    return answer(r, "order").json()["data"][0]


def wait(headers, job):
    """Wait until the cut is ready. Returns the names of its files on the server."""
    last, end = None, time.time() + WAIT
    while time.time() < end:
        r = ask(f"{API}/epcs/customisations/{job}", headers)
        if r is None:
            print("  EUMETSAT did not answer; asking again")
            time.sleep(PAUSE)
            continue
        state = answer(r, "order").json()[job]
        if state["status"] != last:
            last = state["status"]
            print(f"  EUMETSAT: {last}")
        if last == "DONE":
            return state["output_products"]
        if last in ("FAILED", "KILLED"):
            log = requests.get(f"{API}/epcs/customisations/{job}/log", headers=headers, timeout=TIMEOUT)
            text = log.json().get("log_content", "") if log.ok else ""
            raise Failed("EUMETSAT could not cut the image\n" + "\n".join(text.splitlines()[-12:]))
        time.sleep(5)
    raise Failed(f"the cut was not ready after {WAIT // 60} minutes; try again later")


def forget(headers, job):
    """Delete the finished order on the server: the space for orders there is limited.
    Returns False if the server refused or did not answer."""
    r = None
    try:
        for _ in range(2):                       # a second time only with a new pass
            r = requests.patch(f"{API}/epcs/customisations/delete", headers=headers, timeout=TIMEOUT,
                               json={"uuids": [job]})
            if r.status_code != 401 or not renew(headers):
                break
    except (requests.RequestException, Failed):
        return False
    return r.ok


def listed(headers, job):
    """Is the order still in the list on the server? None if the server did not answer."""
    r = ask(f"{API}/epcs/customisations", headers)
    return None if r is None else job in [o["id"] for o in answer(r, "orders").json()["data"]]


def stop(headers, job):
    """Stop and delete an order that EUMETSAT may still be working on. While it is cutting, it may refuse:
    ask again until the order has been out of the list for a minute."""
    end, gone = time.time() + WAIT, None
    while time.time() < end:
        there = listed(headers, job)
        if there is False:
            gone = gone or time.time()
            if time.time() - gone >= 60:
                return
        elif there:
            gone = None
            try:                                 # an order that has ended cannot be stopped: no harm
                requests.put(f"{API}/epcs/customisations/{job}", headers=headers, timeout=TIMEOUT,
                             json={"status": "killed"})
            except requests.RequestException:
                pass
            forget(headers, job)
        time.sleep(10)
    raise Failed(f"order {job} is still there after {WAIT // 60} minutes")


def note(job):
    """Path of the note that says: this order is still at EUMETSAT. gui.py looks for these notes."""
    return paths.new(f"meteosat_order_{job}.txt", "meteosat")


def keep_note(job):
    """Write the note, if it is not there yet."""
    try:
        with open(note(job), "x", encoding="utf-8") as f:
            f.write(f"The Meteosat order {job} was not deleted at EUMETSAT, where the space for orders is limited.\n"
                    "The Cyclone tab has a button for it. By hand, from the project folder:\n"
                    f"  python meteosat_get.py --forget={job}\n"
                    "This note is removed when the order is gone.\n")
    except OSError:                              # it is there already, or the folder cannot be written
        pass


def stop_or_note(job, headers=None):
    """Stop and delete the order; the note stays as long as this has not worked. Returns what went wrong, or None."""
    try:
        stop(headers or login(), job)
    except (Failed, OSError, KeyError, ValueError) as e:
        keep_note(job)
        return str(e)
    if os.path.exists(note(job)):
        os.remove(note(job))
    return None


def tidy(headers, job, ready):
    """Delete the order at the end of a run, good or bad. ready: EUMETSAT had finished it."""
    try:
        print("  deleting the order at EUMETSAT")
    except OSError:                              # nobody reads any more: "Exit" came before the order number
        sys.stdout = sys.stderr = open(os.devnull, "w")
        stop_or_note(job, headers)
        return
    gone = forget(headers, job)
    if gone and not ready:                       # while EUMETSAT is cutting, it may say yes and keep the order
        try:
            gone = listed(headers, job) is False
        except (Failed, KeyError, ValueError):
            gone = False
    if not gone:
        keep_note(job)
        print(f"  the order was not deleted; see {note(job)}")


def open_file(headers, output):
    """Start the download of a finished cut; up to 3 tries."""
    for left in (2, 1, 0):
        r = ask(f"{API}/epcs/download", headers, stream=True, params={"path": output})
        if r is not None:
            return answer(r, "download")
        if left:
            print("  EUMETSAT did not answer; trying again")
            time.sleep(PAUSE)
    raise Failed("download: EUMETSAT did not answer, 3 tries")


def free_name(path):
    """path, or path with _2, _3 ... if a file of that name exists."""
    stem, ext = os.path.splitext(path)
    n, name = 2, path
    while os.path.exists(name):
        name, n = f"{stem}_{n}{ext}", n + 1
    return name


def download(headers, output, out, size, max_mb):
    """Download to a .part file, check it, then give it its real name."""
    part, got = free_name(out + ".part"), 0
    with open_file(headers, output) as r, open(part, "xb") as f:
        for block in r.iter_content(1 << 16):
            got += len(block)
            if got > max_mb * 1e6:
                raise Failed(f"not downloaded: larger than {max_mb:g} MB (--max-mb); the beginning is kept as {part}")
            f.write(block)
    if size is not None and got != size:
        raise Failed(f"the file is not complete; it is kept as {part}")
    try:
        cyclone_map.read_meteosat(part)
    except cyclone_map.BROKEN as e:
        raise Failed(f"the file cannot be read ({type(e).__name__}: {e}); it is kept as {part}") from e
    out = free_name(out)
    os.rename(part, out)
    print(f"Written: {out} ({got / 1e6:.2f} MB)")


def agreed(yes):
    if yes:
        return True
    try:
        return input("Download? (yes / no): ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def get_image(headers, name, start, box, max_mb, yes):
    job, ready = order(headers, name, box), False
    try:
        print(f"  order number: {job}")          # gui.py reads this line: "Cancel" there deletes the order
        print("  ordered; EUMETSAT cuts out one channel and the area (usually a few minutes)")
        outputs = [o for o in wait(headers, job) if o.lower().endswith(".nat")]
        ready = True
        if len(outputs) != 1:
            raise Failed(f"EUMETSAT prepared {len(outputs)} files of the expected kind, not 1; nothing downloaded")
        with open_file(headers, outputs[0]) as r:              # only the size is read here
            length = r.headers.get("Content-Length", "")
            size = int(length) if length.isdigit() and "Content-Encoding" not in r.headers else None
        if size is None:
            print(f"To download: 1 files, size not told by the server (stops at {max_mb:g} MB)")
        else:
            print(f"To download: 1 files, {size / 1e6:.2f} MB")
            if size > max_mb * 1e6:
                raise Failed(f"not downloaded: larger than {max_mb:g} MB (--max-mb)")
        if not agreed(yes):
            print("Not downloaded.")
            return
        file = "{}_{:%Y%m%dT%H%M%S}Z_IR_108_W{}_E{}_S{}_N{}.nat".format(name[:4], start, *box)
        download(headers, outputs[0], paths.new(file, "meteosat"), size, max_mb)
    finally:
        tidy(headers, job, ready)


def main():
    ap = argparse.ArgumentParser(description="Download one infrared channel of Meteosat over an area.")
    ap.add_argument("--time", nargs="+", type=utc_time, metavar='"YYYY-MM-DD HH:MM"',
                    help="time over the area, UTC; one or more")
    ap.add_argument("--box", nargs=4, type=float, metavar=("W", "E", "S", "N"))
    ap.add_argument("--max-mb", type=float, default=5, help="stop if an image is larger (default 5)")
    ap.add_argument("--yes", action="store_true", help="download without asking")
    ap.add_argument("--dry-run", action="store_true", help="show the images found and stop; no login")
    ap.add_argument("--forget", metavar="ORDER", help="only stop and delete this order at EUMETSAT; no download")
    a = ap.parse_args()
    if a.forget:
        why = stop_or_note(a.forget)
        sys.exit(f"The order was not deleted: {why}" if why else 0)
    if not a.time or not a.box:
        ap.error("--time and --box are needed")
    W, E, S, N = a.box
    if not (-90 <= W < E <= 90 and -90 <= S < N <= 90):
        ap.error("--box: W E S N, with W < E and S < N; Meteosat sees at most 80 degrees each way")
    box = [math.floor(W), math.ceil(E), math.floor(S), math.ceil(N)]
    middle = (W + E) / 2, (S + N) / 2
    if cyclone_map.meteosat_time(*middle, 0) is None:
        ap.error("--box: Meteosat does not see the middle of this area")

    failed, missing, todo = 0, 0, {}
    try:
        for when in sorted(set(a.time)):
            image = find_image(when, *middle)
            if image is None:
                missing += 1
                print(f"{when:%Y-%m-%d %H:%M}  no image within 30 minutes")
                continue
            name, start = image
            print(f"{when:%Y-%m-%d %H:%M}  {name}  (started {start:%H:%M} UTC)")
            there = saved(name, start, box)
            if there:
                print(f"  {os.path.basename(there)}  already there, not downloaded again")
            else:
                todo[name] = start
        if todo and not a.dry_run:
            headers = login()
            for name, start in todo.items():
                print(name)
                try:
                    get_image(headers, name, start, box, a.max_mb, a.yes)
                except Failed as e:
                    failed += 1
                    print(f"  FAILED: {e}")
    except (Failed, OSError, KeyError, ValueError) as e:       # requests' errors are OSErrors
        sys.exit(f"Meteosat download failed: {e}")
    if failed:
        sys.exit(f"{failed} image(s) not downloaded.")
    if missing:
        sys.exit(f"{missing} file(s) not found.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Stopped.")
