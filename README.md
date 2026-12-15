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
- **`amsr3_map.py`** — draws a map of the area from a local AMSR3 L1B file
  (23.8 and 36.42 GHz, V and H) with the shoreline and, optionally, an
  ICESat-2 track. Reads only the part of the file over the area.
  `--set 6-10-89` shows 6.925, 10.25 (or `--ten 10.65`) and 89 GHz instead.
  Pixels flagged as radio interference are left out (grey).
- **`amsr2_map.py`** — the same map from a local AMSR2 L1B file
  (23.8 and 36.5 GHz, V and H; `--set 6-10-89` for 6.9, 10.65 and 89 GHz).
- **`track_profile.py`** — brightness temperatures of AMSR2 and AMSR3 along
  an ICESat-2 track (nearest pixel every 1 km), with the water stretches from
  ATL13 and the shoreline. Writes a PNG and a CSV. Same `--set` and `--ten`.
- **`gui.py`** (with `locales.py`) — a simple interface in English or Russian
  for the results above (see below).

## Installation

```
pip install -r requirements.txt
```

`coincidence.py` needs nothing beyond Python 3.

On Windows, install Python from python.org (not from the Microsoft Store).
If `python` is not found afterwards, use `py` instead
(`py -m pip install -r requirements.txt`).

## Interface

Double-click `start_coincidence.bat`, or run

```
python -m streamlit run gui.py --server.port 8510 --server.address localhost
```

The interface opens in the browser and can be used from this computer only.
It has three tabs: AMSR2/AMSR3 pairs, ICESat-2 crossings, and the AMSR3 map.
It works offline: it reads the files already in the folder and writes a file
only when you press "Save PNG". The language can be switched in the sidebar.

## Accounts

- **JAXA G-Portal** (https://www.gportal.jaxa.jp/) for AMSR2 and AMSR3 data.
- **NASA Earthdata** (https://urs.earthdata.nasa.gov/) for ICESat-2 data.
  The user name and password are asked at run time and never stored. The login
  token is sent only to `https` hosts under `nasa.gov`.

## Examples

```
python coincidence.py --lat 41.3 --lon 53.6 --out pairs.csv
python icesat2.py --lat 41.3 --lon 53.6 --pairs pairs.csv --all-pairs
python bathy_test.py --lat 41.3 --lon 53.6 --time "2025-09-18 23:11"
python amsr3_map.py --nc GGWAM3_202510190831A033_S1BTBBGAZ01A26155.nc --lang ru
python amsr2_map.py --h5 GW1AM2_202510190912_030A_L1SGBTBR_2220220.h5 --track none
python track_profile.py --set 6-10-89
```

Each script lists its options with `--help`.

## Notes

- Data files, results and caches are not part of this repository; the
  scripts recreate them.
- No script overwrites an existing result: if the name is taken, the new file
  gets `_2`, `_3` and so on.
- ICESat-2 photon heights in `bathy_test.py` are not corrected for
  refraction (true depth is about 0.75 × apparent depth). ATLAS also produces
  known receiver echoes about 2.3 m and 4.2 m below strong water returns,
  which can look like a bottom.
