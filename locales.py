"""
Coincidence GUI — EN/RU interface text.
Exports:
  _T          — {"en": {...}, "ru": {...}} dict of all UI strings
  _ru_plural  — Russian plural-form helper, used by several RU string lambdas
  _h_min      — minutes as hours and minutes
"""

import re

_T = {
"en": {
  "title":        "🛰️ Coincidence",
  "subtitle":     ("Near-simultaneous satellite observations of one area: "
                   "AMSR2, AMSR3 and ICESat-2."),
  "folder":       lambda p: f"Project folder: `{p}`",
  "offline":      ("Only the pair search, the GMI search, the search for passes over a cyclone, the "
                   "download buttons in the Cyclone tab and the Download tab use the internet. "
                   "The rest only shows files already in the folder."),
  "adv":          "⚙️ Advanced settings",
  "adv_remember": "Remember keys and passwords on this computer",
  "adv_remember_help": ("For EUMETSAT (Meteosat images) and NASA Earthdata (ASCAT wind). You type them once, in "
                        "the window of the download command. Windows then keeps them, encrypted, in its Credential "
                        "Manager; nothing secret is written into the project folder. Any program of your Windows "
                        "user can read them."),
  "adv_forget":   "Delete saved logins",
  "adv_remember_msg": {"gone": "The saved logins are deleted.", "fail": "This did not work. Nothing else was changed."},
  "adv_gmi":      "Where to search for GMI passes",
  "adv_gmi_help": ("JAXA is the usual choice. NASA lists the same passes; use it if JAXA does "
                   "not answer. The covered part of the area can differ, because the two "
                   "catalogues draw the outline of a pass differently."),
  "tab_pairs":    "📡 AMSR2 / AMSR3 pairs",
  "tab_ice":      "🔦 ICESat-2 crossings",
  "tab_gmi":      "🌧️ GMI passes",
  "tab_map":      "🗺️ Map",
  "tab_get":      "⬇️ Download",
  "csv_fail":     lambda n: f"The file `{n}` could not be read as a results table.",
  "file":         "Results file",
  "no_files":     lambda pat: f"No file matching `{pat}` in the folder.",
  "not_local":    ("Stopped for safety: the interface was started so that other computers in the "
                   "network can open it. Start it with start_coincidence.pyw or start_coincidence.bat."),
  # pairs
  "pairs_help":   ("Each row is one AMSR2 overpass and one AMSR3 overpass of the area "
                   "in the same direction (day or night). Gap = AMSR3 time minus AMSR2 time."),
  "ps_title":     "🔍 New search for pairs",
  "ps_help":      ("Asks the JAXA catalogue for the AMSR2 and AMSR3 L1B passes over the area in "
                   "the chosen days and pairs them (same direction, at most 100 min apart). "
                   "The result is written to a new file. Covered part = part of the area inside "
                   "the outline of the pass given by the catalogue (rough); the exact part is "
                   "known only from the data (Download tab). No login is needed."),
  "ps_cover":     "Smallest part of the area inside each pass (AMSR2 and AMSR3), %",
  "ps_search":    "🔍 Search pairs",
  "ps_running":   "Asking the JAXA catalogue (one request per month and instrument)…",
  "ps_saved":     lambda name, n: (f"Pairs found: {n}. Saved as `{name}`."),
  "ps_area":      lambda t: f"Area: {t}",
  "gap":          "Time gap between AMSR2 and AMSR3, minutes (absolute value)",
  "pass":         "Pass",
  "pass_all":     "All",
  "pass_day":     "Day (ascending)",
  "pass_night":   "Night (descending)",
  "n_pairs":      lambda n, total: f"{n} of {total} pairs shown",
  # icesat-2
  "ice_help":     ("Each row is one ICESat-2 crossing of the point and the nearest "
                   "AMSR2/AMSR3 pair. \"Predicted\" rows come from the orbit repeat cycles."),
  "only_obs":     "Observed crossings only",
  "n_cross":      lambda n, total: f"{n} of {total} crossings shown",
  "observed":     "observed",
  "predicted":    "predicted",
  # gmi
  "gmi_help":     ("Each row is one pass of GMI (GPM satellite) over the area. GMI passes at a "
                   "different hour each day. Times are estimates (about 1-2 min)."),
  "gs_title":     "🔍 New search for GMI passes",
  "gs_help":      lambda src: (
      f"Asks the {src} catalogue for the GMI L1B passes over the area in the chosen days. "
      "The result is written to a new file; no data are downloaded and no login is needed. "
      "With a pairs list, each pass is compared with the nearest AMSR2/AMSR3 pair in it: "
      "choose a list for the same area and days. "
      "The catalogue (JAXA or NASA) is chosen in \"Advanced settings\" on the left."),
  "gs_cover":     "Smallest part of the area inside each pass (rough), %",
  "gs_pairs":     "Compare with a pairs list",
  "gs_no_pairs":  "No comparison",
  "gs_gap":       "Close = at most … minutes from both",
  "gs_running":   lambda src: f"Asking the {src} catalogue…",
  "gs_saved":     lambda name, n: (f"GMI passes found: {n}. Saved as `{name}`."),
  "gs_only":      "Only passes close to both AMSR2 and AMSR3",
  # map
  "map_help":     ("Brightness temperature, V and H polarisation, from a local AMSR3, AMSR2 "
                   "or GMI L1B file, or from an area saved by the Download tab. Violet is cold (water), "
                   "red is warm (land). Black line: shoreline. White dots: ICESat-2 track. Grey: AMSR3 "
                   "pixels left out because of radio interference; in a downloaded area, all missing "
                   "pixels. GMI has no H channel at 23.8 GHz."),
  "subset":       "downloaded area",
  "map_no_ch":    "Tick at least one channel.",
  "no_fixed":     lambda f: f"No fixed colours have been measured for {f}: each of these maps keeps its own scale.",
  "nc":           lambda inst: f"{inst} L1B file",
  "map_set":      "Channels",
  "map_set_opt":  lambda fs: " / ".join(fs) + " GHz",
  "track":        "ICESat-2 track to show on the map",
  "no_track":     "No track",
  "shore":        "Shoreline file",
  "shore_help":   ("Used in the Map tab. Where this file does not reach, the world shoreline is "
                   "drawn. A new choice shows after \"Draw map\"."),
  "box":          "Map area, degrees",
  "west": "West", "east": "East", "south": "South", "north": "North",
  "box_bad":      "West must be less than East, and South less than North.",
  "draw":         "Draw map",
  "map_prev":     "◀ Previous",
  "map_next":     "Next ▶",
  "map_group":    lambda i, n: f"Map {i} of {n} from this download",
  "drawing":      "Reading the file and drawing…",
  "save":         "💾 Save PNG to the folder",
  "saved":        lambda name: f"Saved as `{name}`.",
  "map_of":       lambda name: f"Map from `{name}`",
  "map_fail":     lambda name: f"The map could not be drawn: `{name}` is damaged or not the expected kind of file.",
  "scale":        "Colour scale",
  "scale_opt":    ["Each map its own", "V and H the same", "Fixed per channel"],
  "scale_help":   ("Sets where the handles below start; you can still move them. "
                   "\"Each map its own\": from the coldest to the warmest pixel of that map. "
                   "\"V and H the same\": one span for both maps of a frequency. "
                   "\"Fixed per channel\": the same colours for AMSR2, AMSR3, GMI and all dates."),
  "region":       "Fixed scale for",
  "region_opt":   ["Land and water", "Open sea"],
  "region_help":  ("\"Open sea\" shows small differences over the sea; land and sea ice then "
                   "mostly take the warmest colour, and so can a strip of sea along the coast."),
  "span":         "Colour span, K",
  "span_help":    ("Violet = left handle, red = right handle. Move them closer together to see "
                   "small differences. Pixels outside the span keep the end colour. The saved "
                   "PNG has the same colours."),
  "span_reset":   "Reset the handles",
  "span_bad":     "Move the two handles apart.",
  "redraw":       "The map was drawn in the other language. Click \"Draw map\" to redraw it.",
  "depth_of":     lambda name: f"Depths along the ICESat-2 track `{name}`",
  "depth_fail":   lambda e: f"The depth picture could not be drawn: {e}",
  "dl_depth":     "⬇ Depth picture (PNG)",
  "dl_depth_help": ("Downloads this picture through the browser (to its download folder). "
                    "Nothing is written to the project folder."),
  "asc": "ascending", "desc": "descending", "orbit_start": "start of the orbit",
  # download
  "get_help":     ("Finds the passes over the area in the chosen days and downloads only the area "
                   "and the chosen channels: a small .nc file and one .txt file per frequency. "
                   "The whole file is not downloaded."),
  "get_inst":     "Instrument",
  "get_start":    "First day (UTC)",
  "get_end":      "Last day (UTC)",
  "get_area":     "Area",
  "get_box":      "Rectangle",
  "get_circle":   "Circle",
  "get_lon":      "Centre longitude, °E",
  "get_lat":      "Centre latitude, °N",
  "get_radius":   "Radius, km",
  "get_cover":    "Smallest part of the area that must have data, %",
  "get_chans":    "Channels",
  "get_amsr2":    ("AMSR2 needs more traffic than AMSR3: about 5–7 MB per pass for two channels. "
                   "Pixels with radio interference are not marked."),
  "get_gmi":      ("GMI passes at a different hour each day. There is no H channel at 23.8 GHz. "
                   "The channels at 166 and 183 GHz cannot be downloaded here yet."),
  "ghz":          lambda f: f"{f} GHz",
  "get_user":     "G-Portal user name",
  "get_key":      "Private key file (full path)",
  "get_key_help": ("The key is read only by ssh and never saved. After a login that works, the user name "
                   "and this path are remembered on this computer (data/download_login.json)."),
  "get_out":      lambda p: f"Files are written to `{p}`.",
  "get_bad_area": "Check the area: West < East, South < North, radius 1–2000 km.",
  "get_no_box":   ("This circle crosses the 180° meridian or a pole. The program cannot search there: "
                   "choose a smaller radius or another centre."),
  "get_bad_dates": "The last day must not be before the first day.",
  "red_field":    "Correct the red field first: “{}”.",
  "get_search":   "🔍 Search passes",
  "get_searching": "Asking the JAXA catalogue…",
  "get_found":    lambda n: f"Passes found: {n}. Times are estimates.",
  "tick_all":     "Select all",
  "tick_none":    "Deselect all",
  "get_ticked":   lambda n, m: f"Ticked: {n} of {m}. Only the ticked passes are downloaded.",
  "get_mb":       lambda mb, top: (f"Expected traffic: roughly {mb:.0f} MB in all (an estimate). A pass that needs "
                                   f"more than {top} MB is stopped."),
  "get_from_cy":  lambda inst, t: (f"Filled in from the Cyclone tab: {inst}, {t} UTC. Choose the channels, check "
                                   "the user name and the key file, then click \"Download the area\". "
                                   "There is no need to search again."),
  "get_none":     "No pass found.",
  "get_research": "The settings changed. Click \"Search passes\" again.",
  "get_short":    lambda inst, t, lat, lon, r: (f"**{inst}, {t} UTC.** Circle around the cyclone centre: "
                                                f"{_place(lat, lon, 'NSEW')}, radius {r:.0f} km."),
  "get_back":     "⬅ Back to the cyclone",
  "get_all":      "Show all settings",
  "get_need_short": "Choose at least one channel. The user name and the key file are needed too.",
  "get_need":     "Enter the user name and the key file, choose at least one channel and tick at least one pass.",
  "get_go":       "⬇️ Download the area",
  "get_running":  "Downloading…",
  "get_stopping": "Stopping…",
  "get_cancel_help": ("You can use the other tabs meanwhile. After \"Cancel\" the finished passes stay in the "
                      "folder; the pass being read leaves no file."),
  "get_cancelled": lambda n: (f"Download cancelled. Passes not downloaded: {n}. If you download again, "
                              "the saved ones are not taken a second time."),
  "get_maps":     ("Map: blue is the strip of the pass, the red line is the area, the dark line is the "
                   "shoreline. Double-click a map to enlarge it. The edge of the strip is an estimate."),
  "get_no_maps":  "No maps: the file world_shoreline.npz is missing or damaged. The download works without it.",
  "get_cols":     {"tick": "Download", "map": "Map", "time": "Time over the area (UTC)", "pass": "Pass", "file": "File"},
  "get_why":      lambda kind: {
      "nasa":         "The NASA catalogue did not answer, or its answer could not be used. Try again later.",
      "catalogue":    "The JAXA catalogue did not answer, or its answer could not be used. Try again later.",
      "no_ssh":       ("The ssh program was not found. In Windows: Settings → System → Optional "
                       "features → add \"OpenSSH Client\"."),
      "bad_user":     "The user name may contain only Latin letters, digits and . _ - @",
      "no_key":       "The key file was not found. Give the full path, e.g. C:\\keys\\privatekey.key",
      "ppk_key":      "This is a PuTTY key (.ppk). Use the OpenSSH key file (privatekey.key).",
      "key_open":     ("ssh refuses the key because other users can read it. Fix it once in "
                       "PowerShell: icacls \"KEY FILE\" /inheritance:r /grant:r "
                       "\"$env:USERDOMAIN\\$($env:USERNAME):(R)\""),
      "key_bad":      ("ssh cannot use the key file: wrong format, or the key has a password. "
                       "Use the OpenSSH key without a password."),
      "key_refused":  ("The server refused the login: wrong user name, this key is not "
                       "registered for this user at G-Portal, or the key has a password."),
      "host_unknown": ("This computer does not know the JAXA server key yet. Connect once with "
                       "plain sftp, check that the key is SHA256:R4U9CMPo2RaB0ODvAxxUoyzVB7Fc0O3cPJIUclSp+rw, "
                       "answer yes, type bye, then try again."),
      "host_nocheck": ("The JAXA server key could not be checked (program ssh-keygen, part of the "
                       "OpenSSH Client of Windows). Nothing was downloaded."),
      "host_changed": ("STOPPED FOR SAFETY: the JAXA server key is not the recorded one "
                       "(SHA256:R4U9…+rw). Nothing was downloaded. Do not continue until JAXA "
                       "confirms a key change."),
      "no_dns":       "The server name was not found: no internet, or the name server does not answer.",
      "no_connect":   ("The JAXA SFTP server did not let us in (no answer, or the connection was "
                       "cut). This server is often unstable: try again later."),
      "server_cut":   ("The JAXA server closed the connection. This server is often unstable: "
                       "try again later."),
      "timeout":      "The JAXA server did not answer for 60 s. Try again later.",
      "bad_name":     "The catalogue gave an unexpected file name; it was not used.",
      "not_found":    "The file is not on the SFTP server (moved, or not published yet).",
      "bad_file":     "The file could not be read as an L1B file of this instrument.",
      "too_much":     "This pass would need too much traffic; it was stopped.",
      "write":        "The result could not be written (disk full, or no permission in the folder).",
  }.get(kind, "Unexpected error: see the technical details."),
  "get_details":  "Technical details",
  "get_have":     lambda n, m: f"Already there: {n} of the {m} ticked passes. They are not downloaded again.",
  "get_there":    "Already there, not downloaded again:",
  "ghz_list":     lambda names: f"{names} GHz",
  "get_result":   lambda w, h, sk, f, mb: (f"Passes written: {w}, already there: {h}, skipped: {sk}, failed: {f}. "
                                        f"Read {mb:.1f} MB."),
  "get_show":     lambda n: "🗺️ Show the map" if n == 1 else f"🗺️ Show the maps ({n})",
  "get_show_help": "Opens the Map tab with the first file. \"Previous\" and \"Next\" there lead to the others.",
  "get_skip_no_pixel": "no pixel in the area",
  "get_skip_low_cover": "too little of the area has data",
  "get_skipped":  "Skipped (nothing wrong):",
  "get_failed":   "Failed:",
  # help and exit
  "btn_help":     "❓ Help",
  "help_title":   "Help",
  "help_text":    (
      "**What the program does.** It finds times when different satellites observe "
      "the same area close in time, and shows the results.\n\n"
      "**📡 AMSR2 / AMSR3 pairs.** \"New search for pairs\" asks the JAXA catalogue for "
      "the passes over an area (rectangle or circle) in the chosen days and writes a new "
      "pairs file; a pass is left out if less of the area lies inside it than you asked "
      "for. To see the result of an earlier search again, choose it in the list "
      "\"Results file\". Use the slider to choose the time gap, and the buttons to choose "
      "day or night passes.\n\n"
      "**🔦 ICESat-2 crossings.** Shows when ICESat-2 passed over the area and which "
      "AMSR2/AMSR3 pair was nearest in time. \"Predicted\" rows are future passes, "
      "calculated from the orbit. This tab only shows saved results; a new search cannot be "
      "started here yet.\n\n"
      "**🌧️ GMI passes.** \"New search for GMI passes\" lists when GMI (GPM satellite) "
      "passed over the area and writes a new file. Choose a pairs list to see which passes "
      "are close in time to both AMSR2 and AMSR3. The search uses the JAXA catalogue; "
      "\"Advanced settings\" on the left switches it to NASA.\n\n"
      "**⬇️ Download.** Choose the instrument, the days, the area (rectangle or circle), "
      "the smallest covered part of the area and the channels. \"Search passes\" lists "
      "the passes; \"Download the area\" reads only the area and the chosen channels "
      "from each file on the JAXA server and writes a small .nc file and one .txt file "
      "per frequency to the folder data\\amsr3_subsets, data\\amsr2_subsets or "
      "data\\gmi_subsets. A pass is skipped if less of the area "
      "has data than you asked for.\n\n"
      "**🗺️ Map.** Choose the instrument (AMSR3, AMSR2 or GMI), the channels, a file, a track "
      "and the map area, then click \"Draw map\". \"Save PNG\" writes the picture to the "
      "folder results\\maps. With a track, a depth picture follows under the map: "
      "photon density and ATL13 depths (red dots), or the ATL13 depths alone if the "
      "track has no photons file; its button downloads it as a PNG.\n\n"
      "**🌀 Cyclone.** \"Saved cyclones\" at the top lists the cyclones you accepted before, in order of time; "
      "\"Open\" brings one back with its path and passes. For a new one, give the place and time (UTC) of a past cyclone and click \"Follow\": "
      "a map and a table show the path of its centre in the ERA5 pressure. If the "
      "pressure is not in the folder, one button downloads it, together with JMA pressure: "
      "a rough first path from JMA appears while ERA5 is still waiting. When you "
      "have accepted the path, \"Search passes\" lists the passes of AMSR2, AMSR3 and GMI over "
      "the moving centre; tick the ones you need. \"Draw the picture\" "
      "makes a map for the time of the chosen pass, or for a time typed by hand (no list of passes "
      "needed): clouds, pressure lines, wind and centres; "
      "each layer can be hidden. Under it are four small maps from ERA5: water vapour, cloud "
      "water, precipitation in one hour and in 24 hours. The last button of the tab opens the "
      "Download tab for the satellite data of the chosen pass, with a circle around the centre; "
      "the picture does not need these data.\n\n"
      "**Files.** Data are kept in the folder data, results in the folder results "
      "(one subfolder per kind, e.g. results\\maps); files left at the top of the "
      "project folder are found too. The program never changes or replaces a file; "
      "a new result always gets a new name.\n\n"
      "**Exit.** The \"Exit\" button stops the program. Then close the browser tab."),
  "btn_exit":     "⏹  Exit",
  "exit_help":    "Close the program",
  "exit_sure":    "A download is still running. Close the program?",
  "exit_sure_help": "If you close it, the download stops. Files that are already complete are kept.",
  "exit_yes":     "Close",
  "exit_no":      "Go back",
  "shutting":     "The program is stopped. You can close this tab.",
  # cyclone
  "tab_cyclone":  "🌀 Cyclone",
  "cy_help":      ("Give one place and time (UTC) near the centre of a past cyclone. The program "
                   "finds the nearest centre in the ERA5 sea level pressure and follows it hour by "
                   "hour, forward and back. The path is made only from files already in data\\era5."),
  "cy_lat":       "Latitude, ° (south: minus)",
  "cy_lon":       "Longitude, ° (west: minus)",
  "cy_day":       "Day",
  "cy_time":      "Time, UTC",
  "cy_follow":    "🌀 Follow",
  "cy_running":   "Following the centre…",
  "cy_need":      lambda mb, jma: (f"No ERA5 pressure for this place and time. Needed: about {mb:.0f} MB "
                                   "(pressure and wind)."
                                   + (f" With it, about {jma:.1f} MB of JMA pressure for a quick first path."
                                      if jma else "")),
  "cy_load":      "⬇ Download ERA5 and JMA",
  "cy_load_busy": "Another download is running. Wait until it ends, or cancel it.",
  "cy_era5_stage": {"start": "**ERA5: starting…**",
                    "queue": "**ERA5: waiting in the queue of the Copernicus server.** This can take many minutes.",
                    "prepare": "**ERA5: the Copernicus server is preparing the file…**",
                    "load": "**ERA5: downloading the file…**"},
  "cy_jma_start": "**JMA: starting…**",
  "cy_jma_stage": lambda n, m: f"**JMA: file {n} of {m}…**" if m else "**JMA: all files are already there.**",
  "cy_load_time": lambda t: (f"Time passed: {t}. You can use the other tabs meanwhile. "
                             "The paths appear by themselves when their files are here."),
  "cy_load_done": {"era5": "The ERA5 data are in data\\era5.", "jma": "The JMA data are in data\\jra3q."},
  "cy_load_cancelled": ("The download was cancelled. Files that were already complete are kept; an "
                        "unfinished one (.part) is not used."),
  "cy_load_why":  {"era5": {
                   "library": ("The Python library cdsapi is missing. Install it once in PowerShell: "
                               "py -m pip install \"cdsapi>=0.7.7\""),
                   "key": ("Copernicus did not accept your access key, or the file .cdsapirc in your home "
                           "folder is missing or incomplete. See README, \"Accounts\"."),
                   "licence": ("The ERA5 licence is not accepted yet. Accept it once on the Copernicus "
                               "website, at the bottom of the \"Download\" page of ERA5."),
                   "late": ("Copernicus does not have ERA5 data for these days yet. They appear about "
                            "5 days late."),
                   "big": "Not downloaded: the file is larger than the limit of 25 MB.",
                   "net": "No connection to the Copernicus server, or it was lost. Try again later.",
                   "other": "The ERA5 download failed. The reason is in the technical details."},
                   "jma": {
                   "late": ("Some JMA files for these days are not on the server; the newest days can be "
                            "missing. The ERA5 path does not need them."),
                   "big": "The JMA files were not downloaded: they are larger than the limit of 25 MB.",
                   "net": ("No connection to the server with the JMA files, or it was lost. The ERA5 path "
                           "does not need them."),
                   "other": ("The JMA download failed. The reason is in the technical details. The ERA5 "
                             "path does not need these files.")}},
  "cy_by_hand":   "Run it by hand",
  "cy_by_hand_help": ("Run these commands in the project folder, then click \"Follow\" again. The second "
                      "one (JMA) is only for the first path and for the JMA lines in the picture."),
  "cy_first":     "First path from JMA, every 6 hours",
  "cy_first_help": ("This is a rough path until the ERA5 pressure is here. The hourly ERA5 path then takes "
                    "its place; after that you can accept it and search for passes."),
  "cy_first_found": lambda n, t, km: (f"Number of JMA times: {n}. The nearest JMA time is {t} UTC; its centre "
                                      f"is {km:.0f} km from the given place."),
  "cy_first_none": lambda km: (f"No low pressure centre within {km} km of this place at the nearest JMA "
                               "time. The ERA5 path can still find one."),
  "cy_first_note": ("Centre = lowest pressure on the coarse JMA grid (1.25°), so it can be roughly 100 km "
                    "off, and two lows close together can look like one. Source: JRA-3Q, JMA."),
  "cy_no_centre": lambda km: f"No low pressure centre within {km} km of this place at this time.",
  "cy_file":      "An ERA5 file could not be read.",
  "cy_bad":       lambda names: f"Files that could not be opened were left out: {names}",
  "cy_found":     lambda n, km: f"Path of the centre: {n} hours. The first centre is {km:.0f} km from the given place.",
  "cy_far":       lambda km: (f"The first centre is {km:.0f} km from the given place. It may be another low. "
                              "Check it on the map before you accept the path."),
  "cy_begin":     lambda t, why: f"Begins {t} UTC: {why}.",
  "cy_end":       lambda t, why: f"Ends {t} UTC: {why}.",
  "cy_long":      lambda km: (f"At the times below the centre moves more than {km} km in one hour. The path may have "
                              "changed to another low there. Check it on the map before you accept it."),
  "cy_long_step": lambda a, b, km: f"{a} – {b} UTC: up to {km:.0f} km in one hour",
  "cy_why":       {"kept": "as saved earlier", "data": "no pressure data beyond this hour",
                   "edge": "the centre is at the edge of the downloaded area",
                   "faded": "beyond this hour the low has no centre of its own",
                   "unsure": "beyond this hour it is not clear which centre is the right one"},
  "cy_shore":     "Shoreline",
  "cy_hourly":    "Centre, every hour",
  "cy_6hourly":   "Centre, every 6 hours",
  "cy_start":     "Start (nearest to the given place)",
  "cy_lowest":    "Lowest pressure",
  "cy_hpa":       "hPa",
  "cy_near":      lambda km, hpa: f"{km:.0f} km, {hpa:.1f} hPa",
  "cy_cols":      {"time": "Time (UTC)", "lat": "Latitude", "lon": "Longitude",
                   "hpa": "Pressure, hPa", "near": "Another centre near"},
  "cy_note":      ("Centre = lowest pressure on the ERA5 grid (0.25°), so the place moves in steps of up to "
                   "about 25 km. \"Another centre near\": a second clear low within 700 km; the path "
                   "does not jump to it."),
  "cg_head":      "Pressure in the centre",
  "cg_era5":      "ERA5, every hour",
  "cg_jma":       "JMA (JRA-3Q), every 6 hours",
  "cg_lowest":    lambda hpa, t: f"Lowest pressure: {hpa:.1f} hPa, {t} UTC",
  "cg_window":    lambda hpa: f"Largest fall in 24 hours: {hpa:.1f} hPa",
  "cg_limit":     lambda hpa, lat: f"Limit for an explosive cyclone at {lat:.1f}°: {hpa:.1f} hPa in 24 hours",
  "cg_time":      lambda year: f"Time, UTC ({year})",
  "cg_axis":      "Sea level pressure in the centre, hPa",
  "cg_result":    lambda fall, a, b, limit, lat, ratio: (
      f"Largest fall in 24 hours: **{fall:.1f} hPa**, from {a} to {b} UTC. Limit for an explosive cyclone at "
      f"the mean latitude of these hours ({lat:.1f}°): {limit:.1f} hPa. Fall / limit = **{ratio:.2f}**: "
      + ("**explosive**." if ratio >= 1 else "**not explosive** on this path.")),
  "cg_low_lat":   lambda fall, a, b, border: (
      f"Largest fall in 24 hours: **{fall:.1f} hPa**, from {a} to {b} UTC. "
      f"The limit for an explosive cyclone is not used closer than {border}° to the equator."),
  "cg_short":     "The path is shorter than 24 hours, so the fall in 24 hours cannot be given.",
  "cg_no_fall":   "On this path the pressure does not fall over any 24 hours.",
  "cg_note":      ("Limit: 24 hPa × sin(latitude) / sin(60°) in 24 hours (Sanders and Gyakum, 1980). Only the hours "
                   "of the path count: if it begins late, the real fall can be larger. ERA5 and JRA-3Q are models, "
                   "not measurements. The JMA grid is coarse (1.25°), so its lowest pressure can be a little too high."),
  "cg_no_jma":    "No JMA points: data\\jra3q has no JMA pressure of this low for these hours.",
  "cg_library":   "No JMA points: the Python library eccodes is missing or does not start.",
  "cg_saved":     lambda name: f"Saved as `{name}`.",
  "ct_head":      "Water vapour transport (ERA5)",
  "ct_hour":      "Hour (UTC)",
  "ct_title":     lambda t: f"Water vapour transport, whole air column, {t:%d.%m.%Y %H:%M} UTC",
  "ct_unit":      "Water vapour transport, kg/(m·s); white: below 250",
  "ct_path":      lambda a, b: f"Path of the cyclone, {a:%d.%m %H:%M} – {b:%d.%m %H:%M} UTC",
  "ct_centre":    lambda hpa: f"Centre at this hour, {hpa:.0f} hPa",
  "ct_no_centre": "No centre is marked: this hour is outside the path",
  "ct_top":       lambda v, lat, lon, km, r, whole: (
      f"Highest transport within {r} km of the centre: {v:.0f} kg/(m·s) at {abs(lat):.1f}° {'N' if lat >= 0 else 'S'}, "
      f"{abs(lon):.1f}° {'E' if lon >= 0 else 'W'}, {km:.0f} km from it"
      + ("" if whole else " (a part of this circle has no data)")),
  "ct_scale":     "1000 km",
  "ct_note":      ("ERA5 is a model, not a measurement. Colour begins at 250 kg/(m·s), the usual lower limit for an "
                   "atmospheric river; such a river is also at least 2000 km long and less than 1000 km wide. The "
                   "program does not decide this: compare the band with the 1000 km line. That line is exact in the middle of "
                   "the map; near the edges distances look up to about 10-20 % longer. Arrows show only the direction."),
  "ct_bad":       "The water vapour transport could not be read or drawn.",
  "cy_accept":    "✔ Accept this path",
  "cy_accept_help": ("Check the path. If it is right, accept it: then you can search for the satellite "
                     "passes. If not, change the place or time and click \"Follow\" again. An accepted "
                     "cyclone is saved in the list at the top of this tab."),
  "ca_title":     lambda n: f"📁 Saved cyclones ({n})",
  "ca_line":      lambda name, a, b, hpa, lat, lon: (
      (f"**{_plain(name)}** · " if name else "") + f"{a:%d.%m.%Y %H:%M} – {b:%d.%m.%Y %H:%M} UTC · "
      f"lowest pressure {hpa:.0f} hPa at {_spot(lat, lon)}"),
  "ca_open":      "Open",
  "ca_remove":    "Remove from the list",
  "ca_keep":      "Keep it",
  "ca_sure":      "Remove this cyclone from the list?",
  "ca_sure_help": "All downloaded data and the saved passes stay in the folder.",
  "ca_opened":    lambda line: f"Saved cyclone: {line}",
  "ca_name":      "Name of the cyclone (optional)",
  "ca_name_hint": "for example: Cyclone B",
  "ca_unsaved":   "The cyclone could not be saved in the list. You can go on working with it.",
  "cy_pass_title": "Satellite passes over the centre",
  "cy_pass_help": ("Finds in JAXA's catalogue the passes of AMSR2, AMSR3 and GMI that had the centre of the "
                   "cyclone inside their swath. The centre moves: its place at the time of each pass is "
                   "used. Passes up to 30 minutes before the first or after the last hour of the path count "
                   "too, with the centre at its place at that hour. "
                   "Only the catalogue is asked: no data are downloaded, no account is needed. "
                   "The list is saved: for the same path it appears at once, without internet."),
  "cy_again":     "🔍 Search the catalogue again",
  "cy_cancel":    "✖ Cancel",
  "cy_cancelled": "The search was cancelled. Nothing was saved.",
  "cy_pass_found": lambda n, mb: (f"Passes found: {n}. The times are estimates, good to a few minutes. "
                                  f"Received from the catalogue: {mb:.2f} MB."),
  "cy_pass_saved": lambda n, t, button: (f"Passes found: {n}. The times are estimates, good to a few minutes. "
                                         f"This is the saved list of the search of {t} UTC, shown without "
                                         f"internet. To ask JAXA's catalogue again, click \"{button}\"."),
  "cy_pass_unknown": lambda n: f"Files left out because the catalogue gives no usable time or outline: {n}.",
  "cy_pass_maps": lambda km: (f"Map: blue is the swath, the red circle is {km} km around the centre, the dark "
                              "line is the shoreline. Double-click a map to enlarge it. The edge of the "
                              "swath is an estimate."),
  "cy_pass_cols": lambda km: {
      "tick": "Use", "map": "Map", "time": "Time over the centre (UTC)", "inst": "Instrument",
      "pass": "Pass", "hpa": "Pressure, hPa", "lat": "Latitude, °", "lon": "Longitude, °",
      "cover": f"Covered within {km} km, %", "note": "Note"},
  "cy_ticked":    lambda n, m: f"Ticked: {n} of {m}.",
  "cy_tick_one":  "Tick a pass to draw its picture or download its data.",
  "cy_pick":      "Chosen pass (for the picture and the download)",
  "cy_for":       "Picture for",
  "cy_for_opts":  ["a pass from the list", "a time typed by hand"],
  "cy_for_none":  ("There is no pass to choose yet. Search the passes, or choose \"a time typed by hand\": "
                   "that needs no catalogue."),
  "cy_at_help":   lambda a, b: f"The time must lie inside the path: from {a:%d.%m.%Y %H:%M} to {b:%d.%m.%Y %H:%M} UTC.",
  "cy_at_out":    "This time is outside the path. Give a time inside it.",
  "cy_dl":        lambda inst: f"⬇️ Download the {inst} data of this pass",
  "cy_dl_help":   ("Brightness temperatures; the picture of the cyclone does not need them. Opens the Download "
                   "tab with this pass and a circle around the centre filled in. Nothing is downloaded yet."),
  "cy_dl_180":    lambda r: (f"The circle is reduced to {r:.0f} km: the Download tab cannot cross the 180° meridian."
                             if r else "This pass cannot be downloaded here: the centre is too close to the 180° "
                             "meridian, which the Download tab cannot cross."),
  "cm_head":      "Picture of the cyclone",
  "cm_help":      ("Clouds, pressure lines, wind and centres on one map, for the time of the chosen pass or the time "
                   "typed by hand. "
                   "Only files already in the folder data are used."),
  "cm_draw":      "🌀 Draw the picture",
  "cm_drawing":   "Reading the files and drawing…",
  "cm_layers":    {"clouds": "Clouds", "era5": "ERA5 lines", "jma": "JMA lines", "wind": "Wind",
                   "centres": "Centres"},
  "cm_colours":   "Cloud colours (cold to warm)",
  "cm_colour_names": {"yellow": "Blue to yellow", "red": "Blue to red", "grey": "Grey (cold clouds white)"},
  "cm_title":     lambda t: f"Cyclone, {t} UTC",
  "cm_when":      lambda t, m: f"{t:%d.%m %H:%M} UTC" + (
                      f" ({_h_min(abs(m), 'h', 'min')} {'later' if m > 0 else 'earlier'})" if m else ""),
  "cm_clouds":    lambda sat: f"Cloud temperature, K ({sat})",
  "cm_era5":      "ERA5 pressure, every 4 hPa",
  "cm_jma":       "JMA pressure (JRA-3Q), every 4 hPa",
  "cm_wind":      "ASCAT wind (full barb 5 m/s, flag 25 m/s)",
  "cm_main":      "Main centre",
  "cm_second":    "Second centre",
  "cm_moved":     "Main centre at the time of the wind",
  "cm_moved2":    "Second centre at the time of the wind",
  "cm_speed":     "Wind speed (ASCAT)",
  "cm_speed_title": lambda sat, when: f"Wind speed, ASCAT{f' on {sat}' if sat else ''}\n{when}",
  "cm_speed_unit": "Wind speed at 10 m, m/s",
  "cm_top":       lambda v, lat, lon, km: (f"Highest wind on the map: {v:.1f} m/s at {abs(lat):.1f}° {'N' if lat >= 0 else 'S'}, "
                                           f"{abs(lon):.1f}° {'E' if lon >= 0 else 'W'}, {km:.0f} km from the main centre"),
  "cm_speed_note": ("Measured by the satellite, one value every 12.5 km; the real detail is about 25 km. In the "
                    "strongest winds, above about 25 m/s, ASCAT usually reads too low. The centres are shown at the "
                    "time of the wind. Grey: land, ice, outside the swath, or values rejected by the quality check."),
  "cm_note":      ("The time of each layer is written on the picture, with its difference from the time of the pass. "
                   "ERA5 is calculated for the time of the pass from the two nearest hours; JMA is given every "
                   "6 hours. Pressure lines end where the downloaded area ends. High clouds near 57° N are drawn "
                   "about 20 km too far from the satellite."),
  "cm_no_clouds": lambda part, mb: (("A part of the cloud image is missing." if part else
                                     "No Himawari-9 image within 30 minutes of the pass.")
                                    + f" Needed: about {mb} MB."),
  "cm_no_meteosat": ("Himawari-9 does not see this place, and there is no Meteosat image within 30 minutes of the "
                     "pass. Needed: about 1.5 MB. EUMETSAT cuts out the area first; this usually takes a few minutes."),
  "cm_meteosat_key": ("The EUMETSAT key is not saved yet. Tick \"Remember keys and passwords on this computer\" in "
                      "\"Advanced settings\" on the left, then run these lines once in PowerShell and type the key "
                      "and the secret there. After that, a button here does the download. When the file is here, "
                      "click \"Draw the picture\" again."),
  "cm_order_left": lambda n, again: (("The Meteosat order could again not be deleted at EUMETSAT. " if again else
                                      "A Meteosat order was not deleted at EUMETSAT. ")
                                     + f"Order number: {n}. It takes up the limited space for orders there. "
                                     "To delete it, you need the internet and the saved EUMETSAT key."),
  "cm_order_again": "🗑 Delete again",
  "cm_order_deleting": lambda n: (f"The Meteosat order {n} is being deleted at EUMETSAT. This takes at least a minute; "
                                  "you can use the program in the meantime."),
  "cm_no_era5":   "No ERA5 pressure for this time in data\\era5.",
  "cm_no_jma":    ("No JMA pressure (JRA-3Q) within 3 hours of the pass. Needed: about 0.5 MB."),
  "cm_no_wind":   ("No ASCAT wind near the centre within 6 hours of the pass. ascat_get.py downloads it (about "
                   "0.5 MB per pass) but needs the time of the ASCAT pass; the program cannot find that time yet."),
  "cm_unseen":    "No clouds: neither Himawari-9 nor Meteosat sees this place.",
  "cm_library":   ("The JMA pressure cannot be read: the Python library eccodes is missing or does not start. "
                   "This command installs it (about 8 MB); then restart the program:"),
  "cm_bad":       lambda name: f"This layer is left out, its file could not be read: {name}.",
  "cm_avhrr_bad": "A damaged AVHRR file was skipped. Its name is under \"Technical details\".",
  "cm_small":     "Water vapour, cloud water and precipitation (ERA5)",
  "cm_maps":      {"vapour": "Total water vapour", "cloud": "Cloud liquid water",
                   "rain": "Precipitation in 1 hour", "rain24": "Precipitation in 24 hours"},
  "cm_units":     {"vapour": "kg/m²", "cloud": "kg/m²", "rain": "mm", "rain24": "mm"},
  "cm_span":      lambda a, b: f"{a:%d.%m %H:%M} – {b:%d.%m %H:%M} UTC",
  "cm_small_note": ("ERA5 is a model, not a measurement. Water vapour and cloud water are shown for the full hour "
                    "nearest to the pass; precipitation (rain and snow) for the hour with the pass and for the "
                    "24 hours up to the last full hour before it. The centres are shown at the time of the pass. "
                    "White: less than the first step of the scale. Grey: outside the downloaded area."),
  "cm_no_small":  lambda maps, mb: (f"No ERA5 data for: {', '.join(maps)}. Needed: about {mb:.1f} MB. "
                                    "Copernicus can take several hours to prepare a file."),
  "cm_job_load":  lambda s, mb: f"⬇ Download {_JOB[s]} (about {f'{mb:.0f}' if s == 'clouds' else f'{mb:.1f}'} MB)",
  "cm_job_stage": lambda s, n, m: f"**{_JOB[s]}: file {n} of {m}…**" if m else f"**{_JOB[s]}: starting…**",
  "cm_job_part":  lambda n, m: f" Order {n} of {m}.",
  "cm_job_time":  lambda t, gone: (f"For the pass on {t:%d.%m.%Y %H:%M} UTC. Time passed: {gone}. You can use the "
                                   "other tabs meanwhile. The picture is drawn again by itself when the files are here."),
  "cm_job_done":  {"clouds": "The Himawari-9 image is in data\\himawari.",
                   "meteosat": "The Meteosat image is in data\\meteosat.", "jma": "The JMA data are in data\\jra3q.",
                   "small": "The ERA5 data are in data\\era5."},
  "cm_job_why":   {"clouds": {
                   "late": "Some parts of this Himawari-9 image are not on the server.",
                   "big": "The image was not downloaded: it is larger than the limit of 25 MB.",
                   "net": "No connection to the server with the Himawari-9 images, or it was lost. Try again later.",
                   "other": "The Himawari-9 download failed. The reason is in the technical details."},
                   "meteosat": {
                   "key": "EUMETSAT refused the saved key and secret, or none is saved.",
                   "late": "EUMETSAT has no Meteosat image within 30 minutes of the pass.",
                   "big": "The image was not downloaded: it is larger than the limit of 5 MB.",
                   "net": "No connection to EUMETSAT, or it was lost. Try again later.",
                   "other": "The Meteosat download failed. The reason is in the technical details."},
                   "jma": {
                   "late": "This JMA file is not on the server; the newest days can be missing.",
                   "net": "No connection to the server with the JMA files, or it was lost. Try again later.",
                   "other": "The JMA download failed. The reason is in the technical details."}},
  # column names
  "cols": {
    "date_utc": "Date (UTC)", "pass": "Pass", "amsr2_utc": "AMSR2 (UTC)",
    "amsr3_utc": "AMSR3 (UTC)", "gap_min_amsr3_minus_amsr2": "Gap AMSR3−AMSR2, min",
    "note": "Note", "amsr2_quality": "AMSR2 quality", "amsr3_quality": "AMSR3 quality",
    "status": "Status", "icesat2_utc": "ICESat-2 (UTC)", "icesat2_dir": "Direction",
    "beams": "Beams", "n_points": "Points in box",
    "gap_min_icesat2_minus_amsr2": "Gap ICESat-2−AMSR2, min",
    "gap_min_icesat2_minus_amsr3": "Gap ICESat-2−AMSR3, min",
    "amsr2_cover_pct": "AMSR2 covers, %", "amsr3_cover_pct": "AMSR3 covers, %",
    "gmi_utc": "GMI (UTC)", "gmi_dir": "Direction", "cover_pct": "GMI covers, %",
    "match": "Close to both", "gap_min_gmi_minus_amsr2": "Gap GMI−AMSR2, min",
    "gap_min_gmi_minus_amsr3": "Gap GMI−AMSR3, min", "product": "Product",
    "size_mb": "File size, MB", "gmi_granule": "File",
  },
  "val": {"day (asc)": "day (asc)", "night (desc)": "night (desc)",
          "partial scene: time estimate unreliable": "partial scene: time estimate unreliable",
          "partial orbit: time estimate unreliable": "partial orbit: time estimate unreliable",
          "asc": "asc", "desc": "desc", "yes": "yes", "no": "no"},
},
"ru": {
  "title":        "🛰️ Coincidence",
  "subtitle":     ("Поиск близких по времени спутниковых наблюдений одного района: "
                   "AMSR2, AMSR3 и ICESat-2."),
  "folder":       lambda p: f"Папка проекта: `{p}`",
  "offline":      ("К интернету обращаются только поиск пар, поиск пролётов GMI, поиск "
                   "пролётов над циклоном, кнопки загрузки на вкладке «Циклон» и вкладка «Загрузка». "
                   "Всё остальное работает с файлами, "
                   "которые уже есть в папке."),
  "adv":          "⚙️ Дополнительные настройки",
  "adv_remember": "Запоминать ключи и пароли на этом компьютере",
  "adv_remember_help": ("Для EUMETSAT (снимки Meteosat) и NASA Earthdata (ветер ASCAT). Их нужно ввести один раз, "
                        "в окне команды загрузки. После этого они хранятся в зашифрованном виде в диспетчере "
                        "учётных данных Windows; в папку проекта ничего секретного не записывается. Прочитать "
                        "их может любая программа, запущенная под вашей учётной записью Windows."),
  "adv_forget":   "Удалить сохранённые ключи и пароли",
  "adv_remember_msg": {"gone": "Сохранённые ключи и пароли удалены.",
                       "fail": "Не получилось. Больше ничего не изменено."},
  "adv_gmi":      "Каталог для поиска пролётов GMI",
  "adv_gmi_help": ("Обычно используется каталог JAXA. В каталоге NASA те же пролёты: выберите его, "
                   "если JAXA не отвечает. Доля покрытия района может немного отличаться, потому что "
                   "границы полосы обзора в этих каталогах заданы по-разному."),
  "tab_pairs":    "📡 Пары AMSR2 / AMSR3",
  "tab_ice":      "🔦 Пролёты ICESat-2",
  "tab_gmi":      "🌧️ Пролёты GMI",
  "tab_map":      "🗺️ Карта",
  "tab_get":      "⬇️ Загрузка",
  "csv_fail":     lambda n: f"Не удалось прочитать таблицу результатов из файла `{n}`.",
  "file":         "Файл с результатами",
  "no_files":     lambda pat: f"В папке проекта нет файлов вида `{pat}`.",
  "not_local":    ("Работа остановлена в целях безопасности: программа запущена так, что её могут "
                   "открыть с других компьютеров сети. Запустите её с помощью start_coincidence.pyw "
                   "или start_coincidence.bat."),
  # pairs
  "pairs_help":   ("В каждой строке — пролёт AMSR2 и пролёт AMSR3 над районом в одном направлении "
                   "(оба дневные или оба ночные). Разница во времени — это время AMSR3 минус время AMSR2."),
  "ps_title":     "🔍 Новый поиск пар",
  "ps_help":      ("Программа находит в каталоге JAXA пролёты AMSR2 и AMSR3 (данные L1B) над районом "
                   "за выбранные дни и объединяет их в пары: направление одно и то же, разница во "
                   "времени не больше 100 минут. Результат сохраняется в новый файл. Покрытие района "
                   "оценивается приближённо, по границам полосы обзора из каталога; точное значение "
                   "можно узнать только по самим данным (вкладка «Загрузка»). Учётная запись не нужна."),
  "ps_cover":     "Минимальное покрытие района каждым пролётом (AMSR2 и AMSR3), %",
  "ps_search":    "🔍 Найти пары",
  "ps_running":   "Идёт поиск в каталоге JAXA (отдельный запрос на каждый месяц и прибор)…",
  "ps_saved":     lambda name, n: (f"Найдено пар: {n}. Результат сохранён в файл `{name}`."),
  "ps_area":      lambda t: f"Район: {t}",
  "gap":          "Разница во времени между AMSR2 и AMSR3 (без учёта знака), мин",
  "pass":         "Пролёт",
  "pass_all":     "Все",
  "pass_day":     "Дневной (восходящий)",
  "pass_night":   "Ночной (нисходящий)",
  "n_pairs":      lambda n, total: (f"Показано {n} из {total} "
                                    f"{_ru_plural(total, 'пары', 'пар', 'пар')}"),
  # icesat-2
  "ice_help":     ("В каждой строке — пролёт ICESat-2 над заданной точкой и ближайшая к нему по времени "
                   "пара AMSR2/AMSR3. Строки со статусом «прогноз» рассчитаны по периоду "
                   "повторения орбиты."),
  "only_obs":     "Только состоявшиеся пролёты",
  "n_cross":      lambda n, total: (f"Показано {n} из {total} "
                                    f"{_ru_plural(total, 'пролёта', 'пролётов', 'пролётов')}"),
  "observed":     "состоялся",
  "predicted":    "прогноз",
  # gmi
  "gmi_help":     ("В каждой строке — один пролёт GMI (спутник GPM) над районом. Время пролёта "
                   "меняется день ото дня. Оно указано приближённо, с точностью 1–2 минуты."),
  "gs_title":     "🔍 Новый поиск пролётов GMI",
  "gs_help":      lambda src: (
      f"Программа находит в каталоге {src} пролёты GMI (данные L1B) над районом за выбранные дни "
      "и сохраняет их список в новый файл. Сами данные не загружаются, учётная запись не нужна. "
      "Если выбрать список пар, для каждого пролёта будет найдена ближайшая по времени пара "
      "AMSR2/AMSR3; список должен относиться к тому же району и тем же дням. "
      "Каталог (JAXA или NASA) выбирается в «Дополнительных настройках» на панели слева."),
  "gs_cover":     "Минимальное покрытие района каждым пролётом (приближённо), %",
  "gs_pairs":     "Сравнить со списком пар",
  "gs_no_pairs":  "Не сравнивать",
  "gs_gap":       "Наибольшая разница во времени с AMSR2 и с AMSR3, мин",
  "gs_running":   lambda src: f"Идёт поиск в каталоге {src}…",
  "gs_saved":     lambda name, n: (f"Найдено пролётов GMI: {n}. Результат сохранён в файл `{name}`."),
  "gs_only":      "Только пролёты, близкие по времени и к AMSR2, и к AMSR3",
  # map
  "map_help":     ("Радиояркостная температура на поляризациях V и H по файлу L1B прибора AMSR3, AMSR2 "
                   "или GMI либо по району, сохранённому на вкладке «Загрузка». Фиолетовый "
                   "цвет соответствует низкой температуре (вода), красный — высокой (суша). Чёрная "
                   "линия — берег, белые точки — трасса ICESat-2. Серым показаны пиксели "
                   "AMSR3, исключённые из-за радиопомех, а на карте загруженного района — все пиксели "
                   "без данных. У GMI на частоте 23,8 ГГц нет канала H."),
  "subset":       "загруженный район",
  "map_no_ch":    "Отметьте хотя бы один канал.",
  "no_fixed":     lambda f: f"Для {f} постоянная шкала пока не определена: у каждой из этих карт своя шкала.",
  "nc":           lambda inst: f"Файл {inst} L1B",
  "map_set":      "Каналы",
  "map_set_opt":  lambda fs: " / ".join(f.replace(".", ",") for f in fs) + " ГГц",
  "track":        "Трасса ICESat-2 на карте",
  "no_track":     "Не показывать",
  "shore":        "Файл береговой линии",
  "shore_help":   ("Используется на вкладке «Карта». За пределами района, который охватывает этот файл, "
                   "показана береговая линия всего мира. Чтобы новый выбор появился на карте, нажмите "
                   "«Построить карту»."),
  "box":          "Границы карты, градусы",
  "west": "Запад", "east": "Восток", "south": "Юг", "north": "Север",
  "box_bad":      "Западная граница должна быть меньше восточной, а южная — меньше северной.",
  "draw":         "Построить карту",
  "map_prev":     "◀ Предыдущая",
  "map_next":     "Следующая ▶",
  "map_group":    lambda i, n: f"Карта {i} из {n} этой загрузки",
  "drawing":      "Читаю файл и строю карту…",
  "save":         "💾 Сохранить PNG в папку проекта",
  "saved":        lambda name: f"Карта сохранена в файл `{name}`.",
  "map_of":       lambda name: f"Карта построена по файлу `{name}`",
  "map_fail":     lambda name: f"Не удалось построить карту: файл `{name}` повреждён или имеет другой формат.",
  "scale":        "Цветовая шкала",
  "scale_opt":    ["Своя для каждой карты", "Общая для V и H", "Постоянная для канала"],
  "scale_help":   ("Определяет начальное положение ползунков; потом их можно передвинуть. "
                   "«Своя для каждой карты» — от самого холодного до самого тёплого пикселя этой карты. "
                   "«Общая для V и H» — один диапазон для обеих карт одной частоты. "
                   "«Постоянная для канала» — одинаковые цвета для AMSR2, AMSR3 и GMI на любую дату."),
  "region":       "Для чего нужна постоянная шкала",
  "region_opt":   ["Суша и вода", "Открытое море"],
  "region_help":  ("Шкала «Открытое море» выделяет небольшие различия температуры над морем. Суша и "
                   "морской лёд при этом почти целиком окрашены в цвет верхнего края шкалы; так же может "
                   "выглядеть и полоса моря вдоль берега."),
  "span":         "Диапазон цветовой шкалы, К",
  "span_help":    ("Левый ползунок задаёт температуру фиолетового цвета, правый — красного. Чем ближе "
                   "ползунки, тем заметнее небольшие различия. Пиксели за пределами диапазона окрашены "
                   "в крайние цвета шкалы. В сохранённом файле PNG цвета такие же."),
  "span_reset":   "Вернуть ползунки в начальное положение",
  "span_bad":     "Левый ползунок должен стоять левее правого.",
  "redraw":       "Подписи на карте сделаны на другом языке. Чтобы обновить их, нажмите «Построить карту».",
  "depth_of":     lambda name: f"Глубины вдоль трассы ICESat-2 `{name}`",
  "depth_fail":   lambda e: f"Не удалось построить график глубин: {e}",
  "dl_depth":     "⬇ Скачать график глубин (PNG)",
  "dl_depth_help": ("Браузер сохранит график в свою папку загрузок. "
                    "В папку проекта ничего не записывается."),
  "asc": "восходящий", "desc": "нисходящий", "orbit_start": "начало витка",
  # download
  "get_help":     ("Программа находит пролёты над районом за выбранные дни и загружает только данные "
                   "внутри района и только по выбранным каналам. Для каждого пролёта создаются "
                   "небольшой файл .nc и по одному файлу .txt на каждую частоту. Исходный файл целиком "
                   "не загружается."),
  "get_inst":     "Прибор",
  "get_start":    "Первый день (UTC)",
  "get_end":      "Последний день (UTC)",
  "get_area":     "Форма района",
  "get_box":      "Прямоугольник",
  "get_circle":   "Круг",
  "get_lon":      "Долгота центра, ° в. д.",
  "get_lat":      "Широта центра, ° с. ш.",
  "get_radius":   "Радиус, км",
  "get_cover":    "Минимальная доля района, для которой есть данные, %",
  "get_chans":    "Каналы",
  "get_amsr2":    ("Для AMSR2 требуется больше трафика, чем для AMSR3: около 5–7 МБ на пролёт при двух "
                   "каналах. Пиксели с радиопомехами не помечаются."),
  "get_gmi":      ("Время пролёта GMI меняется день ото дня. На частоте 23,8 ГГц нет канала H. "
                   "Каналы 166 и 183 ГГц здесь пока недоступны."),
  "ghz":          lambda f: f"{f.replace('.', ',')} ГГц",
  "get_user":     "Имя пользователя G-Portal",
  "get_key":      "Файл закрытого ключа (полный путь)",
  "get_key_help": ("Ключ читает только программа ssh; сам он нигде не сохраняется. После успешного входа "
                   "имя пользователя и путь к ключу запоминаются на этом компьютере "
                   "(data/download_login.json)."),
  "get_out":      lambda p: f"Файлы сохраняются в папку `{p}`.",
  "get_bad_area": ("Проверьте границы района: западная должна быть меньше восточной, южная — меньше "
                   "северной, радиус — от 1 до 2000 км."),
  "get_no_box":   ("Этот круг пересекает меридиан 180° или захватывает полюс. Искать в таком районе программа "
                   "не умеет: уменьшите радиус или выберите другой центр."),
  "get_bad_dates": "Последний день не может быть раньше первого.",
  "red_field":    "Сначала исправьте поле, выделенное красным: «{}».",
  "get_search":   "🔍 Найти пролёты",
  "get_searching": "Идёт поиск в каталоге JAXA…",
  "get_found":    lambda n: f"Найдено пролётов: {n}. Время указано приближённо.",
  "tick_all":     "Выбрать все",
  "tick_none":    "Снять выбор",
  "get_ticked":   lambda n, m: f"Отмечено пролётов: {n} из {m}. Будут загружены только отмеченные.",
  "get_mb":       lambda mb, top: (f"Ожидаемый трафик: всего примерно {mb:.0f} МБ (оценка). Если для одного пролёта "
                                   f"потребуется больше {top} МБ, его загрузка будет остановлена."),
  "get_from_cy":  lambda inst, t: (f"Параметры перенесены из вкладки «Циклон»: {inst}, {t} UTC. Выберите каналы, "
                                   "проверьте имя пользователя и файл ключа и нажмите «Загрузить данные». "
                                   "Искать пролёты заново не нужно."),
  "get_none":     "Пролёты не найдены.",
  "get_research": "Условия поиска изменились. Нажмите «Найти пролёты» ещё раз.",
  "get_short":    lambda inst, t, lat, lon, r: (f"**{inst}, {t} UTC.** Круг вокруг центра циклона: "
                                                f"{_place(lat, lon, ('с. ш.', 'ю. ш.', 'в. д.', 'з. д.'), ',')}, "
                                                f"радиус {r:.0f} км."),
  "get_back":     "⬅ Вернуться к циклону",
  "get_all":      "Показать все настройки",
  "get_need_short": "Выберите хотя бы один канал. Нужны также имя пользователя и файл ключа.",
  "get_need":     ("Введите имя пользователя, укажите файл ключа, выберите хотя бы один канал "
                   "и отметьте хотя бы один пролёт."),
  "get_go":       "⬇️ Загрузить данные",
  "get_running":  "Идёт загрузка…",
  "get_stopping": "Останавливаю…",
  "get_cancel_help": ("Пока идёт загрузка, можно работать в других вкладках. После отмены уже полученные пролёты "
                      "останутся в папке, а от пролёта, который загружается сейчас, файлов не будет."),
  "get_cancelled": lambda n: (f"Загрузка отменена. Не загружено пролётов: {n}. При следующей загрузке "
                              "сохранённые пролёты не будут загружаться повторно."),
  "get_maps":     ("На карте: голубая полоса — полоса обзора, красная линия — граница района, тёмная — "
                   "берег. Чтобы увеличить карту, дважды щёлкните по ней. Края полосы обзора показаны "
                   "приближённо."),
  "get_no_maps":  ("Карты не показаны: файл world_shoreline.npz отсутствует или повреждён. "
                   "На загрузку данных это не влияет."),
  "get_cols":     {"tick": "Загрузить", "map": "Карта", "time": "Время над районом (UTC)",
                   "pass": "Пролёт", "file": "Файл"},
  "get_why":      lambda kind: {
      "nasa":         "Каталог NASA не ответил или прислал непонятный ответ. Попробуйте позже.",
      "catalogue":    "Каталог JAXA не ответил или прислал непонятный ответ. Попробуйте позже.",
      "no_ssh":       ("Не найдена программа ssh. Откройте в Windows «Параметры» → «Система» → "
                       "«Дополнительные компоненты» и добавьте «Клиент OpenSSH»."),
      "bad_user":     "В имени пользователя допустимы только латинские буквы, цифры и символы . _ - @",
      "no_key":       "Файл ключа не найден. Укажите полный путь, например C:\\keys\\privatekey.key",
      "ppk_key":      "Это ключ в формате PuTTY (.ppk). Нужен файл ключа в формате OpenSSH (privatekey.key).",
      "key_open":     ("Программа ssh не принимает ключ, потому что его могут прочитать другие "
                       "пользователи компьютера. Чтобы это исправить, один раз выполните в PowerShell: "
                       "icacls \"ФАЙЛ КЛЮЧА\" /inheritance:r "
                       "/grant:r \"$env:USERDOMAIN\\$($env:USERNAME):(R)\""),
      "key_bad":      ("Программа ssh не может использовать этот файл ключа: у него неподходящий формат "
                       "или он защищён паролем. Нужен ключ OpenSSH без пароля."),
      "key_refused":  ("Сервер отклонил вход. Возможные причины: неверное имя пользователя, ключ не "
                       "зарегистрирован в G-Portal для этого пользователя или защищён паролем."),
      "host_unknown": ("Этому компьютеру ещё не известен ключ сервера JAXA. Один раз подключитесь к "
                       "серверу командой sftp и убедитесь, что показан ключ "
                       "SHA256:R4U9CMPo2RaB0ODvAxxUoyzVB7Fc0O3cPJIUclSp+rw. Ответьте yes, затем введите "
                       "bye и повторите загрузку."),
      "host_nocheck": ("Не удалось проверить ключ сервера JAXA. Для проверки нужна программа ssh-keygen, "
                       "которая входит в «Клиент OpenSSH» Windows. Ничего не загружено."),
      "host_changed": ("ОСТАНОВЛЕНО В ЦЕЛЯХ БЕЗОПАСНОСТИ: ключ сервера JAXA не совпадает с известным "
                       "(SHA256:R4U9…+rw). Ничего не загружено. Не продолжайте, пока JAXA не "
                       "подтвердит, что ключ сменился."),
      "no_dns":       "Не удалось найти сервер: нет подключения к интернету или не отвечает служба имён (DNS).",
      "no_connect":   ("Не удалось подключиться к серверу SFTP JAXA: он не ответил или разорвал "
                       "соединение. Этот сервер часто работает с перебоями, попробуйте позже."),
      "server_cut":   ("Сервер JAXA разорвал соединение. Он часто работает с перебоями, "
                       "попробуйте позже."),
      "timeout":      "Сервер JAXA не отвечал 60 секунд. Попробуйте позже.",
      "bad_name":     "Каталог вернул имя файла неожиданного вида, поэтому файл пропущен.",
      "not_found":    "Файла нет на сервере SFTP: он перемещён или ещё не опубликован.",
      "bad_file":     "Не удалось прочитать файл: он не похож на данные L1B этого прибора.",
      "too_much":     "Загрузка этого пролёта остановлена: она потребовала бы слишком много трафика.",
      "write":        "Не удалось сохранить результат: диск заполнен или нет прав на запись в папку.",
  }.get(kind, "Непредвиденная ошибка. Подробности — в технических сведениях."),
  "get_details":  "Технические сведения",
  "get_have":     lambda n, m: f"Уже есть на диске: {n} из {m} отмеченных пролётов. Повторно они не загружаются.",
  "get_there":    "Уже есть на диске, повторно не загружались:",
  "ghz_list":     lambda names: "; ".join(n.replace(".", ",") for n in names.split(", ")) + " ГГц",
  "get_result":   lambda w, h, sk, f, mb: (f"Пролётов сохранено: {w}, уже есть на диске: {h}, пропущено: {sk}, "
                                        f"не удалось загрузить: {f}. Получено "
                                        + f"{mb:.1f}".replace(".", ",") + " МБ."),
  "get_show":     lambda n: "🗺️ Показать карту" if n == 1 else f"🗺️ Показать карты ({n})",
  "get_show_help": ("Откроется вкладка «Карта» с первым файлом. К остальным ведут кнопки «Предыдущая» и "
                    "«Следующая»."),
  "get_skip_no_pixel": "в район не попал ни один пиксель",
  "get_skip_low_cover": "данные есть для слишком малой части района",
  "get_skipped":  "Пропущены (это не ошибка):",
  "get_failed":   "Не удалось загрузить:",
  # help and exit
  "btn_help":     "❓ Справка",
  "help_title":   "Справка",
  "help_text":    (
      "**Назначение программы.** Программа находит случаи, когда разные спутники наблюдали "
      "один и тот же район почти одновременно, и показывает результаты.\n\n"
      "**📡 Пары AMSR2 / AMSR3.** В разделе «Новый поиск пар» задайте район (прямоугольник или "
      "круг) и дни. Программа найдёт пролёты в каталоге JAXA и сохранит список пар в новый файл. "
      "Пролёты, которые покрывают меньшую часть района, чем задано, не учитываются. Результаты "
      "прежних поисков можно открыть в списке «Файл с результатами». Ползунок ограничивает "
      "разницу во времени, а переключатель оставляет только дневные или только ночные пролёты.\n\n"
      "**🔦 Пролёты ICESat-2.** Здесь показано, когда ICESat-2 проходил над районом и какая пара "
      "AMSR2/AMSR3 была ближайшей по времени. Строки со статусом «прогноз» — это будущие пролёты, "
      "рассчитанные по орбите. Вкладка показывает только сохранённые результаты: начать новый "
      "поиск здесь пока нельзя.\n\n"
      "**🌧️ Пролёты GMI.** В разделе «Новый поиск пролётов GMI» программа находит пролёты GMI "
      "(спутник GPM) над районом и сохраняет их список в новый файл. Чтобы увидеть пролёты, "
      "близкие по времени и к AMSR2, и к AMSR3, выберите список пар. Поиск идёт по каталогу JAXA; "
      "каталог NASA можно выбрать в «Дополнительных настройках» на панели слева.\n\n"
      "**⬇️ Загрузка.** Выберите прибор, дни, район (прямоугольник или круг), минимальную долю "
      "района с данными и каналы. Кнопка «Найти пролёты» выводит список пролётов. Кнопка "
      "«Загрузить данные» получает с сервера JAXA только данные внутри района по выбранным "
      "каналам. Для каждого пролёта сохраняются небольшой файл .nc и по одному файлу .txt на "
      "каждую частоту — в папку data\\amsr3_subsets, data\\amsr2_subsets или data\\gmi_subsets. "
      "Если данные есть для меньшей части района, чем задано, пролёт пропускается.\n\n"
      "**🗺️ Карта.** Выберите прибор (AMSR3, AMSR2 или GMI), каналы, файл, трассу ICESat-2 и "
      "границы карты, затем нажмите «Построить карту». Кнопка «Сохранить PNG в папку проекта» "
      "сохраняет карту в папку results\\maps. Если выбрана трасса, под картой появляется график "
      "глубин: плотность фотонов и глубины ATL13 (красные точки). Если для трассы нет файла "
      "фотонов, показаны только глубины ATL13. Кнопка под графиком скачивает его в формате PNG.\n\n"
      "**🌀 Циклон.** Вверху, в списке «Сохранённые циклоны», в порядке дат показаны циклоны, траектории "
      "которых вы приняли раньше. Кнопка «Открыть» возвращает циклон вместе с траекторией и списком пролётов. "
      "Для нового циклона укажите место и время (UTC) вблизи центра уже прошедшего циклона и нажмите "
      "«Построить траекторию». На карте и в таблице появится траектория центра по давлению ERA5. "
      "Если нужных данных в папке нет, их можно загрузить одной кнопкой вместе с данными JMA: пока ERA5 "
      "ждёт в очереди, появится предварительная траектория по JMA. "
      "Когда вы примете траекторию, кнопка «Найти пролёты» покажет пролёты AMSR2, AMSR3 и GMI над "
      "движущимся центром. Отметьте те, которые вам нужны. "
      "Кнопка «Построить карту циклона» показывает облачность, изобары, "
      "ветер и центры на время выбранного пролёта или на время, заданное вручную (список пролётов для "
      "этого не нужен); каждый слой можно скрыть. Под ней — четыре "
      "небольшие карты по данным ERA5: водяной пар, вода в облаках, осадки за час и за сутки. Последняя "
      "кнопка открывает вкладку «Загрузка», чтобы загрузить спутниковые данные выбранного пролёта в "
      "круге вокруг центра циклона; для карты циклона они не нужны.\n\n"
      "**Файлы.** Данные хранятся в папке data, результаты — в папке results, в отдельной "
      "подпапке для каждого вида (например, results\\maps). Файлы, которые лежат прямо в папке "
      "проекта, программа тоже находит. Файлы данных и результатов никогда не изменяются и не "
      "перезаписываются: каждый новый результат получает новое имя.\n\n"
      "**Выход.** Чтобы завершить работу, нажмите кнопку «Выход», а затем закройте вкладку браузера."),
  "btn_exit":     "⏹  Выход",
  "exit_help":    "Завершить работу программы",
  "exit_sure":    "Загрузка ещё не закончена. Закрыть программу?",
  "exit_sure_help": "Если закрыть программу, загрузка прервётся. Полностью загруженные файлы сохранятся.",
  "exit_yes":     "Закрыть",
  "exit_no":      "Вернуться",
  "shutting":     "Программа остановлена. Вкладку браузера можно закрыть.",
  # cyclone
  "tab_cyclone":  "🌀 Циклон",
  "cy_help":      ("Укажите место и время (UTC) вблизи центра уже прошедшего циклона. Программа найдёт "
                   "ближайший центр по полю давления на уровне моря ERA5 и час за часом проследит его "
                   "перемещение до и после этого времени. Траектория строится только "
                   "по файлам из папки data\\era5."),
  "cy_lat":       "Широта, ° (южная — со знаком минус)",
  "cy_lon":       "Долгота, ° (западная — со знаком минус)",
  "cy_day":       "Дата",
  "cy_time":      "Время, UTC",
  "cy_follow":    "🌀 Построить траекторию",
  "cy_running":   "Определяю положение центра…",
  "cy_need":      lambda mb, jma: (f"Для этого места и времени нет данных ERA5 о давлении. Нужно загрузить "
                                   f"около {mb:.0f} МБ (давление и ветер)."
                                   + (f" Вместе с ними загрузятся данные JMA о давлении, около {jma:.1f}"
                                      .replace(".", ",") + " МБ: по ним быстро строится предварительная "
                                      "траектория." if jma else "")),
  "cy_load":      "⬇ Загрузить ERA5 и JMA",
  "cy_load_busy": "Уже идёт другая загрузка. Дождитесь её окончания или отмените её.",
  "cy_era5_stage": {"start": "**ERA5: начинаю загрузку…**",
                    "queue": "**ERA5: запрос ждёт в очереди на сервере Copernicus.** Это может занять много минут.",
                    "prepare": "**ERA5: сервер Copernicus готовит файл…**",
                    "load": "**ERA5: файл загружается…**"},
  "cy_jma_start": "**JMA: начинаю загрузку…**",
  "cy_jma_stage": lambda n, m: f"**JMA: файл {n} из {m}…**" if m else "**JMA: все файлы уже есть.**",
  "cy_load_time": lambda t: (f"Прошло времени: {t}. Пока идёт загрузка, можно работать в других вкладках. "
                             "Когда файлы будут получены, траектории появятся сами."),
  "cy_load_done": {"era5": "Данные ERA5 находятся в папке data\\era5.",
                   "jma": "Данные JMA находятся в папке data\\jra3q."},
  "cy_load_cancelled": ("Загрузка отменена. Полностью загруженные файлы сохранены, незаконченный "
                        "файл (.part) не используется."),
  "cy_load_why":  {"era5": {
                   "library": ("Не установлена библиотека Python cdsapi. Один раз выполните в PowerShell: "
                               "py -m pip install \"cdsapi>=0.7.7\""),
                   "key": ("Сервер Copernicus не принял ключ доступа, либо файл .cdsapirc в вашей домашней "
                           "папке отсутствует или заполнен не полностью. См. README, раздел «Accounts»."),
                   "licence": ("Лицензия ERA5 ещё не принята. Один раз примите её на сайте Copernicus, "
                               "внизу страницы «Download» для ERA5."),
                   "late": ("В Copernicus ещё нет данных ERA5 за эти дни. Они появляются примерно через "
                            "5 дней."),
                   "big": "Файл не загружен: он больше допустимых 25 МБ.",
                   "net": "Нет связи с сервером Copernicus, или она прервалась. Попробуйте позже.",
                   "other": "Не удалось загрузить данные ERA5. Причина указана в технических сведениях."},
                   "jma": {
                   "late": ("Некоторых файлов JMA за эти дни нет на сервере: последние дни могли ещё не "
                            "появиться. Для траектории по ERA5 они не нужны."),
                   "big": "Файлы JMA не загружены: они больше допустимых 25 МБ.",
                   "net": ("Нет связи с сервером, где хранятся файлы JMA, или она прервалась. Для траектории "
                           "по ERA5 они не нужны."),
                   "other": ("Не удалось загрузить данные JMA. Причина указана в технических сведениях. Для "
                             "траектории по ERA5 эти файлы не нужны.")}},
  "cy_by_hand":   "Выполнить вручную",
  "cy_by_hand_help": ("Выполните эти команды в папке проекта и снова нажмите «Построить траекторию». Вторая "
                      "команда (JMA) нужна только для предварительной траектории и для изобар JMA на карте."),
  "cy_first":     "Предварительная траектория по данным JMA, через 6 часов",
  "cy_first_help": ("Это приблизительная траектория, пока нет данных ERA5. Затем её сменит траектория по ERA5 "
                    "с шагом в один час: её можно будет принять и искать пролёты."),
  "cy_first_found": lambda n, t, km: (f"Число сроков JMA: {n}. Ближайший срок JMA — {t} UTC, центр в это время "
                                      f"находится в {km:.0f} км от указанного места."),
  "cy_first_none": lambda km: (f"В ближайший срок JMA в радиусе {km} км от указанного места нет центра "
                               "пониженного давления. По данным ERA5 он всё же может найтись."),
  "cy_first_note": ("За центр принят узел грубой сетки JMA (шаг 1,25°) с наименьшим давлением, поэтому ошибка "
                    "может достигать примерно 100 км, а два близких циклона могут выглядеть как один. "
                    "Источник: JRA-3Q, JMA."),
  "cy_no_centre": lambda km: (f"В это время в радиусе {km} км от указанного места нет центра "
                              "пониженного давления."),
  "cy_file":      "Не удалось прочитать файл ERA5.",
  "cy_bad":       lambda names: f"Не удалось открыть файлы, они пропущены: {names}",
  "cy_found":     lambda n, km: (f"Найдено положений центра: {n} (по одному на каждый час). В указанное "
                                 f"время центр находился в {km:.0f} км от заданного места."),
  "cy_far":       lambda km: (f"Ближайший найденный центр находится в {km:.0f} км от заданного места. Возможно, это "
                              "другой циклон. Проверьте его на карте, прежде чем принять траекторию."),
  "cy_begin":     lambda t, why: f"Начало траектории: {t} UTC ({why}).",
  "cy_end":       lambda t, why: f"Конец траектории: {t} UTC ({why}).",
  "cy_long":      lambda km: (f"В указанные ниже сроки центр смещается более чем на {km} км за час. Возможно, "
                              "траектория перешла к другому циклону. Проверьте её на карте, прежде чем принять."),
  "cy_long_step": lambda a, b, km: f"{a} – {b} UTC: до {km:.0f} км за час",
  "cy_why":       {"kept": "по сохранённым ранее данным", "data": "граница имеющихся данных о давлении",
                   "edge": "центр у границы загруженного района",
                   "faded": "за пределами этого срока отдельный центр не выделяется",
                   "unsure": "дальше неясно, какой из центров относится к этому циклону"},
  "cy_shore":     "Береговая линия",
  "cy_hourly":    "Положение центра через каждый час",
  "cy_6hourly":   "Положение центра через каждые 6 часов",
  "cy_start":     "Положение центра в указанное время",
  "cy_lowest":    "Наименьшее давление",
  "cy_hpa":       "гПа",
  "cy_near":      lambda km, hpa: f"{km:.0f} км, " + f"{hpa:.1f}".replace(".", ",") + " гПа",
  "cy_cols":      {"time": "Время (UTC)", "lat": "Широта, °", "lon": "Долгота, °",
                   "hpa": "Давление в центре, гПа", "near": "Соседний центр"},
  "cy_note":      ("За центр циклона принят узел сетки ERA5 (шаг 0,25°) с наименьшим давлением, поэтому "
                   "его положение известно с точностью примерно до 25 км. В столбце «Соседний центр» "
                   "указаны расстояние до другого хорошо выраженного центра в радиусе 700 км и давление "
                   "в нём."),
  "cg_head":      "Давление в центре циклона",
  "cg_era5":      "ERA5, через каждый час",
  "cg_jma":       "JMA (JRA-3Q), через каждые 6 часов",
  "cg_lowest":    lambda hpa, t: "Наименьшее давление: " + f"{hpa:.1f}".replace(".", ",") + f" гПа, {t} UTC",
  "cg_window":    lambda hpa: "Наибольшее падение за 24 часа: " + f"{hpa:.1f}".replace(".", ",") + " гПа",
  "cg_limit":     lambda hpa, lat: (f"Порог для взрывного циклона на широте {lat:.1f}°: {hpa:.1f}".replace(".", ",")
                                    + " гПа за 24 часа"),
  "cg_time":      lambda year: f"Время, UTC ({year} г.)",
  "cg_axis":      "Давление в центре на уровне моря, гПа",
  "cg_result":    lambda fall, a, b, limit, lat, ratio: (
      "Наибольшее падение давления за 24 часа: **" + f"{fall:.1f}".replace(".", ",") + f" гПа**, с {a} до {b} UTC. "
      + f"Порог для взрывного циклона на средней широте за это время ({lat:.1f}°): {limit:.1f}".replace(".", ",")
      + " гПа. Отношение падения к порогу: **" + f"{ratio:.2f}".replace(".", ",") + "**. "
      + ("Циклон **взрывной**." if ratio >= 1 else "На этой траектории циклон **не взрывной**.")),
  "cg_low_lat":   lambda fall, a, b, border: (
      "Наибольшее падение давления за 24 часа: **" + f"{fall:.1f}".replace(".", ",") + f" гПа**, с {a} до {b} UTC. "
      f"Ближе {border}° к экватору порог для взрывного циклона не применяется."),
  "cg_short":     "Траектория короче 24 часов, поэтому падение давления за 24 часа определить нельзя.",
  "cg_no_fall":   "На этой траектории давление ни за какие 24 часа не понизилось.",
  "cg_note":      ("Порог: 24 гПа × sin(широта) / sin(60°) за 24 часа (Sanders, Gyakum, 1980). Учитываются только "
                   "часы, входящие в траекторию: если она начинается поздно, настоящее падение может быть больше. "
                   "ERA5 и JRA-3Q — модельные данные, а не измерения. Сетка JMA грубая (1,25°), поэтому наименьшее "
                   "давление на ней может быть немного завышено."),
  "cg_no_jma":    "Точек JMA нет: в папке data\\jra3q нет данных JMA о давлении в этом циклоне за эти часы.",
  "cg_library":   "Точек JMA нет: библиотека Python eccodes не установлена или не запускается.",
  "cg_saved":     lambda name: f"График сохранён в файл `{name}`.",
  "ct_head":      "Перенос водяного пара (ERA5)",
  "ct_hour":      "Срок (UTC)",
  "ct_title":     lambda t: f"Перенос водяного пара во всём столбе атмосферы, {t:%d.%m.%Y %H:%M} UTC",
  "ct_unit":      "Перенос водяного пара, кг/(м·с); белый цвет — меньше 250",
  "ct_path":      lambda a, b: f"Траектория циклона, {a:%d.%m %H:%M} – {b:%d.%m %H:%M} UTC",
  "ct_centre":    lambda hpa: f"Центр циклона в этот срок, {hpa:.0f} гПа",
  "ct_no_centre": "Центр не отмечен: этот срок не входит в траекторию",
  "ct_top":       lambda v, lat, lon, km, r, whole: (
      "Наибольший перенос в радиусе {} км от центра: {:.0f} кг/(м·с), {}° {}. ш., {}° {}. д., {:.0f} км от центра".format(
          r, v, f"{abs(lat):.1f}".replace(".", ","), "с" if lat >= 0 else "ю",
          f"{abs(lon):.1f}".replace(".", ","), "в" if lon >= 0 else "з", km)
      + ("" if whole else " (для части этого круга данных нет)")),
  "ct_scale":     "1000 км",
  "ct_note":      ("ERA5 — это расчёт по модели, а не измерения. Цветом показан перенос от 250 кг/(м·с): это обычный "
                   "нижний порог для атмосферной реки. Кроме того, длина такой реки не меньше 2000 км, а ширина меньше "
                   "1000 км. Программа сама этого не определяет: сравните полосу с отрезком 1000 км. Он точен в середине карты, "
                   "а у краёв расстояния выглядят больше, примерно до 10–20 %. Стрелки показывают только направление."),
  "ct_bad":       "Не удалось прочитать данные о переносе водяного пара или построить карту.",
  "cy_accept":    "✔ Принять траекторию",
  "cy_accept_help": ("Проверьте траекторию. Если она верна, примите её: после этого можно будет искать "
                     "пролёты спутников. Если нет, измените место или время и постройте траекторию заново. "
                     "Принятый циклон сохраняется в списке в верхней части вкладки."),
  "ca_title":     lambda n: f"📁 Сохранённые циклоны ({n})",
  "ca_line":      lambda name, a, b, hpa, lat, lon: (
      (f"**{_plain(name)}** · " if name else "") + f"{a:%d.%m.%Y %H:%M} – {b:%d.%m.%Y %H:%M} UTC · "
      f"минимальное давление {hpa:.0f} гПа, {_spot(lat, lon, ('с. ш.', 'ю. ш.', 'в. д.', 'з. д.'), ',')}"),
  "ca_open":      "Открыть",
  "ca_remove":    "Убрать из списка",
  "ca_keep":      "Оставить",
  "ca_sure":      "Убрать этот циклон из списка?",
  "ca_sure_help": "Все загруженные данные и сохранённые списки пролётов останутся в папке.",
  "ca_opened":    lambda line: f"Сохранённый циклон: {line}",
  "ca_name":      "Название циклона (необязательно)",
  "ca_name_hint": "например: Циклон B",
  "ca_unsaved":   "Не удалось сохранить циклон в списке. Работу с ним можно продолжать.",
  "cy_pass_title": "Пролёты спутников над центром циклона",
  "cy_pass_help": ("Программа находит в каталоге JAXA пролёты AMSR2, AMSR3 и GMI, при которых центр циклона "
                   "попадал в полосу обзора. Движение центра учитывается: его положение берётся на момент "
                   "каждого пролёта. Учитываются и пролёты не более чем за 30 минут до начала траектории или "
                   "после её конца: для них берётся положение центра в её первый или последний час. "
                   "Сами данные не загружаются, учётная запись не нужна. Список сохраняется: для той же "
                   "траектории он появляется сразу, без интернета."),
  "cy_again":     "🔍 Искать в каталоге заново",
  "cy_cancel":    "✖ Отмена",
  "cy_cancelled": "Поиск отменён. Ничего не сохранено.",
  "cy_pass_found": lambda n, mb: (f"Найдено пролётов: {n}. Время указано приближённо, с точностью до "
                                  "нескольких минут. Получено из каталога: "
                                  + f"{mb:.2f}".replace(".", ",") + " МБ."),
  "cy_pass_saved": lambda n, t, button: (f"Найдено пролётов: {n}. Время указано приближённо, с точностью до "
                                         f"нескольких минут. Это сохранённый список, поиск выполнен {t} UTC; "
                                         f"интернет не использовался. Чтобы снова обратиться к каталогу JAXA, "
                                         f"нажмите «{button}»."),
  "cy_pass_unknown": lambda n: ("Не учтены файлы, для которых в каталоге нет пригодных данных о времени "
                                f"или границах полосы обзора: {n}."),
  "cy_pass_maps": lambda km: (f"На карте: голубая полоса — полоса обзора, красный круг — {km} км вокруг "
                              "центра, тёмная линия — берег. Чтобы увеличить карту, дважды щёлкните по ней. "
                              "Края полосы обзора показаны приближённо."),
  "cy_pass_cols": lambda km: {
      "tick": "Выбрать", "map": "Карта", "time": "Время над центром (UTC)", "inst": "Прибор",
      "pass": "Пролёт", "hpa": "Давление, гПа", "lat": "Широта, °", "lon": "Долгота, °",
      "cover": f"Покрытие в радиусе {km} км, %", "note": "Примечание"},
  "cy_ticked":    lambda n, m: f"Отмечено пролётов: {n} из {m}.",
  "cy_tick_one":  "Отметьте пролёт, чтобы построить карту циклона или загрузить данные.",
  "cy_pick":      "Выбранный пролёт (для карты циклона и загрузки)",
  "cy_for":       "На какое время строить карту циклона",
  "cy_for_opts":  ["на время пролёта из списка", "на время, заданное вручную"],
  "cy_for_none":  ("Выбирать пока не из чего: пролётов в списке нет. Нажмите «Найти пролёты» или выберите "
                   "«на время, заданное вручную» — каталог для этого не нужен."),
  "cy_at_help":   lambda a, b: (f"Время должно быть в пределах траектории: с {a:%d.%m.%Y %H:%M} "
                                f"по {b:%d.%m.%Y %H:%M} UTC."),
  "cy_at_out":    "Это время за пределами траектории. Задайте время в её пределах.",
  "cy_dl":        lambda inst: f"⬇️ Загрузить данные {inst} этого пролёта",
  "cy_dl_help":   ("Это радиояркостные температуры; для карты циклона они не нужны. "
                   "Откроется вкладка «Загрузка», где уже будут заданы этот пролёт и круг вокруг центра "
                   "циклона. Сама загрузка при этом не начнётся."),
  "cy_dl_180":    lambda r: (f"Радиус круга уменьшен до {r:.0f} км: вкладка «Загрузка» не работает с районами, "
                             "которые пересекают меридиан 180°."
                             if r else "Загрузить этот пролёт здесь нельзя: центр слишком близко к меридиану 180°, "
                             "а вкладка «Загрузка» не работает с районами, которые его пересекают."),
  "cm_head":      "Карта циклона",
  "cm_help":      ("Облачность, изобары, ветер и центры на одной карте на время выбранного пролёта или на время, "
                   "заданное вручную. "
                   "Используются только файлы, которые уже есть в папке data."),
  "cm_draw":      "🌀 Построить карту циклона",
  "cm_drawing":   "Читаю файлы и строю карту…",
  "cm_layers":    {"clouds": "Облачность", "era5": "Изобары ERA5", "jma": "Изобары JMA", "wind": "Ветер",
                   "centres": "Центры"},
  "cm_colours":   "Цвета облачности (от холодных к тёплым)",
  "cm_colour_names": {"yellow": "От синего к жёлтому", "red": "От синего к красному", "grey": "Оттенки серого (холодные облака белые)"},
  "cm_title":     lambda t: f"Циклон, {t} UTC",
  "cm_when":      lambda t, m: f"{t:%d.%m %H:%M} UTC" + (
                      f" (на {_h_min(abs(m), 'ч', 'мин')} {'позже' if m > 0 else 'раньше'})" if m else ""),
  "cm_clouds":    lambda sat: f"Температура облаков, К ({sat})",
  "cm_era5":      "Давление ERA5, изобары через 4 гПа",
  "cm_jma":       "Давление JMA (JRA-3Q), изобары через 4 гПа",
  "cm_wind":      "Ветер ASCAT (длинное перо — 5 м/с, треугольник — 25 м/с)",
  "cm_main":      "Главный центр",
  "cm_second":    "Второй центр",
  "cm_moved":     "Главный центр во время измерения ветра",
  "cm_moved2":    "Второй центр во время измерения ветра",
  "cm_speed":     "Скорость ветра (ASCAT)",
  "cm_speed_title": lambda sat, when: f"Скорость ветра, ASCAT{f' ({sat})' if sat else ''}\n{when}",
  "cm_speed_unit": "Скорость ветра на высоте 10 м, м/с",
  "cm_top":       lambda v, lat, lon, km: (
      "Самый сильный ветер на карте: {} м/с, {}° {}. ш., {}° {}. д., {:.0f} км от главного центра".format(
          f"{v:.1f}".replace(".", ","), f"{abs(lat):.1f}".replace(".", ","), "с" if lat >= 0 else "ю",
          f"{abs(lon):.1f}".replace(".", ","), "в" if lon >= 0 else "з", km)),
  "cm_speed_note": ("Это измерения со спутника: одно значение на каждые 12,5 км, реальная детальность — около 25 км. "
                    "Самый сильный ветер, больше примерно 25 м/с, ASCAT обычно занижает. Центры показаны на время "
                    "измерения ветра. Серый цвет — суша, лёд, места вне полосы обзора и значения, не прошедшие "
                    "проверку качества."),
  "cm_note":      ("Для каждого слоя на карте указано его время и насколько оно отличается от времени пролёта. "
                   "Давление ERA5 рассчитано на время пролёта по двум ближайшим часам, данные JMA выходят раз в "
                   "6 часов. Изобары обрываются на границе загруженного района. Высокие облака у 57° с. ш. "
                   "показаны примерно на 20 км дальше от спутника, чем на самом деле."),
  "cm_no_clouds": lambda part, mb: (("Не хватает части снимка облачности." if part else
                                     "Нет снимка Himawari-9, сделанного не более чем за 30 минут до пролёта "
                                     "или после него.")
                                    + f" Нужно загрузить около {mb} МБ."),
  "cm_no_meteosat": ("Этот район не виден со спутника Himawari-9, а снимка Meteosat, сделанного не более чем за "
                     "30 минут до пролёта или после него, в папке нет. Нужно загрузить около 1,5 МБ. Сначала "
                     "EUMETSAT вырежет нужный район; обычно это занимает несколько минут."),
  "cm_meteosat_key": ("Ключ EUMETSAT ещё не сохранён. Слева, в разделе «Дополнительные настройки», поставьте "
                      "галочку «Запоминать ключи и пароли на этом компьютере», затем один раз выполните эти строки "
                      "в PowerShell и введите там ключ и секретный код (consumer key и consumer secret). После этого "
                      "снимки можно будет загружать кнопкой прямо отсюда. Когда файл будет получен, снова нажмите "
                      "«Построить карту циклона»."),
  "cm_order_left": lambda n, again: (("Снова не удалось удалить заказ снимка Meteosat на сервере EUMETSAT. " if again else
                                      "Заказ снимка Meteosat не удалён с сервера EUMETSAT. ")
                                     + f"Номер заказа: {n}. Он занимает место, а место для заказов там ограничено. "
                                     "Чтобы удалить заказ, нужны интернет и сохранённый ключ EUMETSAT."),
  "cm_order_again": "🗑 Удалить ещё раз",
  "cm_order_deleting": lambda n: (f"Заказ снимка Meteosat {n} удаляется с сервера EUMETSAT. Это займёт не меньше "
                                  "минуты; программой можно пользоваться."),
  "cm_no_era5":   "В папке data\\era5 нет давления ERA5 на это время.",
  "cm_no_jma":    ("Нет данных JMA о давлении (JRA-3Q), близких к пролёту: разница должна быть не больше 3 часов. "
                   "Нужно загрузить около 0,5 МБ."),
  "cm_no_wind":   ("Нет данных ASCAT о ветре вблизи центра, полученных не более чем за 6 часов до пролёта или после "
                   "него. Их загружает ascat_get.py (около 0,5 МБ на пролёт), но для этого нужно знать время "
                   "пролёта ASCAT, а находить его программа пока не умеет."),
  "cm_unseen":    "Облачность не показана: этот район не виден ни с Himawari-9, ни с Meteosat.",
  "cm_library":   ("Не удалось прочитать данные JMA о давлении: библиотека Python eccodes не установлена или не "
                   "запускается. Установите её командой, показанной ниже (около 8 МБ), и перезапустите программу."),
  "cm_bad":       lambda name: f"Не удалось прочитать файл, слой не показан: {name}.",
  "cm_avhrr_bad": "Повреждённый файл AVHRR пропущен. Его имя указано в разделе «Технические сведения».",
  "cm_small":     "Водяной пар, вода в облаках и осадки (ERA5)",
  "cm_maps":      {"vapour": "Влагозапас атмосферы", "cloud": "Водозапас облаков",
                   "rain": "Осадки за 1 час", "rain24": "Осадки за 24 часа"},
  "cm_units":     {"vapour": "кг/м²", "cloud": "кг/м²", "rain": "мм", "rain24": "мм"},
  "cm_span":      lambda a, b: f"{a:%d.%m %H:%M} – {b:%d.%m %H:%M} UTC",
  "cm_small_note": ("ERA5 — это расчёт по модели, а не измерения. Влагозапас атмосферы (водяной пар) и водозапас "
                    "облаков (жидкая вода) показаны на ближайший к пролёту целый час. Осадки (дождь и снег) — за "
                    "тот час, в который был пролёт, и за 24 часа до последнего целого часа перед ним. Центры "
                    "показаны на время пролёта. Белый цвет — значения ниже начала шкалы, серый — места, для "
                    "которых данные не загружены."),
  "cm_no_small":  lambda maps, mb: (f"Нет данных ERA5 для карт: {', '.join(maps)}. Нужно загрузить около "
                                    f"{f'{mb:.1f}'.replace('.', ',')} МБ. "
                                    "Подготовка файла на сервере Copernicus может занять несколько часов."),
  "cm_job_load":  lambda s, mb: (f"⬇ Загрузить {_JOB_RU[s]} (около "
                                 + (f"{mb:.0f}" if s == "clouds" else f"{mb:.1f}".replace(".", ",")) + " МБ)"),
  "cm_job_stage": lambda s, n, m: (f"**{_JOB[s]}: файл {n} из {m}…**" if m
                                   else f"**{_JOB[s]}: начинаю загрузку…**"),
  "cm_job_part":  lambda n, m: f" Запрос {n} из {m}.",
  "cm_job_time":  lambda t, gone: (f"Для пролёта {t:%d.%m.%Y %H:%M} UTC. Прошло времени: {gone}. Пока идёт загрузка, "
                                   "можно работать в других вкладках. Когда файлы будут получены, карта "
                                   "обновится сама."),
  "cm_job_done":  {"clouds": "Снимок Himawari-9 находится в папке data\\himawari.",
                   "meteosat": "Снимок Meteosat находится в папке data\\meteosat.",
                   "jma": "Данные JMA находятся в папке data\\jra3q.",
                   "small": "Данные ERA5 находятся в папке data\\era5."},
  "cm_job_why":   {"clouds": {
                   "late": "Некоторых частей этого снимка Himawari-9 нет на сервере.",
                   "big": "Снимок не загружен: он больше допустимых 25 МБ.",
                   "net": ("Нет связи с сервером, где хранятся снимки Himawari-9, или она прервалась. "
                           "Попробуйте позже."),
                   "other": "Не удалось загрузить снимок Himawari-9. Причина указана в технических сведениях."},
                   "meteosat": {
                   "key": "EUMETSAT не принял сохранённые ключ и секретный код, или они не сохранены.",
                   "late": "У EUMETSAT нет снимка Meteosat, сделанного не более чем за 30 минут до пролёта или после него.",
                   "big": "Снимок не загружен: он больше допустимых 5 МБ.",
                   "net": "Нет связи с EUMETSAT, или она прервалась. Попробуйте позже.",
                   "other": "Не удалось загрузить снимок Meteosat. Причина указана в технических сведениях."},
                   "jma": {
                   "late": "Этого файла JMA нет на сервере: последние дни могли ещё не появиться.",
                   "net": "Нет связи с сервером, где хранятся файлы JMA, или она прервалась. Попробуйте позже.",
                   "other": "Не удалось загрузить данные JMA. Причина указана в технических сведениях."}},
  # column names
  "cols": {
    "date_utc": "Дата (UTC)", "pass": "Пролёт", "amsr2_utc": "Время AMSR2 (UTC)",
    "amsr3_utc": "Время AMSR3 (UTC)", "gap_min_amsr3_minus_amsr2": "Разница AMSR3 − AMSR2, мин",
    "note": "Примечание", "amsr2_quality": "Качество AMSR2", "amsr3_quality": "Качество AMSR3",
    "status": "Статус", "icesat2_utc": "Время ICESat-2 (UTC)", "icesat2_dir": "Направление",
    "beams": "Лучи", "n_points": "Точек в районе",
    "gap_min_icesat2_minus_amsr2": "Разница ICESat-2 − AMSR2, мин",
    "gap_min_icesat2_minus_amsr3": "Разница ICESat-2 − AMSR3, мин",
    "amsr2_cover_pct": "Покрытие района AMSR2, %", "amsr3_cover_pct": "Покрытие района AMSR3, %",
    "gmi_utc": "Время GMI (UTC)", "gmi_dir": "Направление", "cover_pct": "Покрытие района GMI, %",
    "match": "Близок к обоим", "gap_min_gmi_minus_amsr2": "Разница GMI − AMSR2, мин",
    "gap_min_gmi_minus_amsr3": "Разница GMI − AMSR3, мин", "product": "Продукт",
    "size_mb": "Размер файла, МБ", "gmi_granule": "Файл",
  },
  "val": {"day (asc)": "дневной (восходящий)", "night (desc)": "ночной (нисходящий)",
          "partial scene: time estimate unreliable": "неполная сцена: оценка времени ненадёжна",
          "partial orbit: time estimate unreliable": "неполный виток: оценка времени ненадёжна",
          "asc": "восходящий", "desc": "нисходящий", "yes": "да", "no": "нет"},
},
}


