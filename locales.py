"""
Coincidence GUI — EN/RU interface text.
Exports:
  _T          — {"en": {...}, "ru": {...}} dict of all UI strings
  _ru_plural  — Russian plural-form helper, used by several RU string lambdas
"""

_T = {
"en": {
  "title":        "🛰️ Coincidence",
  "subtitle":     ("Near-simultaneous satellite observations of one area: "
                   "AMSR2, AMSR3 and ICESat-2."),
  "folder":       lambda p: f"Project folder: `{p}`",
  "offline":      ("Only the pair search, the GMI search and the Download tab use the internet. "
                   "The rest only shows files already in the folder."),
  "adv":          "⚙️ Advanced settings",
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
  "ps_saved":     lambda name, n: (f"Pairs found: {n}. Saved as `{name}` "
                                   "(an existing file is never replaced)."),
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
  "gs_saved":     lambda name, n: (f"GMI passes found: {n}. Saved as `{name}` "
                                   "(an existing file is never replaced)."),
  "gs_only":      "Only passes close to both AMSR2 and AMSR3",
  # map
  "map_help":     ("Brightness temperature, V and H polarisation, from a local AMSR3, AMSR2 "
                   "or GMI L1B file. Violet is cold (water), red is warm (land). Black line: shoreline. "
                   "White dots: ICESat-2 track. Grey: AMSR3 pixels left out because of radio "
                   "interference. GMI has no H channel at 23.8 GHz."),
  "nc":           lambda inst: f"{inst} L1B file",
  "map_set":      "Channels",
  "map_set_opt":  lambda fs: " / ".join(fs) + " GHz",
  "track":        "ICESat-2 track to show on the map",
  "no_track":     "No track",
  "shore":        "Shoreline file",
  "box":          "Map area, degrees",
  "west": "West", "east": "East", "south": "South", "north": "North",
  "box_bad":      "West must be less than East, and South less than North.",
  "draw":         "Draw map",
  "drawing":      "Reading the file and drawing…",
  "save":         "💾 Save PNG to the folder",
  "saved":        lambda name: f"Saved as `{name}` (an existing file is never replaced).",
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
  "get_out":      lambda p: f"Files are written to `{p}` (an existing file is never replaced).",
  "get_bad_area": "Check the area: West < East, South < North, radius 1–2000 km.",
  "get_bad_dates": "The last day must not be before the first day.",
  "get_search":   "🔍 Search passes",
  "get_searching": "Asking the JAXA catalogue…",
  "get_found":    lambda n: f"Passes found: {n}. Times are estimates.",
  "get_ticked":   lambda n, m: f"Ticked: {n} of {m}. Only the ticked passes are downloaded.",
  "get_none":     "No pass found.",
  "get_research": "The settings changed. Click \"Search passes\" again.",
  "get_need":     "Enter the user name and the key file, choose at least one channel and tick at least one pass.",
  "get_go":       "⬇️ Download the area",
  "get_running":  "Downloading…",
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
  "get_result":   lambda w, sk, f, mb: (f"Passes written: {w}, skipped: {sk}, failed: {f}. "
                                        f"Read {mb:.1f} MB."),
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
      "**Files.** Data are kept in the folder data, results in the folder results "
      "(one subfolder per kind, e.g. results\\maps); files left at the top of the "
      "project folder are found too. The program never changes or replaces a file; "
      "a new result always gets a new name.\n\n"
      "**Exit.** The \"Exit\" button stops the program. Then close the browser tab."),
  "btn_exit":     "⏹  Exit",
  "exit_help":    "Close the program",
  "shutting":     "The program is stopped. You can close this tab.",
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
  "subtitle":     ("Близкие по времени спутниковые наблюдения одного района: "
                   "AMSR2, AMSR3 и ICESat-2."),
  "folder":       lambda p: f"Папка проекта: `{p}`",
  "offline":      ("Интернет используют только поиск пар, поиск пролётов GMI и вкладка "
                   "«Загрузка». Остальное только показывает файлы из папки."),
  "adv":          "⚙️ Дополнительные настройки",
  "adv_gmi":      "Где искать пролёты GMI",
  "adv_gmi_help": ("Обычный выбор — JAXA. В каталоге NASA те же пролёты; он пригодится, если "
                   "JAXA не отвечает. Покрытая часть района может отличаться, потому что "
                   "каталоги по-разному рисуют контур пролёта."),
  "tab_pairs":    "📡 Пары AMSR2 / AMSR3",
  "tab_ice":      "🔦 Пролёты ICESat-2",
  "tab_gmi":      "🌧️ Пролёты GMI",
  "tab_map":      "🗺️ Карта",
  "tab_get":      "⬇️ Загрузка",
  "csv_fail":     lambda n: f"Файл `{n}` не удалось прочитать как таблицу результатов.",
  "file":         "Файл результатов",
  "no_files":     lambda pat: f"В папке нет файла `{pat}`.",
  "not_local":    ("Остановлено для безопасности: интерфейс запущен так, что его могут открыть другие "
                   "компьютеры сети. Запустите start_coincidence.pyw или start_coincidence.bat."),
  # pairs
  "pairs_help":   ("Каждая строка — один пролёт AMSR2 и один пролёт AMSR3 над районом "
                   "в одном направлении (день или ночь). Разница = время AMSR3 минус время AMSR2."),
  "ps_title":     "🔍 Новый поиск пар",
  "ps_help":      ("Запрашивает в каталоге JAXA пролёты AMSR2 и AMSR3 (L1B) над районом в "
                   "выбранные дни и составляет пары (одно направление, не больше 100 мин). "
                   "Результат записывается в новый файл. Покрытая часть — часть района внутри "
                   "контура пролёта из каталога (грубо); точная часть видна только по данным "
                   "(вкладка «Загрузка»). Вход в учётную запись не нужен."),
  "ps_cover":     "Наименьшая часть района внутри каждого пролёта (AMSR2 и AMSR3), %",
  "ps_search":    "🔍 Найти пары",
  "ps_running":   "Запрос к каталогу JAXA (по запросу на месяц и прибор)…",
  "ps_saved":     lambda name, n: (f"Найдено пар: {n}. Сохранено как `{name}` "
                                   "(существующий файл никогда не заменяется)."),
  "ps_area":      lambda t: f"Район: {t}",
  "gap":          "Разница во времени между AMSR2 и AMSR3, мин (по модулю)",
  "pass":         "Пролёт",
  "pass_all":     "Все",
  "pass_day":     "День (восходящий)",
  "pass_night":   "Ночь (нисходящий)",
  "n_pairs":      lambda n, total: (f"Показано {n} из {total} "
                                    f"{_ru_plural(total, 'пары', 'пар', 'пар')}"),
  # icesat-2
  "ice_help":     ("Каждая строка — один пролёт ICESat-2 над точкой и ближайшая пара "
                   "AMSR2/AMSR3. Строки «прогноз» рассчитаны по периоду повторения орбит."),
  "only_obs":     "Только наблюдённые пролёты",
  "n_cross":      lambda n, total: (f"Показано {n} из {total} "
                                    f"{_ru_plural(total, 'пролёта', 'пролётов', 'пролётов')}"),
  "observed":     "наблюдение",
  "predicted":    "прогноз",
  # gmi
  "gmi_help":     ("Каждая строка — один пролёт GMI (спутник GPM) над районом. GMI проходит "
                   "каждый день в другой час. Время — оценка (около 1–2 мин)."),
  "gs_title":     "🔍 Новый поиск пролётов GMI",
  "gs_help":      lambda src: (
      f"Запрашивает в каталоге {src} пролёты GMI (L1B) над районом в выбранные дни. "
      "Результат записывается в новый файл; данные не загружаются, вход в учётную запись "
      "не нужен. Если выбран список пар, каждый пролёт сравнивается с ближайшей парой "
      "AMSR2/AMSR3 из него: выберите список для того же района и тех же дней. "
      "Каталог (JAXA или NASA) выбирается слева в «Дополнительных настройках»."),
  "gs_cover":     "Наименьшая часть района внутри каждого пролёта (грубо), %",
  "gs_pairs":     "Сравнить со списком пар",
  "gs_no_pairs":  "Без сравнения",
  "gs_gap":       "Близко = не больше … минут от обоих",
  "gs_running":   lambda src: f"Запрос к каталогу {src}…",
  "gs_saved":     lambda name, n: (f"Найдено пролётов GMI: {n}. Сохранено как `{name}` "
                                   "(существующий файл никогда не заменяется)."),
  "gs_only":      "Только пролёты, близкие и к AMSR2, и к AMSR3",
  # map
  "map_help":     ("Радиояркостная температура, поляризации V и H, из файла AMSR3, AMSR2 или "
                   "GMI L1B в папке. Фиолетовый — холодно (вода), красный — тепло (суша). Чёрная линия — "
                   "береговая линия. Белые точки — трек ICESat-2. Серым — пиксели AMSR3, "
                   "исключённые из-за радиопомех. У GMI нет канала H на 23,8 ГГц."),
  "nc":           lambda inst: f"Файл {inst} L1B",
  "map_set":      "Каналы",
  "map_set_opt":  lambda fs: " / ".join(f.replace(".", ",") for f in fs) + " ГГц",
  "track":        "Трек ICESat-2 на карте",
  "no_track":     "Без трека",
  "shore":        "Файл береговой линии",
  "box":          "Район карты, градусы",
  "west": "Запад", "east": "Восток", "south": "Юг", "north": "Север",
  "box_bad":      "Запад должен быть меньше Востока, а Юг меньше Севера.",
  "draw":         "Построить карту",
  "drawing":      "Чтение файла и построение…",
  "save":         "💾 Сохранить PNG в папку",
  "saved":        lambda name: f"Сохранено как `{name}` (существующий файл никогда не заменяется).",
  "map_of":       lambda name: f"Карта по файлу `{name}`",
  "map_fail":     lambda name: f"Не удалось построить карту: файл `{name}` повреждён или другого вида.",
  "scale":        "Шкала цветов",
  "scale_opt":    ["Своя для каждой карты", "Одна для V и H", "Постоянная для канала"],
  "scale_help":   ("Задаёт начальное положение ползунков ниже; их можно двигать и дальше. "
                   "«Своя для каждой карты»: от самого холодного до самого тёплого пикселя карты. "
                   "«Одна для V и H»: один диапазон для обеих карт частоты. "
                   "«Постоянная для канала»: одни и те же цвета для AMSR2, AMSR3, GMI и всех дат."),
  "region":       "Постоянная шкала для",
  "region_opt":   ["Суша и вода", "Открытое море"],
  "region_help":  ("«Открытое море» показывает малые различия над морем; суша и морской лёд при "
                   "этом в основном получают самый тёплый цвет, как и, возможно, полоса моря у берега."),
  "span":         "Диапазон цветов, К",
  "span_help":    ("Фиолетовый — левый ползунок, красный — правый. Сдвиньте их ближе, чтобы увидеть "
                   "малые различия. Пиксели вне диапазона получают крайний цвет. В сохранённом "
                   "PNG те же цвета."),
  "span_reset":   "Вернуть ползунки",
  "span_bad":     "Раздвиньте ползунки.",
  "redraw":       "Карта построена на другом языке. Нажмите «Построить карту», чтобы перестроить её.",
  "depth_of":     lambda name: f"Глубины вдоль трека ICESat-2 `{name}`",
  "depth_fail":   lambda e: f"Не удалось построить картинку глубин: {e}",
  "dl_depth":     "⬇ Картинка глубин (PNG)",
  "dl_depth_help": ("Загружает эту картинку через браузер (в его папку загрузок). "
                    "В папку проекта ничего не записывается."),
  "asc": "восходящий", "desc": "нисходящий", "orbit_start": "начало витка",
  # download
  "get_help":     ("Находит пролёты над районом в выбранные дни и загружает только район "
                   "и выбранные каналы: небольшой файл .nc и по одному файлу .txt на частоту. "
                   "Весь файл не загружается."),
  "get_inst":     "Прибор",
  "get_start":    "Первый день (UTC)",
  "get_end":      "Последний день (UTC)",
  "get_area":     "Район",
  "get_box":      "Прямоугольник",
  "get_circle":   "Круг",
  "get_lon":      "Долгота центра, ° в. д.",
  "get_lat":      "Широта центра, ° с. ш.",
  "get_radius":   "Радиус, км",
  "get_cover":    "Наименьшая часть района с данными, %",
  "get_chans":    "Каналы",
  "get_amsr2":    ("Для AMSR2 нужно больше трафика, чем для AMSR3: около 5–7 МБ на пролёт для двух "
                   "каналов. Пиксели с радиопомехами не отмечены."),
  "get_gmi":      ("GMI проходит над районом каждый день в другое время. На 23,8 ГГц нет канала H. "
                   "Каналы 166 и 183 ГГц здесь пока загрузить нельзя."),
  "ghz":          lambda f: f"{f.replace('.', ',')} ГГц",
  "get_user":     "Имя пользователя G-Portal",
  "get_key":      "Файл закрытого ключа (полный путь)",
  "get_key_help": ("Ключ читает только программа ssh, он не сохраняется. После удачного входа имя "
                   "пользователя и этот путь запоминаются на этом компьютере (data/download_login.json)."),
  "get_out":      lambda p: f"Файлы записываются в `{p}` (существующий файл никогда не заменяется).",
  "get_bad_area": "Проверьте район: Запад < Востока, Юг < Севера, радиус 1–2000 км.",
  "get_bad_dates": "Последний день не может быть раньше первого.",
  "get_search":   "🔍 Найти пролёты",
  "get_searching": "Запрос к каталогу JAXA…",
  "get_found":    lambda n: f"Найдено пролётов: {n}. Время — оценка.",
  "get_ticked":   lambda n, m: f"Отмечено: {n} из {m}. Загружаются только отмеченные пролёты.",
  "get_none":     "Пролётов не найдено.",
  "get_research": "Настройки изменились. Нажмите «Найти пролёты» ещё раз.",
  "get_need":     ("Введите имя пользователя и файл ключа, выберите хотя бы один канал "
                   "и отметьте хотя бы один пролёт."),
  "get_go":       "⬇️ Загрузить район",
  "get_running":  "Загрузка…",
  "get_maps":     ("Карта: голубым показана полоса пролёта, красной линией — район, тёмной — берег. "
                   "Щёлкните по карте дважды, чтобы увеличить её. Край полосы — оценка."),
  "get_no_maps":  "Карт нет: файл world_shoreline.npz отсутствует или повреждён. Загрузка работает и без него.",
  "get_cols":     {"tick": "Загрузить", "map": "Карта", "time": "Время над районом (UTC)", "pass": "Пролёт", "file": "Файл"},
  "get_why":      lambda kind: {
      "nasa":         "Каталог NASA не ответил, или его ответ нельзя использовать. Попробуйте позже.",
      "catalogue":    "Каталог JAXA не ответил, или его ответ нельзя использовать. Попробуйте позже.",
      "no_ssh":       ("Программа ssh не найдена. В Windows: Параметры → Система → Дополнительные "
                       "компоненты → добавить «Клиент OpenSSH»."),
      "bad_user":     "Имя пользователя может содержать только латинские буквы, цифры и . _ - @",
      "no_key":       "Файл ключа не найден. Укажите полный путь, например C:\\keys\\privatekey.key",
      "ppk_key":      "Это ключ PuTTY (.ppk). Укажите ключ в формате OpenSSH (privatekey.key).",
      "key_open":     ("ssh не принимает ключ, потому что его могут читать другие пользователи. "
                       "Исправить один раз в PowerShell: icacls \"ФАЙЛ КЛЮЧА\" /inheritance:r "
                       "/grant:r \"$env:USERDOMAIN\\$($env:USERNAME):(R)\""),
      "key_bad":      ("ssh не может использовать файл ключа: неверный формат или ключ с паролем. "
                       "Нужен ключ OpenSSH без пароля."),
      "key_refused":  ("Сервер отказал во входе: неверное имя пользователя, этот ключ не "
                       "зарегистрирован для этого пользователя в G-Portal, или у ключа есть пароль."),
      "host_unknown": ("Этот компьютер ещё не знает ключ сервера JAXA. Подключитесь один раз "
                       "обычной командой sftp, проверьте, что ключ — "
                       "SHA256:R4U9CMPo2RaB0ODvAxxUoyzVB7Fc0O3cPJIUclSp+rw, ответьте yes, "
                       "введите bye и повторите."),
      "host_nocheck": ("Не удалось проверить ключ сервера JAXA (программа ssh-keygen из состава "
                       "клиента OpenSSH в Windows). Ничего не загружено."),
      "host_changed": ("ОСТАНОВЛЕНО ДЛЯ БЕЗОПАСНОСТИ: ключ сервера JAXA не совпадает с записанным "
                       "(SHA256:R4U9…+rw). Ничего не загружено. Не продолжайте, пока JAXA не "
                       "подтвердит смену ключа."),
      "no_dns":       "Имя сервера не найдено: нет интернета или не отвечает сервер имён (DNS).",
      "no_connect":   ("Сервер SFTP JAXA не пустил (нет ответа или соединение оборвалось). "
                       "Этот сервер часто работает с перебоями: попробуйте позже."),
      "server_cut":   ("Сервер JAXA закрыл соединение. Этот сервер часто работает с перебоями: "
                       "попробуйте позже."),
      "timeout":      "Сервер JAXA не отвечал 60 с. Попробуйте позже.",
      "bad_name":     "Каталог выдал необычное имя файла; оно не использовано.",
      "not_found":    "Файла нет на сервере SFTP (перемещён или ещё не опубликован).",
      "bad_file":     "Файл не удалось прочитать как файл L1B этого прибора.",
      "too_much":     "Для этого пролёта нужно слишком много трафика; он остановлен.",
      "write":        "Результат не удалось записать (диск заполнен или нет прав на папку).",
  }.get(kind, "Непредвиденная ошибка: см. технические подробности."),
  "get_details":  "Технические подробности",
  "get_result":   lambda w, sk, f, mb: (f"Пролётов записано: {w}, пропущено: {sk}, "
                                        f"с ошибкой: {f}. Прочитано "
                                        + f"{mb:.1f}".replace(".", ",") + " МБ."),
  "get_skip_no_pixel": "в районе нет ни одного пикселя",
  "get_skip_low_cover": "данные покрывают слишком малую часть района",
  "get_skipped":  "Пропущено (это не ошибка):",
  "get_failed":   "С ошибкой:",
  # help and exit
  "btn_help":     "❓ Справка",
  "help_title":   "Справка",
  "help_text":    (
      "**Что делает программа.** Находит моменты, когда разные спутники наблюдают "
      "один и тот же район близко по времени, и показывает результаты.\n\n"
      "**📡 Пары AMSR2 / AMSR3.** «Новый поиск пар» запрашивает в каталоге JAXA пролёты "
      "над районом (прямоугольник или круг) в выбранные дни и записывает новый файл пар; "
      "пролёт не учитывается, если в него попадает меньшая часть района, чем задано. "
      "Чтобы снова открыть результат прежнего поиска, выберите его в списке "
      "«Файл результатов». Ползунок задаёт разницу во времени, кнопки — дневные "
      "или ночные пролёты.\n\n"
      "**🔦 Пролёты ICESat-2.** Показывает, когда ICESat-2 проходил над районом и какая "
      "пара AMSR2/AMSR3 была ближайшей по времени. Строки «прогноз» — будущие пролёты, "
      "рассчитанные по орбите. Вкладка только показывает сохранённые результаты; "
      "начать новый поиск здесь пока нельзя.\n\n"
      "**🌧️ Пролёты GMI.** «Новый поиск пролётов GMI» показывает, когда GMI (спутник GPM) "
      "проходил над районом, и записывает новый файл. Выберите список пар, чтобы увидеть "
      "пролёты, близкие по времени и к AMSR2, и к AMSR3. Поиск идёт по каталогу JAXA; "
      "«Дополнительные настройки» слева переключают его на NASA.\n\n"
      "**⬇️ Загрузка.** Выберите прибор, дни, район (прямоугольник или круг), "
      "наименьшую покрытую часть района и каналы. «Найти пролёты» показывает пролёты; "
      "«Загрузить район» читает из каждого файла на сервере JAXA только район и выбранные "
      "каналы и записывает небольшой файл .nc и по одному файлу .txt на частоту в папку "
      "data\\amsr3_subsets, data\\amsr2_subsets или data\\gmi_subsets. Пролёт пропускается, если данных в районе меньше, чем задано.\n\n"
      "**🗺️ Карта.** Выберите прибор (AMSR3, AMSR2 или GMI), каналы, файл, трек и район "
      "карты, затем нажмите «Построить карту». «Сохранить PNG» записывает картинку в "
      "папку results\\maps. Если выбран трек, под картой появляется картинка глубин: "
      "плотность фотонов и глубины ATL13 (красные точки) или только глубины ATL13, если "
      "у трека нет файла фотонов; её кнопка загружает её в формате PNG.\n\n"
      "**Файлы.** Данные хранятся в папке data, результаты — в папке results "
      "(своя подпапка для каждого вида, например results\\maps); файлы, оставленные "
      "в самой папке проекта, тоже находятся. Программа никогда не изменяет и не "
      "заменяет файлы; новый результат всегда получает новое имя.\n\n"
      "**Выход.** Кнопка «Выход» останавливает программу. Затем закройте вкладку браузера."),
  "btn_exit":     "⏹  Выход",
  "exit_help":    "Закрыть программу",
  "shutting":     "Программа остановлена. Вкладку можно закрыть.",
  # column names
  "cols": {
    "date_utc": "Дата (UTC)", "pass": "Пролёт", "amsr2_utc": "AMSR2 (UTC)",
    "amsr3_utc": "AMSR3 (UTC)", "gap_min_amsr3_minus_amsr2": "Разница AMSR3−AMSR2, мин",
    "note": "Примечание", "amsr2_quality": "Качество AMSR2", "amsr3_quality": "Качество AMSR3",
    "status": "Статус", "icesat2_utc": "ICESat-2 (UTC)", "icesat2_dir": "Направление",
    "beams": "Лучи", "n_points": "Точек в квадрате",
    "gap_min_icesat2_minus_amsr2": "Разница ICESat-2−AMSR2, мин",
    "gap_min_icesat2_minus_amsr3": "Разница ICESat-2−AMSR3, мин",
    "amsr2_cover_pct": "Покрытие AMSR2, %", "amsr3_cover_pct": "Покрытие AMSR3, %",
    "gmi_utc": "GMI (UTC)", "gmi_dir": "Направление", "cover_pct": "Покрытие GMI, %",
    "match": "Близко к обоим", "gap_min_gmi_minus_amsr2": "Разница GMI−AMSR2, мин",
    "gap_min_gmi_minus_amsr3": "Разница GMI−AMSR3, мин", "product": "Продукт",
    "size_mb": "Размер файла, МБ", "gmi_granule": "Файл",
  },
  "val": {"day (asc)": "день (восх.)", "night (desc)": "ночь (нисх.)",
          "partial scene: time estimate unreliable": "неполная сцена: оценка времени ненадёжна",
          "partial orbit: time estimate unreliable": "неполный виток: оценка времени ненадёжна",
          "asc": "восх.", "desc": "нисх.", "yes": "да", "no": "нет"},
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
