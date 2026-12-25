# Coincidence

Finds near-simultaneous satellite observations of a chosen area from different
instruments, and reads only the parts of the data files needed for that area.

Currently supported:

| Instrument | Satellite | Data source | Product |
|---|---|---|---|
| AMSR2 (microwave radiometer) | GCOM-W | JAXA G-Portal | L1B / L1R |
| AMSR3 (microwave radiometer) | GOSAT-GW | JAXA G-Portal | L1B / L1R |
| GMI (microwave radiometer) | GPM Core Observatory | JAXA G-Portal, NASA Earthdata (search only) | 1BGMI (search, download and map), 1CGMI (search) |
| ATLAS (photon-counting lidar) | ICESat-2 | NASA Earthdata | ATL13, ATL03, ATL08 |
| MODIS (infrared radiometer) | Aqua, Terra | NASA Earthdata | MxD11_L2, MxD07_L2, L2P |
| VIIRS (infrared radiometer) | SNPP, NOAA-20, NOAA-21 | NASA Earthdata | VNP21 / VJ121 / VJ221, L2P |

Developed on Kara-Bogaz-Gol (41.3 N, 53.6 E), but not tied to any area.

Version 0.2.0 (December 2026). Each version is also a git tag (`v0.2.0`).

## Scripts

- **`coincidence.py`** — searches the G-Portal catalogue and pairs AMSR2 and
  AMSR3 overpasses of an area within a chosen time gap. The area is a point
  (`--lat --lon`), a box (`--box W E S N`) or a circle
  (`--circle LON LAT KM`). `--min-cover` keeps only overpasses that cover at
  least this percentage of the area, judged from the swath outline in the
  catalogue. Standard library only.
- **`amsr3_get.py`** — downloads AMSR3, AMSR2 (`--inst AMSR2`) or GMI (`--inst GMI`) L1B data over an area through SFTP
  (JAXA G-Portal): only the scans, pixels and channels over the area, never
  whole files. Same area options; `--min-cover` is judged here from the real
  pixels. Writes one `.nc` per pass and one `.txt` per frequency.
  `--search-only` lists the passes without logging in. GMI: 10.65 to 89 GHz.
- **`era5_get.py`** — downloads ERA5 sea level pressure and wind at 10 m
  (hourly, 0.25 degrees) over a box from the Copernicus Climate Data Store, as
  one `.nc` file. The size is checked before the download (`--max-mb`).
- **`himawari_get.py`** — downloads Himawari-9 infrared images (every 10
  minutes, no account): only the chosen strips of the full image, 1 (north) to
  10 (south). The sizes are checked before the download (`--max-mb`).
  Standard library only.
- **`ascat_get.py`** — downloads ASCAT wind speed and direction over the sea
  (Metop-B, Metop-C, 12.5 km) from NASA PO.DAAC: only the scan lines over a
  box, as one `.nc` file per pass. `--whole` takes whole orbit files. Show
  "copyright (year) EUMETSAT" with the data.
- **`gmi_search.py`** — lists GMI passes over an area (box or circle) from
  JAXA's catalogue (default) or NASA's (`--source nasa`; needed for L1C), with the estimated time over the area, the direction and
  the part of the area covered, and compares them with the AMSR2/AMSR3 pairs
  of a pairs list. GPM's orbit is not sun-synchronous, so GMI passes at a
  different hour each day. Search only; nothing is downloaded.
- **`icesat2.py`** — finds ICESat-2 crossings of the point (ATL13 by default),
  matches them to the AMSR2/AMSR3 pairs, and predicts future crossings from
  the orbit repeat cycles. Reads only latitude, longitude and time remotely;
  files are never downloaded whole. Results are cached between runs.
- **`bathy_test.py`** — for one ICESat-2 crossing, shows whether the lidar
  sees the bottom: ATL13 depth variables and an ATL03 photon height profile.
- **`bathy_line.py`** — water depth and land heights along one ICESat-2
  track, from shore to shore, from ATL03, ATL13 and ATL08 files already on
  disk (no internet). Heights are taken above the geoid; the water surface is
  measured from the photons. Five pictures (overview, water column, water
  column with the usual water profile taken away, both shores, map with a
  profile) and a CSV of land and bottom heights.
- **`amsr3_map.py`** — draws a map of the area from a local AMSR3 L1B file
  (23.8 and 36.42 GHz, V and H) with the shoreline and, optionally, an
  ICESat-2 track. Reads only the part of the file over the area.
  `--set 6-10-89` shows 6.925, 10.25 (or `--ten 10.65`) and 89 GHz instead.
  Pixels flagged as radio interference are left out (grey).
- **`amsr2_map.py`** — the same map from a local AMSR2 L1B file
  (23.8 and 36.5 GHz, V and H; `--set 6-10-89` for 6.9, 10.65 and 89 GHz).
