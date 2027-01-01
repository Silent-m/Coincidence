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
| AHI (infrared imager) | Himawari-9 | NOAA open data on Amazon | full-disk images, infrared bands |
| SEVIRI (infrared imager) | Meteosat (0 degree service) | EUMETSAT Data Store | one infrared channel over an area |
| AVHRR (infrared imager) | Metop-B, Metop-C | EUMETSAT Data Store | one infrared channel over an area |
| ASCAT (wind scatterometer) | Metop-B, Metop-C | NASA PO.DAAC | wind over the sea, 12.5 km |

The Cyclone tab also uses two reanalyses (models, not measurements): ERA5
(Copernicus Climate Data Store) and JRA-3Q of JMA (NCAR).

Developed on Kara-Bogaz-Gol (41.3 N, 53.6 E), but not tied to any area.

Version 0.3.0 (December 2026). Each version is also a git tag (`v0.3.0`).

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
  `--vars` chooses other quantities: `vapour`, `cloud` (cloud liquid water),
  `rain` (rain and snow of the hour before; alone only), `seatemp` (sea surface
  temperature), `t500` (air temperature at 500 hPa; alone only) or `transport`
  (water vapour transport of the whole air column, for atmospheric rivers).
  `--hours` takes only some hours of each day.
- **`himawari_get.py`** — downloads Himawari-9 infrared images (every 10
  minutes, no account): only the chosen strips of the full image, 1 (north) to
  10 (south). The sizes are checked before the download (`--max-mb`).
  Standard library only.
- **`meteosat_get.py`** — downloads one infrared channel (10.8 um) of Meteosat,
  every 15 minutes, for the Atlantic, Europe and Africa, which Himawari-9 does
  not see. EUMETSAT cuts out the area first, so about 1-2 MB come instead of
  140 MB; the real size is shown and the program asks (`--yes` answers).
  Nothing is downloaded twice. EUMETSAT account needed. Show "copyright (year)
  EUMETSAT" with the data.
- **`avhrr_get.py`** — downloads one infrared channel (10.8 um) of AVHRR on
  Metop-B or Metop-C over an area: clouds near the poles, also in the polar
  night, at the same minute as the ASCAT wind of the same satellite. EUMETSAT
  cuts out the area first (a few MB instead of about 410 MB); the program asks
  before the download. Same EUMETSAT account and credit as `meteosat_get.py`.
  `--time` is compared with a calculated orbit: more than 5 minutes from a pass over
  the area, nothing is ordered and the nearest pass is named (only a warning on
  dates outside 13 October - 9 December 2026, where the orbit is not tested).
- **`logins.py`** — keeps the EUMETSAT and NASA Earthdata logins in the Windows
  Credential Manager, if you allow it (not started by itself).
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
  Outside Kara-Bogaz-Gol the title gives the box (for example
  "50-60 N, 160-175 E"), and the shoreline comes from `world_shoreline.npz`
  wherever the shoreline file does not reach.
- **`amsr2_map.py`** — the same map from a local AMSR2 L1B file
  (23.8 and 36.5 GHz, V and H; `--set 6-10-89` for 6.9, 10.65 and 89 GHz).
- **`gmi_map.py`** — the same map from a local GMI L1B file, version 08
  (23.8 V, 36.64 V and H; `--set 10-89` for 10.65 and 89 GHz). GMI has no H
  channel at 23.8 GHz.
- **`subset_map.py`** — the same map from an area saved by `amsr3_get.py` or the
  Download tab, for the Map tab (not started by itself).
- **`jra3q_get.py`** — downloads the sea level pressure of JMA (JRA-3Q, every
  6 hours, whole globe, about 0.5 MB per file) from NSF NCAR. No account.
  Older days come from NCAR's archive, only the needed hours (about 0.2 MB each).
  Nothing is downloaded twice.
- **`cyclone.py`** — finds and draws the path of a cyclone centre in the ERA5
  pressure files, draws the graph of its pressure, and searches JAXA's catalogue for the passes over it, for the
  Cyclone tab (not started by itself).
