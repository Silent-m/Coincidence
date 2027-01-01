# Changelog

What changed for users, newest first.

## Unreleased

### Added
- Cyclone tab: a button under the map of the path saves it as a PNG in `results/maps`.
- Cyclone tab: a wide map of the water vapour transport from ERA5, for atmospheric rivers, with the shoreline, the path and the centre of the cyclone, the direction, and the highest transport within 1000 km of the centre. It appears after "Accept this path" when `data/era5` has the transport for these days; it can be saved as a PNG.
- `era5_get.py`: water vapour transport of the whole air column (`--vars transport`) can be downloaded too. It shows atmospheric rivers.
- Cyclone tab: "Cloud colours" changes the colours of the cloud picture: blue to yellow (as before), blue to red, or grey with cold clouds white. The choice is remembered for the next start; the temperature scale stays the same.
- Cyclone tab: the picture can also be made for a time typed by hand, inside the hours of the path. No list of passes is needed, so it works when JAXA's catalogue does not answer.
- Cyclone tab: where Himawari-9 does not see the cyclone, the picture shows the clouds from Meteosat. A button downloads the missing image.
- Cyclone tab: where Himawari-9 does not see the cyclone, the picture shows the clouds from AVHRR on Metop-B or Metop-C if `data/avhrr` has an image within 30 minutes; otherwise from Meteosat.
- `avhrr_get.py`: downloads one infrared channel of AVHRR (Metop-B, Metop-C) over an area, for clouds near the poles. EUMETSAT account needed.
- `meteosat_get.py`: downloads one infrared channel of Meteosat over an area (about 1-2 MB). The size is shown before the download. EUMETSAT account needed.
- "Advanced settings": "Remember keys and passwords on this computer" (Windows, off at first) keeps the EUMETSAT and NASA Earthdata logins in the Windows Credential Manager; "Delete saved logins" removes them.
- Cyclone tab: under the path, a graph of the pressure in the centre against time, with the largest fall in 24 hours, the limit for an explosive cyclone at that latitude, and JMA points if their files are in `data/jra3q`. It can be saved as a PNG.
- `era5_get.py`: sea surface temperature (`--vars seatemp`) and air temperature at 500 hPa (`--vars t500`) can be downloaded too. Their difference helps to recognise polar lows.
- Cyclone tab: under the picture, a map of the ASCAT wind speed: every 12.5 km cell in colour (m/s, the same scale for every cyclone), with the shoreline, the centres at the time of the wind, and the highest wind with its place. It appears when `data/ascat` has a pass within 6 hours; it can be saved as a PNG.
- Cyclone tab: if the ERA5 pressure for the given place and time is missing, the button "Download ERA5 and JMA" gets it, together with the pressure of JMA (JRA-3Q). While ERA5 is still waiting, a rough first path from JMA is shown, every 6 hours; the hourly ERA5 path then takes its place. The progress is shown and the downloads can be cancelled. The commands are still there under "Run it by hand".
- Cyclone tab: under the picture, buttons download the missing Himawari-9 image, JMA pressure and ERA5 maps (water vapour, cloud water, precipitation) instead of commands to run by hand. Each download shows its progress and can be cancelled; the picture is then drawn again by itself.
- Download tab: when a download has finished, "Show the map" opens the Map tab with the new file and draws it. If the download gave several files, "Previous" and "Next" there go through them. Files that were already there count too.
- `jra3q_get.py`: downloads JMA sea level pressure (JRA-3Q, every 6 hours, 1.25 degree grid). No account. Nothing is downloaded twice. `--hours` takes only chosen times of the day. Older days come from NCAR's archive: only the needed hours, about 0.2 MB each, saved as `.nc`.