- **`gmi_map.py`** — the same map from a local GMI L1B file, version 08
  (23.8 V, 36.64 V and H; `--set 10-89` for 10.65 and 89 GHz). GMI has no H
  channel at 23.8 GHz.
- **`track_profile.py`** — brightness temperatures of AMSR2 and AMSR3 along
  an ICESat-2 track (nearest pixel every 1 km), with the water stretches from
  ATL13 and the shoreline. Writes a PNG and a CSV. Same `--set` and `--ten`.
- **`track_depth.py`** — depth picture along an ICESat-2 track from the
  `bathy_test.py` output: ATL03 photon density with the ATL13 depths, or the
  ATL13 depths alone when the track has no photons file. Water/land borders
  are marked.
- **`ir_search.py`** — lists MODIS and VIIRS Level 2 infrared products (land
  and water temperature, water vapour) over a box and period, with times and
  sizes. Search only; nothing is downloaded.
- **`modis_map.py`** — map of the area from local MODIS or VIIRS files: land
  temperature, water temperature, and water vapour (MODIS) or view angle
  (VIIRS), with the shoreline.
- **`gui.py`** (with `locales.py`) — a simple interface in English or Russian
  (see below).
- **`paths.py`** — the folder layout used by all scripts (see below).
- **`version.py`** — the version number shown in the interface.

## Installation

```
pip install -r requirements.txt
```

`coincidence.py` needs nothing beyond Python 3. `pyhdf` is needed only for
MODIS files. `amsr3_get.py` uses the OpenSSH client that comes with
Windows 10 and 11 (`ssh`).

On Windows, install Python from python.org (not from the Microsoft Store).
If `python` is not found afterwards, use `py` instead
(`py -m pip install -r requirements.txt`).

## Folders

Program files stay at the top of the project folder. Data and results are
kept in subfolders:

| Folder | Contents |
|---|---|
| `data/amsr2`, `data/amsr3` | AMSR2 and AMSR3 files |
| `data/amsr3_subsets`, `data/amsr2_subsets`, `data/gmi_subsets` | area subsets written by `amsr3_get.py` |
| `data/modis`, `data/viirs` | infrared files |
| `data/gmi` | GMI files |
| `data/era5` | ERA5 files written by `era5_get.py` |
| `data/himawari` | Himawari-9 images downloaded by `himawari_get.py` |
| `data/ascat` | ASCAT wind files written by `ascat_get.py` |
| `data/shoreline` | shoreline files; the one for Kara-Bogaz-Gol is included |
| `data/IceSat-2` | ICESat-2 files read by `bathy_line.py` |
| `results/pairs` | AMSR2/AMSR3 pair lists |
| `results/icesat2` | ICESat-2 crossings |
| `results/bathy` | `bathy_test.py`, `bathy_line.py` and `track_depth.py` output |
| `results/maps`, `results/profiles` | maps and track profiles |
| `results/ir_passes` | `ir_search.py` lists |
| `results/gmi_passes` | `gmi_search.py` lists |

A file name given without a folder is looked for as given, then in its
subfolder, then at the top of the project folder, so older files left at the
top are still found. New results are written into their subfolder (created
if missing). A name with a folder, e.g. `--out D:\temp\pairs.csv`, is used as
given. Apart from the shoreline file, these folders are not part of the
repository.

## Interface

Double-click `start_coincidence.pyw`, or a desktop shortcut to it. The
interface opens in the browser and no console window stays open. Stop it with
the Exit button in the sidebar: closing the browser tab does not stop it.
If it is already running, the launcher only opens the page again.

`start_coincidence.bat` starts the same interface with a console window,
which shows error messages. Or run

```
python -m streamlit run gui.py --server.port 8510 --server.address localhost
```

The interface can be used from this computer only. Tabs:

- **Pairs** — AMSR2/AMSR3 pair lists, filtered by time gap and day / night,
  and a new pair search for a box or circle with a coverage limit (needs the
  internet; the new list goes to `results/pairs`).
- **ICESat-2** — ICESat-2 crossings.
- **GMI** — new search for GMI passes over a box or circle (as `gmi_search.py`,
  L1B), optionally compared with a pairs list (needs the internet; the new list
  goes to `results/gmi_passes`), and the saved lists. "Advanced settings" in the
  sidebar chooses the catalogue: JAXA (default) or NASA.
- **Download** — AMSR3, AMSR2 or GMI area download over SFTP (as `amsr3_get.py`).
  Only the passes ticked in the list are downloaded. A small map beside each pass
  shows its strip across the area; it is drawn from the outline in JAXA's catalogue,
  so the edge of the strip is an estimate (about 25 km for GMI). The shoreline of
  these maps is Natural Earth, 1:50 million (public domain). The
  user name and the path of the key file are remembered on this computer after a
  login that works (`data/download_login.json`, not in git); the key itself is
  never stored.