- **`cyclone_map.py`** — reads and draws the pictures of the Cyclone tab
  (not started by itself): Himawari-9, Metop (AVHRR) or Meteosat clouds, pressure lines of ERA5 and of JMA
  (JRA-3Q), ASCAT wind, centres and shoreline; a map of ASCAT wind speed; four small maps of water
  vapour, cloud water and precipitation from ERA5; and a wide map of the water vapour transport.
- **`pass_preview.py`** — draws the small maps beside the passes in the
  Download and Cyclone tabs (not started by itself).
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
| `data/meteosat` | Meteosat images written by `meteosat_get.py` |
| `data/avhrr` | AVHRR images of Metop written by `avhrr_get.py` |
| `data/ascat` | ASCAT wind files written by `ascat_get.py` |
| `data/jra3q` | JRA-3Q pressure files of JMA (`anl_surf125.YYYYMMDDHH`; from the archive with `.nc`), downloaded by `jra3q_get.py` |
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
the Exit button in the sidebar, which also closes the browser tab where the
browser allows it; closing the tab by hand does not stop the program.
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
- **Map** — AMSR3, AMSR2 or GMI map from a local file, with a choice of
  channels. The areas saved by the Download tab (`data/..._subsets`) are in the
  same file list, marked "downloaded area" ("Show the map" in the Download tab opens
  them directly; "Previous" and "Next" go through the files of one download):
  each channel in the file has its own box, and the map area is filled in from the
  file (for a circle, the rectangle around it). Missing pixels are grey there. The colours go from violet (cold)
  to red (warm); two handles per panel set the lowest and highest
  temperature of the colours. "Colour scale"
  starts them from each map itself, the same for V and H, or fixed per channel
  (the same for all instruments and dates; for land and water, or for open sea;
  18.7 GHz has no fixed colours yet and keeps its own). The shoreline file is
  chosen in "Advanced settings" in the sidebar. "Save PNG"
  writes the map to `results/maps`. With an ICESat-2 track,
  the depth picture of that track follows under the map; its button
  downloads it through the browser (nothing is written to the folder).
- **Cyclone** — follows the centre of a past cyclone from one place and time
  (UTC), hour by hour, forward and back, in the ERA5 pressure of `data/era5`
  (from `era5_get.py`): map with the shoreline, and table. The path ends where
  the low has no centre of its own any more. It can go over to another low
  nearby: where the centre moves more than 100 km in one hour, a warning names
  the hours. The map can be saved as a PNG in `results/maps`.
  Under it, a graph shows the pressure in the centre against time: the largest
  fall in 24 hours, the limit for an explosive cyclone at that latitude
  (24 hPa x sin(latitude) / sin(60), Sanders and Gyakum, 1980) and, if the files
  are in `data/jra3q`, the JMA pressure every 6 hours.
  An accepted path is saved in `data/cyclone_archive`. "Saved cyclones" at the top
  of the tab lists them in order of time: "Open" brings one back with its path and
  passes, without internet; "Remove from the list" leaves all data in place.
  If the pressure is missing, "Download ERA5 and JMA" gets it. While ERA5 is
  still waiting in its queue, a rough first path from JMA (every 6 hours,
  needs `eccodes`) is shown.
  If `data/era5` has the water vapour transport (`era5_get.py --vars transport`), a wide
  map of it follows after "Accept this path", for any hour of the file up to 5 days before
  or after the path: colour from 250 kg/(m s), the usual lower limit of an atmospheric
  river, arrows for the direction, the path, the centre, and the highest transport within
  1000 km of it. Whether a band is an atmospheric river is left to the user.
  After "Accept this path", "Search passes" lists the passes of AMSR2, AMSR3 and
  GMI with the moving centre inside their swath, each with a small map, the
  pressure and the part covered within 500 km; passes up to 30 minutes before the
  first or after the last hour of the path count too (needs the internet, no account;
  no data are downloaded).
  "Draw the picture" makes one map for the time of the chosen pass, or for a
  time typed by hand inside the path (no list of passes needed), from files in
  `data`: clouds (`himawari_get.py`; where Himawari-9 does not see the
  centre, `avhrr_get.py` or else `meteosat_get.py`; at most 30 minutes from the pass), pressure
  lines of ERA5 and of JMA, wind (`ascat_get.py`, at most 6 hours) and centres.
  "Cloud colours" changes the colours of the clouds: blue to yellow, blue to red, or
  grey with cold clouds white; the temperature scale stays the same.
  Each layer can be hidden and shows its own time; missing data are named, with
  their size. Buttons download the missing Himawari-9 or Meteosat image, JMA pressure and ERA5
  maps, and the picture is then drawn again. The JMA lines need JRA-3Q files (`anl_surf125.YYYYMMDDHH`) in
  `data/jra3q` and the library `eccodes` (`pip install eccodes`, optional; not needed for files ending in `.nc`).
  If there is ASCAT wind, a map of the wind speed follows: every 12.5 km cell in
  colour, with the centres at the time of the wind and the highest wind. ASCAT
  usually reads too low above about 25 m/s.
  Under it are four small maps of the same area from ERA5 (a model, not a
  measurement): total water vapour and cloud liquid water at the nearest full
  hour, precipitation of the hour with the pass and of the 24 hours before.
  Maps without data are left out, and a button downloads them.
  The last button of the tab, "Download the ... data of this pass", opens the
  Download tab in a short form for this pass, with a circle around the centre;
  "Show all settings" brings the full form back. The circle is smaller where it
  would cross the 180 meridian.