### Fixed
- Exit: the program now always stops. Before, it could go on running unseen after the browser tab had closed, and the next start then showed the old copy.
- Searches in a circle: the box sent to the catalogue now has the exact size of the circle. It was slightly too small (0.2 km for 150 km around Kara-Bogaz-Gol, 70 km for 1000 km around 75° N), so a pass touching only the edge could be missed. A circle that crosses the 180° meridian or a pole is refused with a message.
- Downloads: if the files of a pass cannot all be given their final names, none of them stays, and the next try downloads the pass again. Before, the pass could count as downloaded without its text files.
- Cyclone tab: a cancelled search for passes stops before its next request to the catalogue.
- Meteosat images: a file that cannot be read no longer counts as downloaded. A new file is checked before it gets its final name, and the Cyclone tab offers the download again if the saved file is damaged.
- `era5_get.py`: an hour of sea surface temperature with a part of the sea missing no longer counts as downloaded. Before, one cell with a value was enough.
- Meteosat images: "Cancel" and "Exit" during a download also stop and delete the order at EUMETSAT. Before, it stayed there and used up the limited space for orders.
- `avhrr_get.py`: a time that is more than 5 minutes from a pass over the area is refused before the order, and the nearest pass is named; on dates where the calculated orbit is not tested there is only a warning. Before, a wrong time became the time of the clouds in the picture.
- Cyclone tab: closer than 20° to the equator the limit for an explosive cyclone is no longer used; the largest fall in 24 hours is still shown. Before, the limit was almost zero there, and a small fall looked explosive.
- Cyclone tab: a damaged AVHRR file no longer stops the cloud picture. The next nearest AVHRR image is taken, or else Meteosat, and a message names the skipped file.
- `avhrr_get.py`: an AVHRR image with no data at all no longer counts as downloaded. A new one does not get its final name, and a message says that the image is empty; if an empty one is already saved, the image is ordered again under a new name.
- `avhrr_get.py`: an AVHRR image whose size does not fit its longitudes and latitudes no longer counts as downloaded. A new one does not get its final name, and a message says what is wrong; if such a file is already saved, the image is ordered again under a new name. Before, the program said "already there", but the map could not use the file.
- Cyclone tab: where the centre moves more than 100 km in one hour, a warning under the path names the hours and the distance, because the path may have changed to another low there. The path itself is not changed. Before, nothing was said.
- `era5_get.py`: an ERA5 order that was interrupted (internet, computer off, "Cancel") is no longer sent a second time. The order number is saved in `data/era5`, and the next run with the same command waits for that order and downloads it. Before, a new order was sent and the old one stayed waiting at Copernicus.
- `ascat_get.py`: a small area (under about 125 km) that lies between two of the saved scan lines is no longer missed. The positions of the lines between are worked out from the saved ones, with no extra download. Before, the program could say that the orbit does not cross the area.
- `ascat_get.py`: a whole orbit saved in the older netCDF format, which the picture cannot read, no longer stops the download of the lines that the picture needs. The file stays, and a message names it. With `--whole` it still counts, so the same file is not downloaded twice.
- Meteosat images: "Cancel" or "Exit" just after the order was sent, before EUMETSAT gave its number, no longer leaves the order at EUMETSAT: the program waits for the number, then deletes the order. If an order cannot be deleted, a note with its number is kept in `data/meteosat`, and the Cyclone tab shows a warning with the button "Delete again". Before, nothing was said.
- Cyclone tab: if the first centre is more than 200 km from the given place, a warning names the distance, because it may be another low. The path itself is not changed. Before, the distance was only part of an ordinary sentence.
- `era5_get.py`: if a finished ERA5 order gives a file that is not NetCDF4, its saved order number is removed, and the next run sends a new order. Before, every next run took the same order and the same file again. The file is kept as `.part`, as before.
- `avhrr_get.py`: an AVHRR image whose numbers are not the expected radiance (the middle temperature of the image is not between 180 and 330 K) no longer counts as downloaded. A new one does not get its final name, and a message says what is wrong; if such a file is already saved, the image is ordered again under a new name. Before, the program said "already there", but the map refused the file. The downloader and the Cyclone tab now use the same calculation.

