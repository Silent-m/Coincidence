# Changelog

What changed for users, newest first.

## Unreleased

### Added
- `gmi_search.py` searches JAXA's catalogue by default; `--source nasa` searches NASA's.
- GMI (GPM satellite): search for passes over an area (`gmi_search.py`) and maps (`gmi_map.py`, Map tab).
- Map tab: rainbow colours, and a slider for each map to choose the coldest and warmest colour.
- Shore-to-shore pictures of the bottom along an ICESat-2 track (`bathy_line.py`).

### Changed
- Help and labels in the interface are written in plainer language.
- The interface works only on the computer where it was started.
- If the saved list of ICESat-2 results (`icesat2_cache.json`) cannot be read, `icesat2.py` stops and leaves the file as it is.

### Fixed
- Maps with an ICESat-2 track are drawn much faster.
- A damaged data file gives a clear message in the Map tab.

### Security
- AMSR3 download: stricter check that the server really is JAXA's.
- Catalogue search: limits on the size of replies, and no redirects to other sites.

## 0.1.0 - 2026-12-19

First numbered version.

- Search for AMSR2 and AMSR3 passes close in time over any area (rectangle or circle).
- ICESat-2 crossings of the area, with the nearest AMSR2 / AMSR3 pair and a forecast of future crossings.
- Maps of brightness temperature from AMSR2 and AMSR3, with the shoreline and the ICESat-2 track.
- Water depths along an ICESat-2 track, and temperature profiles under the track.
- Search and maps for MODIS and VIIRS infrared data.
- Download of only the chosen area and channels from AMSR3 files. The search for passes works; a complete download from the JAXA server has not been confirmed yet.
- Interface in English and Russian.