- **Download** — AMSR3, AMSR2 or GMI area download over SFTP (as `amsr3_get.py`).
  Only the passes ticked in the list are downloaded. "Cancel" stops the download
  at once; the finished passes stay. The Map tab draws the
  downloaded areas (`data/..._subsets`). A small map beside each pass
  shows its strip across the area; it is drawn from the outline in JAXA's catalogue,
  so the edge of the strip is an estimate (about 25 km for GMI). The shoreline of
  these maps is Natural Earth, 1:50 million (public domain). The
  user name and the path of the key file are remembered on this computer after a
  login that works (`data/download_login.json`, not in git); the key itself is
  never stored.

The language can be switched in the sidebar. The choice is kept in
`data/interface.json` (not in git) for the next start; without it the interface
is in Russian. The cloud colours chosen last are kept there too.

"Remember keys and passwords on this computer" in "Advanced settings" (Windows
only, off at first): the EUMETSAT and NASA Earthdata logins that you type in the
window of a download command are then kept by Windows, encrypted, in its
Credential Manager, and are not asked again. Nothing secret is written into the
project folder. Any program of the same Windows user can read them. "Delete saved
logins" removes them.

## Accounts

- **JAXA G-Portal** (https://www.gportal.jaxa.jp/) for AMSR2, AMSR3 and GMI data.
  Downloads use SFTP with a key file. The key is read only by `ssh` and is
  never stored by the scripts; the server key is checked before each
  connection.
- **NASA Earthdata** (https://urs.earthdata.nasa.gov/) for ICESat-2, MODIS,
  VIIRS and ASCAT data. The user name and password are asked at run time and not
  stored, except by `ascat_get.py` if you tick the box for it (see "Remember keys and
  passwords" above). The login token is sent only to `https` hosts under `nasa.gov`.
- **EUMETSAT** (https://user.eumetsat.int/) for Meteosat and AVHRR images. The consumer key and
  secret from https://api.eumetsat.int/api-key/ are asked at run time and not stored
  unless you tick the same box.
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
python era5_get.py --vars rain --box 135 185 30 65 --start 2026-11-28 --end 2026-11-30
python era5_get.py --vars t500 --hours 0 6 12 18 --box 140 165 46 62 --start 2026-12-13
python era5_get.py --vars transport --hours 0 6 12 18 --box -90 20 20 72 --start 2026-10-12 --end 2026-10-14
python jra3q_get.py --start 2026-11-28 --end 2026-11-30
python jra3q_get.py --start 2026-11-29 --hours 12
python himawari_get.py --time "2026-11-29 14:30" "2026-11-30 00:20" --strips 1 2
python meteosat_get.py --time "2026-10-14 04:24" --box -58 8 48 70
python avhrr_get.py --sat C --time "2026-11-11 11:29" --box 30 65 71 80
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