### Changed
- Exit: if a download is running in the Download or the Cyclone tab, the program asks first: "Close" stops the download and the program, "Go back" lets it go on. Without a download it closes at once, as before.
- All tabs: the fields take only values that make sense. Latitude and longitude have at most 2 digits after the point and stay on the globe; the radius is 1-2000 km, the time gap at most 1440 minutes, and dates end today (UTC). A digit too many is not taken.
- All tabs: while a field is red (value not accepted), the search, follow, draw and download buttons of that tab wait, and a message names the field. Before, the program went on with the last good value.
- Cyclone tab: the lines of latitude and longitude on the cloud picture are darker, with a thin white edge, so that they are seen on any cloud colour.
- Cyclone tab and Download tab: a new list of passes starts with nothing ticked. "Select all" ticks them all.
- Interface: the language chosen last is remembered for the next start (`data/interface.json`).
- Cyclone tab: "Draw the picture" now comes first after a pass is chosen; the button for the satellite data stands below the picture and is called "Download the AMSR3 data of this pass" (or AMSR2, GMI). The Download tab then shows only what matters for this pass, with "Back to the cyclone" and "Show all settings".
- Cyclone tab: the list of satellite passes is saved in `data/cyclone_passes`. For the same path it appears at once, without internet; JAXA's catalogue is asked again only on request, and the older lists are kept. If a new search fails, the list already shown stays.
- Cyclone tab: when a list of passes is shown, the search button stands below its message and is called "Search the catalogue again". A search that is running can be cancelled; the list already shown stays.
- Download tab and `amsr3_get.py`: nothing is downloaded twice. If a pass is already saved for the same or a larger area, only its missing channels are downloaded, into a new file; if nothing is missing, there is no login. The traffic estimate counts only what is missing.
- `era5_get.py`: if the internet connection is lost, it keeps trying for up to about 17 hours instead of about 10 minutes.
- `era5_get.py`: nothing is downloaded twice. The files in `data/era5` are checked first, and only the missing variables, days and hours are ordered; `--dry-run` shows what is there and what is missing.
- `ascat_get.py`: nothing is downloaded twice. The positions of an orbit are saved once in `data/ascat`; after that only the missing scan lines of a pass are downloaded, and there is no login if nothing is missing. `--dry-run` shows what is there and what is missing.
- Cyclone tab: ASCAT wind of one pass that is saved in several parts is joined in the picture.
- Download tab: a running download can be cancelled. The connection is closed at once, the finished passes stay, and the pass being read leaves no file. The other tabs can be used while it runs.
- Cyclone tab: "Accept this path" also saves the cyclone, with a name if you give one. The new list "Saved cyclones" at the top of the tab shows them in order of time and opens one with its path and passes, without internet. Cyclones whose passes were searched before are in the list too. "Remove from the list" leaves all data in place.

## 0.3.0 - 2026-12-26

### Added
- Cyclone tab: follows the centre of a past cyclone from one place and time in ERA5 pressure, with a map and a table.
- Cyclone tab: after the path is accepted, lists the passes of AMSR2, AMSR3 and GMI over the moving centre, with small maps and ticks; one pass at a time can be taken to the Download tab.
- Cyclone tab: a picture for the time of the chosen pass with clouds (Himawari-9), pressure lines (ERA5 and JMA), wind (ASCAT) and centres; each layer can be hidden and shows its own time.
- Cyclone tab: under the picture, four small maps from ERA5: water vapour, cloud liquid water, precipitation in one hour and in 24 hours. ERA5 precipitation files of different areas can lie together in `data/era5`.
- Cyclone tab: the commands shown for missing data start with `py` on Windows and with `python3` on Mac and Linux.
- Download and Cyclone tabs: "Select all" and "Deselect all" above the list of passes.
- Download tab: shows a rough estimate of the traffic before the download.
- `era5_get.py`: water vapour, cloud liquid water and precipitation can be downloaded too (`--vars`), and only chosen hours (`--hours`).
- `ascat_get.py`: downloads ASCAT wind speed and direction (Metop-B, Metop-C), only the part of a pass over an area. NASA Earthdata account needed.
- `himawari_get.py`: downloads Himawari-9 infrared images (cloud temperature), only the strips needed. No account. The sizes are checked before the download.
- `era5_get.py`: downloads ERA5 sea level pressure and wind over an area (hourly, Copernicus account needed). The size is checked before the download.
- Map tab: draws the areas saved by the Download tab (`data/..._subsets`) too. They are in the file list, marked "downloaded area"; each channel in the file has its own box, and the map area is filled in from the file.
- Map tab: "Colour scale" sets the colours of each map by itself, the same for V and H, or fixed per channel for all instruments and dates (for land and water, or for open sea). The sliders now go from 50 to 350 K on every map.
- The shoreline file of Kara-Bogaz-Gol is included, so the maps show the shoreline without any extra step.
- Licence: MIT for the program. The shoreline file keeps the licence of its source (GSHHG, LGPL).

### Changed
- Map tab: the shoreline file is now chosen in "Advanced settings" in the sidebar.
- The Download tab is now the last tab on the right.
- The Exit button also closes the browser tab of the program, where the browser allows it.
- The Russian texts of the interface, maps and pictures are rewritten in clearer language.
- Map tab: a map with an ICESat-2 track is redrawn several times faster after a change of colours, and the pictures are not made again when nothing in them has changed.

### Fixed
- Map tab: if a picture cannot be saved, a plain message says why, instead of an error page.
- Cyclone tab: passes up to 30 minutes before the first or after the last hour of the path are found too, so a path of one single hour can have passes.
- `himawari_get.py`: after a lost connection the message names the unfinished file.
- Cyclone tab: for a cyclone just east of the 180 meridian, the suggested ERA5 area is no longer cut at 180.
- Maps outside Kara-Bogaz-Gol: the title gives the box (for example "50-60 N, 160-175 E") instead of "Kara-Bogaz-Gol", and the shoreline is drawn there too, from the world shoreline file.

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
