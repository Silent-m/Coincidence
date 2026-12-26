"""Download Himawari-9 infrared images: only the strips of the full image that are needed.

Source: NOAA open data on Amazon (bucket noaa-himawari9), files made by JMA. No account.
One image every 10 minutes, cut into 10 strips from north to south. Band 13 (10.4 um) gives
the temperature of what the satellite sees: for thick cloud this is close to the temperature
of the cloud top; thin cloud reads too warm.

Strip 1 is the part north of about 48 N, strip 2 is about 33-48 N (near 140-170 E; a little
further north towards the edges of the image). A strip is 1-3 MB. The sizes are checked
before the download starts.

Example (from the project folder; times are UTC):
  python himawari_get.py --time "2026-11-29 14:30" "2026-11-30 00:20" --strips 1 2

Output: data/himawari/<original name>.DAT.bz2. A file that is already there is not
downloaded again and never replaced.
"""
import argparse
import bz2
import datetime as dt
import http.client
import os
import sys
import urllib.error
import urllib.request

import paths

SITE = "https://noaa-himawari9.s3.amazonaws.com"


def file_url(time, strip, band=13):
    """Address of one strip of one infrared band (2 km)."""
    name = f"HS_H09_{time:%Y%m%d_%H%M}_B{band:02d}_FLDK_R20_S{strip:02d}10.DAT.bz2"
    return f"{SITE}/AHI-L1b-FLDK/{time:%Y/%m/%d/%H%M}/{name}"


def utc_time(text):
    time = dt.datetime.strptime(text, "%Y-%m-%d %H:%M")
    if time.minute % 10:
        raise argparse.ArgumentTypeError(f"{text}: images start every 10 minutes (00, 10, 20 ...)")
    return time


def remote_size(url):
    """Size in bytes, or None if the file does not exist. No data is downloaded."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as r:
            return int(r.headers["Content-Length"])
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def free_name(path):
    """path, or path with _2, _3 ... if a file of that name exists."""
    stem, ext = os.path.splitext(path)
    n, name = 2, path
    while os.path.exists(name):
        name, n = f"{stem}_{n}{ext}", n + 1
    return name


def download(url, out, size):
    """Download to a .part file, check it, then give it its real name."""
    part = free_name(out + ".part")
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(part, "xb") as f:
            while block := r.read(1 << 16):
                f.write(block)
    except (OSError, http.client.HTTPException) as e:    # connection lost, disk full ...
        kept = f"; the unfinished file is kept as {part}" if os.path.exists(part) else ""
        raise OSError(f"{e}{kept}") from e
    if os.path.getsize(part) != size:
        raise OSError(f"the file is not complete; it is kept as {part}")
    try:
        with bz2.open(part) as f:               # reads to the end: bz2 checks every block
            good = b"Himawari-9" in f.read(64)
            while f.read(1 << 20):
                pass
    except (OSError, EOFError):
        good = False
    if not good:
        raise OSError(f"the file is damaged; it is kept as {part}")
    if os.path.exists(out):
        raise OSError(f"{out} appeared during the download; the new file is kept as {part}")
    os.rename(part, out)


def main():
    ap = argparse.ArgumentParser(description="Download strips of Himawari-9 infrared images.")
    ap.add_argument("--time", nargs="+", type=utc_time, required=True, metavar='"YYYY-MM-DD HH:MM"',
                    help="start of the image, UTC; one or more")
    ap.add_argument("--strips", nargs="+", type=int, choices=range(1, 11), required=True, metavar="N",
                    help="1 (north) to 10 (south)")
    ap.add_argument("--band", type=int, choices=range(7, 17), default=13, metavar="7-16",
                    help="infrared band (default 13)")
    ap.add_argument("--max-mb", type=float, default=25, help="stop if all files together are larger (default 25)")
    ap.add_argument("--dry-run", action="store_true", help="show the files and sizes and stop")
    a = ap.parse_args()

    todo, missing = [], 0
    try:
        for time in sorted(set(a.time)):
            for strip in sorted(set(a.strips)):
                url = file_url(time, strip, a.band)
                name = url.rsplit("/", 1)[1]
                out = paths.new(name, "himawari")
                if os.path.exists(out):
                    print(f"  {name}  already there, not downloaded again")
                    continue
                size = remote_size(url)
                if size is None:
                    missing += 1
                    print(f"  {name}  NOT FOUND (no image is made at 02:40 and 14:40 UTC)")
                    continue
                print(f"  {name}  {size / 1e6:.1f} MB")
                todo.append((url, out, size))
        total = sum(size for _, _, size in todo) / 1e6
        print(f"To download: {len(todo)} files, {total:.1f} MB")
        if total > a.max_mb:
            sys.exit(f"Not downloaded: larger than {a.max_mb:g} MB (--max-mb).")
        if not a.dry_run:
            for url, out, size in todo:
                download(url, out, size)
                print(f"Written: {out}")
    except OSError as e:                        # no network, server error, damaged file ...
        sys.exit(f"Himawari download failed: {e}")
    if missing:
        sys.exit(f"{missing} file(s) not found.")


if __name__ == "__main__":
    main()