- **Map** — AMSR3, AMSR2 or GMI map from a local file, with a choice of
  channels. The colours go from violet (cold) to red (warm); two handles per
  panel set the lowest and highest temperature of the colours. "Colour scale"
  starts them from each map itself, the same for V and H, or fixed per channel
  (the same for all instruments and dates; for land and water, or for open sea). "Save PNG"
  writes the map to `results/maps`. With an ICESat-2 track,
  the depth picture of that track follows under the map; its button
  downloads it through the browser (nothing is written to the folder).

The language can be switched in the sidebar.

## Accounts

- **JAXA G-Portal** (https://www.gportal.jaxa.jp/) for AMSR2, AMSR3 and GMI data.
  Downloads use SFTP with a key file. The key is read only by `ssh` and is
  never stored by the scripts; the server key is checked before each
  connection.
- **NASA Earthdata** (https://urs.earthdata.nasa.gov/) for ICESat-2, MODIS,
  VIIRS and ASCAT data. The user name and password are asked at run time and never
  stored. The login token is sent only to `https` hosts under `nasa.gov`.
- **Copernicus Climate Data Store** (https://cds.climate.copernicus.eu/) for
  ERA5. Accept the licence once, at the bottom of the "Download" page of "ERA5
  hourly data on single levels". Put the two lines `url: ...` and `key: ...`
  from your profile page into a file `.cdsapirc` in your home folder.

## Examples

```
python coincidence.py --lat 41.3 --lon 53.6 --out pairs.csv
python coincidence.py --box 52.3 55.2 40.2 42.7 --min-cover 90 --start 2025-09-01 --end 2025-10-31
python icesat2.py --lat 41.3 --lon 53.6 --pairs pairs.csv --all-pairs
python gmi_search.py --box 52.3 55.2 40.2 42.7 --start 2025-09-01 --end 2025-10-31 --pairs pairs.csv --all-pairs
python amsr3_get.py --start 2025-09-18 --search-only
python amsr3_get.py --start 2025-09-18 --user NAME --key "C:\keys\privatekey.key"
python amsr3_get.py --inst AMSR2 --start 2025-09-18 --user NAME --key "C:\keys\privatekey.key"
python amsr3_get.py --inst GMI --start 2025-10-18 --user NAME --key "C:\keys\privatekey.key"
python era5_get.py --box 135 185 30 65 --start 2026-11-28 --end 2026-11-30
python himawari_get.py --time "2026-11-29 14:30" "2026-11-30 00:20" --strips 1 2
python ascat_get.py --sat C --time "2026-11-29 22:13" "2026-11-29 23:53" --box 143 190 40 64
python bathy_test.py --lat 41.3 --lon 53.6 --time "2025-09-18 23:11"
python bathy_line.py --lang ru
python amsr3_map.py --nc GGWAM3_202510190831A033_S1BTBBGAZ01A26155.nc --lang ru
python amsr2_map.py --h5 GW1AM2_202510190912_030A_L1SGBTBR_2220220.h5 --track none
python gmi_map.py --nc 1B.GPM.GMI.TB2021.20251018-S214222-E231535.066058.V08A.nc --set 10-89
python track_profile.py --set 6-10-89
python track_depth.py --track results/bathy/bathy_20250918_2311_atl13.csv
python ir_search.py --start 2025-09-18 --ref "2025-09-18 22:31"
python modis_map.py --lst VJ121.A2025261.2230.002.2025262134233.nc --sst 20250918223000-STAR-L2P_GHRSST-SSTsubskin-VIIRS_N20-ACSPO_V2.80-v02.0-fv01.0.nc
```

Each script lists its options with `--help`.

## Notes

- Data files, results and caches are not part of this repository (except the
  shoreline file); the scripts recreate them.
- No script overwrites an existing result: if the name is taken, the new file
  gets `_2`, `_3` and so on.
- ICESat-2 photon heights in `bathy_test.py` and `bathy_line.py` are not
  corrected for refraction (true depth is about 0.75 × apparent depth). ATLAS
  also produces known receiver echoes about 2.3 m and 4.2 m below strong water
  returns, which can look like a bottom.

## Licence

The program is under the MIT licence, see `LICENSE`.

`data/shoreline/kbg_shoreline_gshhs.csv` is not: it is cut from the GSHHG
shoreline database (P. Wessel and W. H. F. Smith), which is under the GNU
Lesser General Public License, see `data/shoreline/LICENSE.txt`.
`world_shoreline.npz` is made from Natural Earth data (public domain).
