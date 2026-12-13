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
  "folder":       lambda p: f"Data folder: `{p}`",
  "offline":      ("This version only shows files already in the folder. "
                   "It does not use the internet."),
  "tab_pairs":    "📡 AMSR2 / AMSR3 pairs",
  "tab_ice":      "🔦 ICESat-2 crossings",
  "tab_map":      "🗺️ AMSR3 map",
  "file":         "Results file",
  "no_files":     lambda pat: f"No file matching `{pat}` in the folder.",
  # pairs
  "pairs_help":   ("Each row is one AMSR2 overpass and one AMSR3 overpass of the point "
                   "in the same direction (day or night). Gap = AMSR3 time minus AMSR2 time."),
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
  # map
  "map_help":     ("Brightness temperature at 23.8 and 36.42 GHz, V and H polarisation, "
                   "from a local AMSR3 L1B file. Water is dark (cold), land is light (warm). "
                   "Black line: shoreline. Orange dots: ICESat-2 track."),
  "nc":           "AMSR3 L1B file",
  "track":        "ICESat-2 track (ATL13 CSV from bathy_test.py)",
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
  "redraw":       "The map was drawn in the other language. Click \"Draw map\" to redraw it.",
  "asc": "ascending", "desc": "descending",
  # help and exit
  "btn_help":     "❓ Help",
  "help_title":   "Help",
  "help_text":    (
      "**What the program does.** It finds times when different satellites observe "
      "the same area close in time, and shows the results.\n\n"
      "**📡 AMSR2 / AMSR3 pairs.** The pairs found by `coincidence.py`. Use the slider "
      "to choose the time gap, and the buttons to choose day or night passes.\n\n"
      "**🔦 ICESat-2 crossings.** The ICESat-2 crossings found by `icesat2.py`, "
      "with the nearest AMSR2/AMSR3 pair. \"Predicted\" rows are forecasts.\n\n"
      "**🗺️ AMSR3 map.** Choose an AMSR3 file, a track and the map area, then click "
      "\"Draw map\". \"Save PNG\" writes the picture to the folder.\n\n"
      "**Files.** The program reads the files in its own folder. It never changes "
      "or replaces them; a saved map always gets a new name.\n\n"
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
  },
  "val": {"day (asc)": "day (asc)", "night (desc)": "night (desc)",
          "partial scene: time estimate unreliable": "partial scene: time estimate unreliable",
          "asc": "asc", "desc": "desc"},
},
"ru": {
  "title":        "🛰️ Coincidence",
  "subtitle":     ("Близкие по времени спутниковые наблюдения одного района: "
                   "AMSR2, AMSR3 и ICESat-2."),
  "folder":       lambda p: f"Папка с данными: `{p}`",
  "offline":      ("Эта версия только показывает файлы, которые уже есть в папке. "
                   "Интернет не используется."),
  "tab_pairs":    "📡 Пары AMSR2 / AMSR3",
  "tab_ice":      "🔦 Пролёты ICESat-2",
  "tab_map":      "🗺️ Карта AMSR3",
  "file":         "Файл результатов",
  "no_files":     lambda pat: f"В папке нет файла `{pat}`.",
  # pairs
  "pairs_help":   ("Каждая строка — один пролёт AMSR2 и один пролёт AMSR3 над точкой "
                   "в одном направлении (день или ночь). Разница = время AMSR3 минус время AMSR2."),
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
  # map
  "map_help":     ("Радиояркостная температура на 23,8 и 36,42 ГГц, поляризации V и H, "
                   "из файла AMSR3 L1B в папке. Вода тёмная (холодная), суша светлая (тёплая). "
                   "Чёрная линия — береговая линия. Оранжевые точки — трек ICESat-2."),
  "nc":           "Файл AMSR3 L1B",
  "track":        "Трек ICESat-2 (CSV ATL13 из bathy_test.py)",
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
  "redraw":       "Карта построена на другом языке. Нажмите «Построить карту», чтобы перестроить её.",
  "asc": "восходящий", "desc": "нисходящий",
  # help and exit
  "btn_help":     "❓ Справка",
  "help_title":   "Справка",
  "help_text":    (
      "**Что делает программа.** Находит моменты, когда разные спутники наблюдают "
      "один и тот же район близко по времени, и показывает результаты.\n\n"
      "**📡 Пары AMSR2 / AMSR3.** Пары, найденные `coincidence.py`. Ползунок задаёт "
      "разницу во времени, кнопки — дневные или ночные пролёты.\n\n"
      "**🔦 Пролёты ICESat-2.** Пролёты ICESat-2, найденные `icesat2.py`, "
      "с ближайшей парой AMSR2/AMSR3. Строки «прогноз» — это прогноз.\n\n"
      "**🗺️ Карта AMSR3.** Выберите файл AMSR3, трек и район карты, затем нажмите "
      "«Построить карту». «Сохранить PNG» записывает картинку в папку.\n\n"
      "**Файлы.** Программа читает файлы в своей папке. Она их никогда не изменяет "
      "и не заменяет; сохранённая карта всегда получает новое имя.\n\n"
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
  },
  "val": {"day (asc)": "день (восх.)", "night (desc)": "ночь (нисх.)",
          "partial scene: time estimate unreliable": "неполная сцена: оценка времени ненадёжна",
          "asc": "восх.", "desc": "нисх."},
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
