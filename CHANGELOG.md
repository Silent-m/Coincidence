# Changelog

What changed for users, newest first.

## Unreleased

### Added
- `ascat_get.py`: downloads ASCAT wind speed and direction (Metop-B, Metop-C), only the part of a pass over an area. NASA Earthdata account needed.
- `himawari_get.py`: downloads Himawari-9 infrared images (cloud temperature), only the strips needed. No account. The sizes are checked before the download.
- `era5_get.py`: downloads ERA5 sea level pressure and wind over an area (hourly, Copernicus account needed). The size is checked before the download.
- Map tab: "Colour scale" sets the colours of each map by itself, the same for V and H, or fixed per channel for all instruments and dates (for land and water, or for open sea). The sliders now go from 50 to 350 K on every map.
- The shoreline file of Kara-Bogaz-Gol is included, so the maps show the shoreline without any extra step.
- Licence: MIT for the program. The shoreline file keeps the licence of its source (GSHHG, LGPL).

### Changed
- Map tab: a map with an ICESat-2 track is redrawn several times faster after a change of colours, and the pictures are not made again when nothing in them has changed.

## 0.2.0 - 2026-12-24

### Added
- Download tab: a small map beside each pass shows its strip across the area. No login and no extra traffic.
- Download tab: a box for each pass found; only the ticked passes are downloaded.
- Download tab: GMI can be chosen too, channels 10.65 to 89 GHz (command line: `amsr3_get.py --inst GMI`).
- Download tab: AMSR2 can be chosen as well as AMSR3 (command line: `amsr3_get.py --inst AMSR2`). Only the area and the chosen channels are downloaded.
- GMI tab in the interface: search for GMI passes and compare them with an AMSR2 / AMSR3 pairs list. "Advanced settings" chooses JAXA's or NASA's catalogue.
- `gmi_search.py` searches JAXA's catalogue by default; `--source nasa` searches NASA's.
- GMI (GPM satellite): search for passes over an area (`gmi_search.py`) and maps (`gmi_map.py`, Map tab).
- Map tab: rainbow colours, and a slider for each map to choose the coldest and warmest colour.
- Shore-to-shore pictures of the bottom along an ICESat-2 track (`bathy_line.py`).

### Changed
- Download tab: the user name and the path of the key file are remembered on this computer after a login that works. The key itself is never stored.
- Date fields: day/month/year, the calendar is in the language of the interface and its week starts on Monday, and choosing the first day also sets the last day to the same date.
- Help and labels in the interface are written in plainer language.
- The interface works only on the computer where it was started.
- If the saved list of ICESat-2 results (`icesat2_cache.json`) cannot be read, `icesat2.py` stops and leaves the file as it is.

### Fixed
- AMSR2 / AMSR3 searches: passes just after midnight UTC are no longer missed, and only passes inside the chosen days are listed. A pair belongs to the day of its AMSR2 pass.
- Download: if the connection is lost and a new login fails, the summary still shows the passes already written; the others are listed as failed.
- Download: after a read error the program logs in again and tries the pass once more. Before, the passes after it could be reported as "not found".
- `coincidence.py` and `gmi_search.py`: a wrong date, or a last day before the first day, gives a clear message.
- Interface: when the language is switched, the chosen area form, channels and lists are kept, and an open search form stays open. The channels of the map are also kept when its instrument is changed.
- Interface: a damaged results file gives a clear message.
- Interface: the result line of a search or download stays on the page when the language is switched.
- Searches in JAXA's catalogue: an incomplete reply now stops the search with a message. Before, passes could be missing without a warning.
- ICESat-2 bottom test (`bathy_test.py`): the water surface is measured over water only and follows its slope along the track. Before, flat land could be taken for water, and depths were shifted by up to some tenths of a metre.
- MODIS / VIIRS maps (`modis_map.py`): files from different satellites or passes are no longer mixed in one picture; the script stops with a message. The VIIRS land temperature map says which pixel quality it shows, and `--best-only` shows only the best pixels.
- A circle south of the equator or west of Greenwich is described with S and W.
- GMI search: passes just after midnight are no longer missed, and only passes inside the chosen days are listed.
- Maps with an ICESat-2 track are drawn much faster.
- A damaged data file gives a clear message in the Map tab.

### Security
- Downloads use Windows' own `ssh` program first, not one found by name.
- AMSR3 download: stricter check that the server really is JAXA's.
- Catalogue search: limits on the size of replies, and no redirects to other sites.

## 0.1.0 - 2026-12-19

First numbered version.

- Search for AMSR2 and AMSR3 passes close in time over any area (rectangle or circle).
- ICESat-2 crossings of the area, with the nearest AMSR2 / AMSR3 pair and a forecast of future crossings.
- Maps of brightness temperature from AMSR2 and AMSR3, with the shoreline and the ICESat-2 track.
- Water depths along an ICESat-2 track, and temperature profiles under the track.
- Search and maps for MODIS and VIIRS infrared data.
- Download of only the chosen area and channels from AMSR3 files. Confirmed on 23 December 2026: a downloaded area was identical to the same area in the whole file.
- Interface in English and Russian.
