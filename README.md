# Coincidence

Finds near-simultaneous satellite observations of a chosen area from different
instruments, and reads only the parts of the data files needed for that area.

Currently supported:

| Instrument | Satellite | Data source | Product |
|---|---|---|---|
| AMSR2 (microwave radiometer) | GCOM-W | JAXA G-Portal | L1B / L1R |
| AMSR3 (microwave radiometer) | GOSAT-GW | JAXA G-Portal | L1B / L1R |
| ATLAS (photon-counting lidar) | ICESat-2 | NASA Earthdata | ATL13, ATL03 |

Developed on Kara-Bogaz-Gol (41.3 N, 53.6 E), but not tied to any area.

## Scripts

- **`coincidence.py`** — searches the G-Portal catalogue and pairs AMSR2 and
  AMSR3 overpasses of a point within a chosen time gap. Standard library only.
- **`icesat2.py`** — finds ICESat-2 crossings of the point (ATL13 by default),
  matches them to the AMSR2/AMSR3 pairs, and predicts future crossings from
  the orbit repeat cycles. Reads only latitude, longitude and time remotely;
  files are never downloaded whole. Results are cached between runs.
- **`bathy_test.py`** — for one ICESat-2 crossing, shows whether the lidar
  sees the bottom: ATL13 depth variables and an ATL03 photon height profile.

## Installation

```
pip install -r requirements.txt
```

`coincidence.py` needs nothing beyond Python 3.

## Accounts

- **JAXA G-Portal** (https://www.gportal.jaxa.jp/) for AMSR2 and AMSR3 data.
- **NASA Earthdata** (https://urs.earthdata.nasa.gov/) for ICESat-2 data.
  The user name and password are asked at run time and never stored. The login
  token is sent only to `https` hosts under `nasa.gov`.

## Examples

```
python coincidence.py --lat 41.3 --lon 53.6 --out pairs.csv
python icesat2.py --lat 41.3 --lon 53.6 --pairs pairs.csv --all-pairs --block-kb 256
python bathy_test.py --lat 41.3 --lon 53.6 --time "2025-09-18 23:11"
```

Each script lists its options with `--help`.

## Notes

- Data files, results and caches are not part of this repository; the
  scripts recreate them.
- ICESat-2 photon heights in `bathy_test.py` are not corrected for
  refraction (true depth is about 0.75 × apparent depth). ATLAS also produces
  known receiver echoes about 2.3 m and 4.2 m below strong water returns,
  which can look like a bottom.