# ── Russian pluralisation helper ──────────────────────────────────────────────
def _ru_plural(n, one, few, many):
    """Return the correct Russian plural form for integer n.
    one  — форма для 1, 21, 31, 101 …   (пролёт)
    few  — форма для 2–4, 22–24 …       (пролёта)
    many — форма для 5–20, 11–19, 25 …  (пролётов)
    """
    if 11 <= n % 100 <= 19:
        return many
    if n % 10 == 1:
        return one
    if 2 <= n % 10 <= 4:
        return few
    return many


_JOB = {"clouds": "Himawari-9", "meteosat": "Meteosat", "jma": "JMA", "small": "ERA5 maps"}      # download buttons of the Cyclone tab
_JOB_RU = {**_JOB, "small": "карты ERA5"}
for _texts in _T.values():       # the small maps come from ERA5 too: the same reasons
    _texts["cm_job_why"]["small"] = _texts["cy_load_why"]["era5"]


def _place(lat, lon, sides, comma="."):
    """Latitude and longitude as text; sides: north, south, east, west."""
    lon = (lon + 180) % 360 - 180
    a, b = (f"{abs(v):.2f}".replace(".", comma) for v in (lat, lon))
    return f"{a}° {sides[lat < 0]}, {b}° {sides[2 + (lon < 0)]}"


def _h_min(m, h, minute):
    """Minutes as text: "2 h 05 min", or "7 min"."""
    return f"{m // 60} {h} {m % 60:02d} {minute}" if m >= 60 else f"{m} {minute}"


def _spot(lat, lon, sides="NSEW", comma="."):
    """Latitude and longitude as text, to 0.1 degree; sides: north, south, east, west."""
    lon = (lon + 180) % 360 - 180
    a, b = (f"{abs(v):.1f}".replace(".", comma) for v in (lat, lon))
    return f"{a}° {sides[lat < 0]}, {b}° {sides[2 + (lon < 0)]}"


def _plain(text):
    """A name typed by the user, shown as it is: signs of the page's text format lose their meaning."""
    return re.sub(r"([\\`*_{}\[\]()<>#+!|$~:-])", r"\\\1", text)
