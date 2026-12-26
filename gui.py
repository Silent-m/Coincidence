"""Coincidence — Streamlit interface (English / Russian).

Run from the project folder:
    python -m streamlit run gui.py --server.port 8510 --server.address localhost
(without --server.address localhost other computers could open it; it then refuses to work)

Only the pair search and the search for passes over a cyclone (JAXA catalogue), the GMI
search (JAXA or NASA catalogue) and the Download tab (catalogue and SFTP) use the internet;
the rest only reads files already in the folder. Files written: a new CSV after each pair or GMI search,
a new file in data/cyclone_passes after each search for passes over a cyclone, a map or cyclone PNG on
request, and the downloaded areas in data/amsr3_subsets, data/amsr2_subsets or data/gmi_subsets. Data and results are looked for in their subfolders (see paths.py) and at
the top of the project folder. A file that exists is never overwritten (_2, _3 ... are added).
The one exception is data/download_login.json: the last G-Portal user name and key path that
worked (never the key itself).
"""

import contextlib
import datetime as dt
import glob
import json
import math
import os
import re
import threading
import time

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

import amsr2_map
import amsr3_get
import amsr3_map
import coincidence
import cyclone
import cyclone_map
import era5_get
import gmi_map
import pass_preview
import paths
import subset_map
import track_depth
from locales import _T
from version import VERSION

st.set_page_config(
    page_title="Coincidence",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="expanded",
)

HERE = os.path.dirname(os.path.abspath(__file__))  # data and results are looked for here
LOGIN = os.path.join(HERE, "data", "download_login.json")  # user name + key path, never the key
PYTHON = "py" if os.name == "nt" else "python3"  # how the commands shown in the Cyclone tab start
FIRST_DATA = dt.date(2012, 7, 1)  # earliest day in the date fields: AMSR2 data start in July 2012
# After Exit. A browser lets a page close its own tab only if nothing else was opened in that tab
# before; otherwise it does nothing and the message stays. The page itself has to ask: Chrome does
# not accept it from the frame this script runs in.
CLOSE_TAB = ("<script>const page = window.parent.document, ask = page.createElement('script');"
             "ask.textContent = 'window.close()'; page.body.append(ask);</script>")


def files(pattern, *kinds):
    """Files matching pattern in the subfolders of `kinds` and at the top of the project
    folder, as paths relative to the project folder, sorted."""
    places = [paths.folder(k) for k in kinds] + [HERE]
    return sorted({os.path.relpath(p, HERE) for d in places for p in glob.glob(os.path.join(d, pattern))})


def read_table(name, need=()):
    """A results CSV, all columns as text. If it cannot be read, or a needed column is
    missing: a message, and an empty table with the needed columns."""
    try:
        df = pd.read_csv(os.path.join(HERE, name), dtype=str, encoding="utf-8-sig",
                         keep_default_na=False)
        if all(c in df.columns for c in need):
            return df
    except (OSError, ValueError):               # damaged, empty or not a table
        pass
    st.error(L["csv_fail"](name))
    return pd.DataFrame(columns=list(need), dtype=str)


def load_login():
    """The remembered user name and key path; empty if there are none or the file is damaged."""
    try:
        with open(LOGIN, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d["user"], str) and isinstance(d["key_path"], str):
            return d["user"], d["key_path"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return "", ""


def save_login(user, key_path):
    """Remember them for next time. If the file cannot be written, nothing is lost."""
    if (user, key_path) != load_login():
        try:
            with open(LOGIN, "w", encoding="utf-8") as f:
                json.dump({"user": user, "key_path": key_path}, f, ensure_ascii=False, indent=1)
        except OSError:
            pass


def show_table(df, keep):
    """Table with translated column names and values (the CSV itself is not changed)."""
    df = df[[c for c in keep if c in df.columns]].copy()
    for c in ("pass", "note", "icesat2_dir", "gmi_dir", "match"):
        if c in df.columns:
            df[c] = df[c].map(lambda v: L["val"].get(v, v))
    if "status" in df.columns:
        df["status"] = df["status"].map(lambda v: L.get(v, v))
    st.dataframe(df.rename(columns=L["cols"]), hide_index=True, width="stretch")


# ─── Helpers for the tabs that use the internet ───────────────────────────────
class _LiveLog:
    """Shows the printed messages in the page while the program works."""

    def __init__(self, box):
        self.box, self.text = box, ""

    def write(self, s):
        self.text += s
        if s.endswith("\n"):
            self.box.code(self.text[-8000:])  # last lines only
        return len(s)

    def flush(self):
        pass


def _md(text):
    """Text for Streamlit markdown: "$" would start a formula."""
    return text.replace("$", "\\$")


def _show_stop(kind, detail):
    """Plain reason in the current language, technical text below (as in Lerma)."""
    st.error(_md(L["get_why"](kind)))
    if detail:
        with st.expander(L["get_details"], expanded=False):
            st.code(detail, language=None)


def _show_result(res):
    """Summary, then one line per reason with the passes it concerns, then details."""
    by = {"written": [], "have": [], "skipped": [], "failed": []}
    for r in res["passes"]:
        by[r["status"]].append(r)
    (st.success if by["written"] or by["have"] else st.info)(L["get_result"](
        len(by["written"]), len(by["have"]), len(by["skipped"]), len(by["failed"]), res["mb"]))
    there = [f"- {r['pass']['t']:%Y-%m-%d %H:%M}: {L['ghz_list'](names)} — `{name}`"
             for r in res["passes"] for names, name in amsr3_get.have_text(r["have"])]
    if there:
        st.info(_md(L["get_there"] + "\n\n" + "\n".join(there)))
    for status, head, style in (("skipped", L["get_skipped"], st.info),
                                ("failed", L["get_failed"], st.warning)):
        if not by[status]:
            continue
        kinds = {}
        for r in by[status]:
            kinds.setdefault(r["kind"], []).append(r["pass"]["t"].strftime("%Y-%m-%d %H:%M"))
        lines = []
        for kind, times in kinds.items():
            text = (L.get(f"get_skip_{kind}") if status == "skipped" else None) or L["get_why"](kind)
            more = ", …" if len(times) > 6 else ""
            lines.append(f"- **{text}** ({len(times)}: {', '.join(times[:6])}{more})")
        style(_md(head + "\n\n" + "\n".join(lines)))
    if by["failed"]:
        with st.expander(L["get_details"], expanded=False):
            st.code("\n".join(f"{r['pass']['t']:%Y-%m-%d %H:%M}  {r['kind']}  {r['pass']['id']}\n"
                               f"    {r['detail']}" for r in by["failed"]), language=None)


def _keep(tab, what, *args):
    """Remember the last message of a tab, so that it stays when the page is redrawn
    (for example after a language switch). what: "result", "stop" or a text name in L."""
    st.session_state[f"_msg_{tab}"] = (what, args)


def _show_kept(tab):
    """Show the remembered message of a tab in the current language."""
    what, args = st.session_state.get(f"_msg_{tab}", ("", ()))
    if what == "result":
        _show_result(*args)
    elif what == "stop":
        _show_stop(*args)
    elif what:
        st.success(L[what](*args))


def _tick_all(tab, on):
    """Select all / Deselect all: the list is made anew (new number in its key), all ticked or none."""
    n = st.session_state[f"_{tab}_n"] + 1
    st.session_state.update({f"_{tab}_n": n, f"_{tab}_ticks": (n, on)})


def _first_ticks(tab, count):
    """The ticks of a new list: all, unless "Deselect all" has made this list."""
    n, on = st.session_state.get(f"_{tab}_ticks", (None, True))
    return [on or n != st.session_state[f"_{tab}_n"]] * count


def _tick_buttons(place, tab, ticks):
    """The two buttons above a list (as in Lerma); off when there is nothing to change."""
    c1, c2, _ = place.columns([1, 1, 4])
    c1.button(L["tick_all"], key=f"{tab}_all", on_click=_tick_all, args=(tab, True),
              disabled=bool(ticks.all()), width="stretch")
    c2.button(L["tick_none"], key=f"{tab}_none", on_click=_tick_all, args=(tab, False),
              disabled=not ticks.any(), width="stretch")


def date_inputs(prefix, first, last):
    """First and last day, same fields in every tab (keys start with prefix), as in Lerma.
    first, last: the days shown at the start. Returns the two chosen days."""
    k0, k1 = f"{prefix}_d0", f"{prefix}_d1"
    st.session_state.setdefault(k0, first)
    st.session_state.setdefault(k1, last)

    # Setting the first day also sets the last day to the same date, so a forgotten
    # last day cannot turn into a long search; it can still be changed afterwards.
    def _sync_last():
        st.session_state[k1] = st.session_state[k0]

    # Streamlit's own lower limit is only ten years back
    c1, c2 = st.columns(2)
    d0 = c1.date_input(L["get_start"], format="DD/MM/YYYY", min_value=FIRST_DATA, key=k0,
                       on_change=_sync_last)
    d1 = c2.date_input(L["get_end"], format="DD/MM/YYYY", min_value=FIRST_DATA, key=k1)
    return d0, d1


def area_inputs(prefix):
    """Rectangle or circle, same fields in every tab (keys start with prefix).
    Returns the area, or None (with a message) if the numbers do not make an area."""
    form = st.radio(L["get_area"], [0, 1], horizontal=True, key=f"{prefix}_form",
                    format_func=lambda i: [L["get_box"], L["get_circle"]][i])
    if form == 0:
        cw, ce, cs, cn = st.columns(4)
        args = {"box": [
            cw.number_input(L["west"], value=52.3, step=0.1, format="%.2f", key=f"{prefix}_w"),
            ce.number_input(L["east"], value=55.2, step=0.1, format="%.2f", key=f"{prefix}_e"),
            cs.number_input(L["south"], value=40.2, step=0.1, format="%.2f", key=f"{prefix}_s"),
            cn.number_input(L["north"], value=42.7, step=0.1, format="%.2f", key=f"{prefix}_n")]}
    else:
        for k, v in (("lon", 53.6), ("lat", 41.3), ("r", 60.0)):   # the Cyclone tab can set them
            st.session_state.setdefault(f"{prefix}_{k}", v)
        cx, cy, cr = st.columns(3)
        args = {"circle": [
            cx.number_input(L["get_lon"], step=0.1, format="%.2f", key=f"{prefix}_lon"),
            cy.number_input(L["get_lat"], step=0.1, format="%.2f", key=f"{prefix}_lat"),
            cr.number_input(L["get_radius"], step=5.0, format="%.0f", key=f"{prefix}_r")]}
    try:
        return amsr3_get.Area(**args)
    except ValueError:
        st.error(L["get_bad_area"])
        return None


# The browser remembers these choices by their label. When the labels change (other
# language, other instrument), the old label fits none of the new ones and the choice
# is lost, so the choice itself is set again.
def _keep_choices():
    for k in list(st.session_state):
        if (k in ("ps_form", "gs_form", "get_form", "pairs_pass", "gs_pairs", "map_set", "map_track",
                  "map_scale", "map_region", "cy_pick")
                or str(k).startswith(("get_chans_", "map_nc_", "map_ch_", "cm_on_"))):
            st.session_state[k] = st.session_state[k]


# ─── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    _lang = st.selectbox("🌐 Language / Язык", ["English", "Русский"], index=1,
                         label_visibility="collapsed", key="_lang_sel", on_change=_keep_choices)
    _L = "ru" if _lang == "Русский" else "en"
    L = _T[_L]   # shorthand accessor
    # Calendar of st.date_input: Streamlit takes the month names and the first day of
    # the week from the browser language and has no parameter for it, so that language
    # is set from the interface language (same as Lerma). The resize event makes
    # Streamlit read it again at once. The style hides the empty element.
    st.html(f"""<span class="coin-cal-locale"></span>
<style>.stElementContainer:has(.coin-cal-locale) {{display: none;}}</style>
<script>
(function () {{
  var loc = "{'ru-RU' if _L == 'ru' else 'en-GB'}";
  try {{
    Object.defineProperty(navigator, "language",
      {{get: function () {{ return loc; }}, configurable: true}});
    window[Symbol.for("react-aria.i18n.locale")] = loc;
    window.dispatchEvent(new Event("languagechange"));
    window.dispatchEvent(new Event("resize"));
  }} catch (e) {{}}
}})();
</script>""", unsafe_allow_javascript=True)
    st.markdown("---")
    st.caption(f"Coincidence {VERSION}")
    st.caption(L["folder"](HERE))
    st.caption(L["offline"])
    st.markdown("---")
    with st.expander(L["adv"], expanded=False, key="adv_box"):
        # stored as integer, language-independent: 0 = JAXA, 1 = NASA
        gmi_src = st.radio(L["adv_gmi"], [0, 1], key="adv_gmi", help=L["adv_gmi_help"],
                           format_func=lambda i: ["JAXA (G-Portal)", "NASA (Earthdata)"][i])
        shores = files("*shoreline*.csv", "shoreline")  # for the Map tab
        shore = st.selectbox(L["shore"], shores, key="map_shore", help=L["shore_help"]) if shores else ""
    st.markdown("---")
    if st.button(L["btn_help"], width="stretch", key="k_help"):
        st.session_state["_show_help"] = True
    st.markdown("---")
    if st.button(L["btn_exit"], help=L["exit_help"], width="stretch", key="k_exit"):
        st.warning(L["shutting"])
        st.iframe(CLOSE_TAB, height=1)  # runs the script; 0 is refused, 1 pixel is not seen
        time.sleep(1)  # let the message and the script reach the browser
        os._exit(0)    # stops the program (same as Lerma)


# ─── This computer only ───────────────────────────────────────────────────────
if st.get_option("server.address") not in ("localhost", "127.0.0.1", "::1"):
    st.error(L["not_local"])
    st.stop()


# ─── Help window ──────────────────────────────────────────────────────────────
@st.dialog(" ", width="large")
def _help_dialog():
    st.markdown(f"### {L['help_title']}")
    st.markdown(L["help_text"])


if st.session_state.get("_show_help"):
    st.session_state["_show_help"] = False
    _help_dialog()

st.title(L["title"])
st.caption(L["subtitle"])

# Open tab kept as a language-independent index, so a language switch reopens
# the same tab under its new name (same pattern as Lerma).
if "_tab_idx" not in st.session_state:
    st.session_state["_tab_idx"] = 0
_tab_labels = [L["tab_pairs"], L["tab_ice"], L["tab_gmi"], L["tab_map"], L["tab_cyclone"],
               L["tab_get"]]
st.session_state["_tab_key"] = _tab_labels[st.session_state["_tab_idx"]]


def _on_tab_change():
    if st.session_state["_tab_key"] in _tab_labels:
        st.session_state["_tab_idx"] = _tab_labels.index(st.session_state["_tab_key"])


tab_pairs, tab_ice, tab_gmi, tab_map, tab_cyclone, tab_get = st.tabs(
    _tab_labels, key="_tab_key", on_change=_on_tab_change)

# ─── AMSR2 / AMSR3 pairs ──────────────────────────────────────────────────────
with tab_pairs:
    st.caption(L["pairs_help"])
    with st.expander(L["ps_title"], expanded=not files("*pairs*.csv", "pairs"), key="ps_box"):
        st.caption(L["ps_help"])
        p0, p1 = date_inputs("ps", dt.date(2025, 8, 11), dt.datetime.now(dt.timezone.utc).date())
        ps_area = area_inputs("ps")
        ps_cover = st.slider(L["ps_cover"], 5, 100, 90, step=5, key="ps_cover")
        if p1 < p0:
            st.error(L["get_bad_dates"])
        if st.button(L["ps_search"], disabled=ps_area is None or p1 < p0, key="ps_btn"):
            st.session_state.pop("_msg_pairs", None)
            start = dt.datetime(p0.year, p0.month, p0.day, tzinfo=dt.timezone.utc)
            end = dt.datetime(p1.year, p1.month, p1.day, tzinfo=dt.timezone.utc) + dt.timedelta(days=1)
            with st.spinner(L["ps_running"]):
                try:
                    with contextlib.redirect_stdout(_LiveLog(st.empty())):
                        pairs = coincidence.find_pairs(ps_area, start, end, min_cover=ps_cover)
                        out, _ = coincidence.write_pairs(
                            paths.new(f"amsr2_amsr3_pairs_{p0:%Y%m%d}_{p1:%Y%m%d}.csv", "pairs"),
                            pairs, ps_area)
                    st.session_state["pairs_file"] = os.path.relpath(out, HERE)  # show the new file
                    _keep("pairs", "ps_saved", os.path.relpath(out, HERE), len(pairs))
                except SystemExit as e:     # get_json stops after its tries
                    _keep("pairs", "stop", "catalogue", str(e))
                except OSError as e:
                    _keep("pairs", "stop", "write", f"{type(e).__name__}: {e}")
    _show_kept("pairs")
    names = files("*pairs*.csv", "pairs")
    if not names:
        st.info(L["no_files"]("*pairs*.csv"))
    else:
        name = st.selectbox(L["file"], names, key="pairs_file")
        df = read_table(name, ["gap_min_amsr3_minus_amsr2", "pass"])
        gap = pd.to_numeric(df["gap_min_amsr3_minus_amsr2"], errors="coerce").abs()
        c1, c2 = st.columns([2, 1])
        with c1:
            lo, hi = st.slider(L["gap"], 0, 100, (0, 10), key="pairs_gap")
        with c2:
            # stored as integer, language-independent (same pattern as Lerma)
            pick = st.radio(L["pass"], [0, 1, 2], horizontal=True, key="pairs_pass",
                            format_func=lambda i: [L["pass_all"], L["pass_day"],
                                                   L["pass_night"]][i])
        keep = (gap >= lo) & (gap <= hi)
        if pick == 1:
            keep &= df["pass"].str.startswith("day")
        elif pick == 2:
            keep &= df["pass"].str.startswith("night")
        if "area" in df.columns and len(df):
            st.caption(L["ps_area"](df["area"].iloc[0]))
        st.markdown(L["n_pairs"](int(keep.sum()), len(df)))
        show_table(df[keep], ["date_utc", "pass", "amsr2_utc", "amsr3_utc",
                              "gap_min_amsr3_minus_amsr2", "amsr2_cover_pct", "amsr3_cover_pct",
                              "note", "amsr2_quality", "amsr3_quality"])

# ─── ICESat-2 crossings ───────────────────────────────────────────────────────
with tab_ice:
    st.caption(L["ice_help"])
    names = files("icesat2*crossings*.csv", "icesat2")
    if not names:
        st.info(L["no_files"]("icesat2*crossings*.csv"))
    else:
        name = st.selectbox(L["file"], names, key="ice_file")
        df = read_table(name)
        if st.checkbox(L["only_obs"], key="ice_obs") and "status" in df.columns:
            shown = df[df["status"] == "observed"]
        else:
            shown = df
        st.markdown(L["n_cross"](len(shown), len(df)))
        show_table(shown, ["status", "icesat2_utc", "icesat2_dir", "beams", "n_points",
                           "amsr2_utc", "amsr3_utc", "gap_min_icesat2_minus_amsr2",
                           "gap_min_icesat2_minus_amsr3", "gap_min_amsr3_minus_amsr2"])

# ─── GMI passes ───────────────────────────────────────────────────────────────
with tab_gmi:
    st.caption(L["gmi_help"])
    with st.expander(L["gs_title"], expanded=not files("gmi_passes*.csv", "gmi_passes"),
                     key="gs_box"):
        src = ["jaxa", "nasa"][gmi_src]
        st.caption(L["gs_help"](src.upper()))
        today = dt.datetime.now(dt.timezone.utc).date()
        g0, g1 = date_inputs("gs", today - dt.timedelta(days=30), today)
        gs_area = area_inputs("gs")
        gs_cover = st.slider(L["gs_cover"], 0, 100, 50, step=5, key="gs_cover")
        c1, c2 = st.columns([2, 1])
        gs_pairs = c1.selectbox(L["gs_pairs"], [""] + files("*pairs*.csv", "pairs"), key="gs_pairs",
                                format_func=lambda n: n or L["gs_no_pairs"])
        gs_gap = c2.number_input(L["gs_gap"], min_value=1, value=90, step=5, key="gs_gap",
                                 disabled=not gs_pairs)
        if g1 < g0:
            st.error(L["get_bad_dates"])
        if st.button(L["get_search"], disabled=gs_area is None or g1 < g0, key="gs_btn"):
            st.session_state.pop("_msg_gmi", None)
            rows = None
            with st.spinner(L["gs_running"](src.upper())):
                try:
                    import gmi_search  # only here: it loads NASA's library, which is slow to start
                    with contextlib.redirect_stdout(_LiveLog(st.empty())):
                        pairs = (gmi_search.read_pairs(os.path.join(HERE, gs_pairs), True)
                                 if gs_pairs else [])
                        rows = gmi_search.find_passes(gs_area, g0, g1, src, min_cover=gs_cover,
                                                      pairs=pairs, max_gap=gs_gap)
                except SystemExit as e:     # JAXA's catalogue: get_json stops after its tries
                    _keep("gmi", "stop", "catalogue", str(e))
                except Exception as e:      # NASA's library has many kinds of errors
                    _keep("gmi", "stop", "nasa" if src == "nasa" else "other", f"{type(e).__name__}: {e}")
            if rows is not None:
                try:
                    out = gmi_search.write_passes(f"gmi_passes_{g0:%Y%m%d}_{g1:%Y%m%d}.csv", rows)
                    st.session_state["gmi_file"] = os.path.relpath(out, HERE)  # show the new file
                    _keep("gmi", "gs_saved", os.path.relpath(out, HERE), len(rows))
                except OSError as e:
                    _keep("gmi", "stop", "write", f"{type(e).__name__}: {e}")
    _show_kept("gmi")
    names = files("gmi_passes*.csv", "gmi_passes")
    if not names:
        st.info(L["no_files"]("gmi_passes*.csv"))
    else:
        name = st.selectbox(L["file"], names, key="gmi_file")
        df = read_table(name)
        shown = df
        if "match" in df.columns and df["match"].ne("").any():
            if st.checkbox(L["gs_only"], key="gmi_only"):
                shown = df[df["match"] == "yes"]
        else:  # searched without a pairs list: no empty columns
            shown = df[[c for c in df.columns if "amsr" not in c and c != "match"]]
        if "area" in df.columns and len(df):
            st.caption(L["ps_area"](df["area"].iloc[0]))
        st.markdown(L["n_cross"](len(shown), len(df)))
        show_table(shown, ["gmi_utc", "gmi_dir", "cover_pct", "match", "amsr2_utc", "amsr3_utc",
                           "gap_min_gmi_minus_amsr2", "gap_min_gmi_minus_amsr3", "note",
                           "product", "size_mb", "gmi_granule"])

# ─── Map (AMSR3, AMSR2 or GMI) ────────────────────────────────────────────────
# instrument: file pattern, data folder, name pattern (date, time, A/D), map module, channel sets
# (a GMI file holds a whole orbit: its name gives the start of the orbit and no A/D)
MAP_INST = [
    ("AMSR3", "GGWAM3_*S1BTBB*.nc", "amsr3", r"GGWAM3_(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)([AD])",
     amsr3_map, [amsr3_map.channel_set(s) for s in ("23-36", "6-10-89")]),
    ("AMSR2", "GW1AM2_*L1SGBTBR*.h5", "amsr2", r"GW1AM2_(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)_\d{3}([AD])",
     amsr2_map, [amsr2_map.SETS[s] for s in ("23-36", "6-10-89")]),
    ("GMI", "1B.GPM.GMI.TB*.nc", "gmi", r"\.(\d{4})(\d\d)(\d\d)-S(\d\d)(\d\d)\d\d-E()",
     gmi_map, [gmi_map.SETS[s] for s in ("23-36", "10-89")]),
]


def _freqs(chans):
    """Frequencies as shown in the picture, for the channel choice."""
    if isinstance(chans[0], str):                         # AMSR2: names only
        return [amsr2_map.LABEL.get(c, c) for c in chans]
    return [a if isinstance(b, dict) else b for a, b in chans]  # GMI: (GHz, channels), AMSR3: (code, GHz)


@st.cache_data(show_spinner=False)
def _read_subset(path, mtime):  # mtime: read again only if the file has changed
    try:
        return subset_map.info(path)
    except Exception:  # damaged or another kind of file
        return None


def subset_info(name):
    """Channels and box of a downloaded area (see subset_map.info), None if it cannot be read."""
    path = os.path.join(HERE, name)
    return _read_subset(path, os.path.getmtime(path)) if os.path.isfile(path) else None


with tab_map:
    st.caption(L["map_help"])
    c1, c2 = st.columns(2)
    # both stored as integers, language-independent (same pattern as Lerma)
    mi = c1.radio(L["get_inst"], list(range(len(MAP_INST))), horizontal=True, key="map_inst",
                  format_func=lambda i: MAP_INST[i][0], on_change=_keep_choices)
    inst_name, pattern, kind, name_re, mod, sets = MAP_INST[mi]
    subsets = files(f"{kind}_*.nc", f"{kind}_subsets")  # areas saved by the Download tab
    ncs = files(pattern, kind) + subsets
    if not ncs:
        st.info(L["no_files"](pattern))
    else:
        def nc_label(n):
            if n in subsets:
                m, got = re.search(subset_map.NAME, os.path.basename(n)), subset_info(n)
                if not (m and got):
                    return f"{L['subset']} — {n}"
                _, y, mo, d, h, mi_, ad = m.groups()
                return (f"{y}-{mo}-{d} {h}:{mi_}, {L['asc' if ad == 'A' else 'desc']} — {L['subset']}, "
                        f"{L['map_set_opt'](_freqs(got[0]))} — {n}")
            m = re.search(name_re, n)
            if not m:
                return n
            y, mo, d, h, mi_, ad = m.groups()
            way = L[{"A": "asc", "D": "desc"}.get(ad, "orbit_start")]
            return f"{y}-{mo}-{d} {h}:{mi_}, {way} — {n}"

        nc = st.selectbox(L["nc"](inst_name), ncs, format_func=nc_label, key=f"map_nc_{kind}")
        subset = subset_info(nc) if nc in subsets else None
        # channels, beside the instrument: a set for a whole file, a box for each one in an area
        if nc not in subsets:
            si = c2.radio(L["map_set"], [0, 1], horizontal=True, key="map_set",
                          format_func=lambda i: L["map_set_opt"](_freqs(sets[i])))
            chans = sets[si]
        else:
            st.session_state["map_set"] = st.session_state.get("map_set", 0)  # kept while not shown
            chans = []
            if subset is None:
                st.error(L["map_fail"](nc))
            else:
                c2.caption(L["map_set"])
                places = c2.columns(3)
                for i, (ch, freq) in enumerate(subset[0]):
                    key = f"map_ch_{nc}_{ch}"
                    st.session_state.setdefault(key, True)
                    if places[i % 3].checkbox(L["ghz"](freq), key=key):
                        chans.append((ch, freq))
                if not chans:
                    st.warning(L["map_no_ch"])
        tracks = [""] + files("bathy_*_atl13.csv", "bathy")
        first = next((t for t in tracks if os.path.basename(t) == "bathy_20260618_1011_atl13.csv"), "")
        st.session_state.setdefault("map_track", first)
        track = st.selectbox(L["track"], tracks, key="map_track",
                             format_func=lambda n: n or L["no_track"])

        # A downloaded area fills in its own box; with a whole file the box used before comes back.
        keys = ("box_w", "box_e", "box_s", "box_n")
        for k, v in zip(keys, (52.3, 55.2, 40.2, 42.7)):
            st.session_state.setdefault(k, v)
        box_of, last = (nc if subset else ""), st.session_state.get("_box_of", "")
        if box_of != last:
            if not last:
                st.session_state["_box_whole"] = [st.session_state[k] for k in keys]
            for k, v in zip(keys, subset[1] if subset else st.session_state["_box_whole"]):
                st.session_state[k] = v
            st.session_state["_box_of"] = box_of
        st.markdown(L["box"])
        cw, ce, cs, cn = st.columns(4)
        W = cw.number_input(L["west"], step=0.1, format="%.2f", key="box_w")
        E = ce.number_input(L["east"], step=0.1, format="%.2f", key="box_e")
        S = cs.number_input(L["south"], step=0.1, format="%.2f", key="box_s")
        N = cn.number_input(L["north"], step=0.1, format="%.2f", key="box_n")

        if st.button(L["draw"], type="primary", key="map_draw", disabled=not chans):
            if not (W < E and S < N):
                st.error(L["box_bad"])
            else:
                with st.spinner(L["drawing"]):
                    for k in ("_map", "_depth"):  # free the previous figures
                        if k in st.session_state:
                            plt.close(st.session_state.pop(k)[0])
                    for k in ("_map_png", "_depth_png"):  # and their pictures
                        st.session_state.pop(k, None)
                    try:
                        fig, out = (subset_map if subset else mod).draw_map(
                            os.path.join(HERE, nc),
                            os.path.join(HERE, shore) if shore else "none",
                            os.path.join(HERE, track) if track else "none",
                            [W, E, S, N], lang=_L, channels=chans)
                        st.session_state["_map"] = (fig, out, nc, _L)
                        st.session_state["_spans"] = amsr3_map.panels(fig)
                        st.session_state["_map_freqs"] = [subset_map.ghz(x) for x in _freqs(chans)]
                        st.session_state["_map_n"] = st.session_state.get("_map_n", 0) + 1
                    except SystemExit as e:  # the script stops with a message
                        st.error(str(e))
                    except (OSError, KeyError, ValueError, IndexError) as e:  # damaged or unexpected file
                        st.error(L["map_fail"](nc))
                        with st.expander(L["get_details"], expanded=False):
                            st.code(f"{type(e).__name__}: {e}", language=None)
                    if track and "_map" in st.session_state:  # depth picture of the same track
                        try:
                            dfig, dout = track_depth.draw_depth(os.path.join(HERE, track), lang=_L)
                            st.session_state["_depth"] = (dfig, dout, track)
                        except (SystemExit, ValueError, KeyError) as e:
                            st.warning(L["depth_fail"](str(e)))

        if "_map" in st.session_state:
            fig, out, src, map_lang = st.session_state["_map"]
            st.caption(L["map_of"](src))
            if map_lang != _L:  # drawn before a language switch
                st.info(L["redraw"])
            # colour scale: 0 = each panel its own, 1 = V and H the same, 2 = fixed per channel
            scale = st.radio(L["scale"], [0, 1, 2], horizontal=True, key="map_scale",
                             format_func=lambda i: L["scale_opt"][i], help=L["scale_help"])
            region = st.session_state.setdefault("map_region", 0)
            if scale == 2:
                region = st.radio(L["region"], [0, 1], horizontal=True, key="map_region",
                                  format_func=lambda i: L["region_opt"][i], help=L["region_help"])
            else:
                st.session_state["map_region"] = region  # remembered while it is not shown
            fixed = ("land_water", "open_sea")[region]
            no_fixed = [f for f in st.session_state["_map_freqs"]
                        if amsr3_map.fixed_span(fixed, f, 0) is None]
            if scale == 2 and no_fixed:
                st.caption(L["no_fixed"](L["map_set_opt"]([f"{f:g}" for f in no_fixed])))

            # colour span of each panel; the file is not read again. A new map or another
            # scale gets new sliders (numbers in the key), so the handles start afresh.
            panels = [(title, im, lo, hi, im.axes.get_subplotspec().rowspan.start,
                       im.axes.get_subplotspec().colspan.start)  # row = channel; V left, H right
                      for title, im, lo, hi in st.session_state["_spans"]]
            spans = []
            for k, (title, im, lo, hi, row, col) in enumerate(panels):
                span = (amsr3_map.fixed_span(fixed, st.session_state["_map_freqs"][row], col)
                        if scale == 2 else None)
                if span:
                    a, b = span
                else:
                    same = [q for q in panels if q[4] == row] if scale == 1 else [panels[k]]
                    a = math.floor(min(q[2] for q in same))
                    b = math.floor(max(q[3] for q in same)) + 1
                a, b = max(a, amsr3_map.SCALE_ENDS[0]), min(b, amsr3_map.SCALE_ENDS[1])
                spans.append((title, im, lo, hi, col, a, b,
                              f"span_{st.session_state['_map_n']}_{scale}_{region}_{k}"))

            def _reset_spans():
                for *_, a, b, key in spans:
                    st.session_state[key] = (a, b)

            st.markdown(L["span"], help=L["span_help"])
            sc = st.columns(2)
            chosen = []
            for title, im, lo, hi, col, a, b, key in spans:
                st.session_state.setdefault(key, (a, b))
                chosen.append(sc[col].slider(title, *amsr3_map.SCALE_ENDS, step=1, key=key))
                if chosen[-1][0] >= chosen[-1][1]:
                    sc[col].warning(L["span_bad"])
            st.button(L["span_reset"], key="span_reset", on_click=_reset_spans)
            # the picture is made again only when a span has changed, not at every click
            shown = (st.session_state["_map_n"], tuple(chosen))
            if st.session_state.get("_map_png", (None,))[0] != shown:
                for (title, im, lo, hi, *_), (low, high) in zip(spans, chosen):
                    if low < high and im.get_clim() != (low, high):
                        amsr3_map.set_span(im, low, high, lo, hi)
                st.session_state["_map_png"] = (shown, amsr3_map.png_bytes(fig))
            st.image(st.session_state["_map_png"][1], width="stretch")
            if st.button(L["save"], key="map_save"):
                try:
                    used = amsr3_map.save_png(fig, paths.new(out, "maps"))
                    st.success(L["saved"](os.path.relpath(used, HERE)))
                except OSError as e:
                    _show_stop("write", f"{type(e).__name__}: {e}")

        if "_depth" in st.session_state:  # under the map, its own PNG (download as in Lerma)
            dfig, dout, dsrc = st.session_state["_depth"]
            st.markdown("---")
            st.caption(L["depth_of"](dsrc))
            if "_depth_png" not in st.session_state:  # made once, it does not change
                st.session_state["_depth_png"] = amsr3_map.png_bytes(dfig)
            st.image(st.session_state["_depth_png"], width="stretch")

            def _depth_png():
                return amsr3_map.png_bytes(dfig, dpi=150)
            st.download_button(L["dl_depth"], data=_depth_png, file_name=dout, mime="image/png",
                               key="dl_depth", on_click="ignore", help=L["dl_depth_help"])

# ─── Download ─────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False, max_entries=20)
def _missing(inst_key, area_text, chans, keys, state, _passes, _area):
    """Channels still to download for each pass. state: names, sizes and times of the saved
    files, so the files are read again only after a change."""
    inst = amsr3_get.INSTRUMENTS[inst_key]
    saved = amsr3_get.saved_files([inst["out"]])
    return [[c for c in chans if c not in amsr3_get.already_there(inst, p, _area, chans, saved)]
            for p in _passes]


def _folder_state(folder):
    """(name, size, time) of the files in a folder; empty if there is no folder."""
    try:
        with os.scandir(folder) as d:
            return sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for e in d
                          if e.name.lower().endswith(".nc"))
    except OSError:
        return []


with tab_get:
    st.caption(L["get_help"])
    inst_key = st.selectbox(L["get_inst"], list(amsr3_get.INSTRUMENTS), key="get_inst",
                            format_func=lambda k: amsr3_get.INSTRUMENTS[k]["label"])
    inst = amsr3_get.INSTRUMENTS[inst_key]
    d0, d1 = date_inputs("get", dt.date(2025, 9, 18), dt.date(2025, 9, 18))
    area = area_inputs("get")
    st.session_state.setdefault("get_cover", 90)
    cover = st.slider(L["get_cover"], 5, 100, step=5, key="get_cover")
    st.session_state.setdefault(f"get_chans_{inst_key}", list(inst["default"]))
    chans = st.multiselect(L["get_chans"], list(inst["channels"]),
                           format_func=L["ghz"], key=f"get_chans_{inst_key}")
    if inst_key in ("AMSR2", "GMI"):
        st.caption(L[f"get_{inst_key.lower()}"])
    if "get_user" not in st.session_state:       # page just opened: fill in the last login that worked
        st.session_state["get_user"], st.session_state["get_keyfile"] = load_login()
    cu, ck = st.columns(2)
    user = cu.text_input(L["get_user"], key="get_user")
    keyfile = ck.text_input(L["get_key"], help=L["get_key_help"], key="get_keyfile")
    keyfile = keyfile.strip().strip('"')  # Windows "Copy as path" adds quotes
    out_dir = inst["out"]
    st.caption(L["get_out"](out_dir))

    if d1 < d0:
        st.error(L["get_bad_dates"])
    ok = area is not None and d1 >= d0
    search_id = (inst_key, d0, d1, area.text() if area else "")
    if st.session_state.get("_get_id") != search_id:  # other settings: the old message is out of date
        st.session_state["_get_id"] = search_id
        st.session_state.pop("_msg_get", None)

    if st.button(L["get_search"], disabled=not ok, key="get_search_btn"):
        st.session_state.pop("_msg_get", None)
        start = dt.datetime(d0.year, d0.month, d0.day, tzinfo=dt.timezone.utc)
        end = dt.datetime(d1.year, d1.month, d1.day, tzinfo=dt.timezone.utc) + dt.timedelta(days=1)
        with st.spinner(L["get_searching"]):
            try:
                with contextlib.redirect_stdout(_LiveLog(st.empty())):
                    passes = amsr3_get.find_passes(inst, area, start, end)
                try:
                    maps = pass_preview.pictures(area, passes)
                except Exception:            # shoreline file missing or damaged: the list still works
                    maps = None
                st.session_state["_get_found"] = (search_id, passes, maps)
                st.session_state["_get_n"] = st.session_state.get("_get_n", 0) + 1
            except amsr3_get.GetError as e:
                _keep("get", "stop", e.kind, e.detail)

    found = st.session_state.get("_get_found")
    if found and found[0] != search_id:
        st.info(L["get_research"])
    elif found:
        _, passes, maps = found
        if passes and passes is st.session_state.get("_get_from_cyclone"):
            st.info(L["get_from_cy"](inst_key, passes[0]["t"].strftime("%d.%m.%Y %H:%M")))
        if not passes:
            st.info(L["get_none"])
        else:
            st.markdown(L["get_found"](len(passes)))
            st.caption(L["get_maps"] if maps else L["get_no_maps"])
            up, down = ((L["asc"], L["desc"]) if inst_key == "GMI"   # GMI passes at any hour
                        else (L["pass_day"], L["pass_night"]))
            cols = L["get_cols"]
            buttons = st.container()             # filled below, when the ticks are known
            table = st.data_editor(pd.DataFrame({
                "tick": _first_ticks("get", len(passes)),
                "map": maps or [None] * len(passes),
                "time": [p["t"].strftime("%Y-%m-%d %H:%M") for p in passes],
                "pass": [up if p["dir"] == "A" else down for p in passes],
                "file": [p["id"] for p in passes]}),
                column_config={
                    "tick": st.column_config.CheckboxColumn(cols["tick"]),
                    "map": st.column_config.ImageColumn(cols["map"], width=140 if maps else None),
                    **{k: st.column_config.TextColumn(cols[k]) for k in ("time", "pass", "file")}},
                disabled=["map", "time", "pass", "file"], hide_index=True, width="stretch",
                row_height=100 if maps else None,
                key=f"get_ticks_{st.session_state['_get_n']}")   # new search: all ticked again
            _tick_buttons(buttons, "get", table["tick"])
            chosen = [p for p, t in zip(passes, table["tick"]) if t]
            st.caption(L["get_ticked"](len(chosen), len(passes)))
            if chosen and chans:
                todo = _missing(inst_key, area.text(), chans, [(p["id"], p["dir"]) for p in chosen],
                                _folder_state(out_dir), chosen, area)
                whole = sum(not c for c in todo)
                if whole:
                    st.caption(L["get_have"](whole, len(chosen)))
                if whole < len(chosen):
                    st.caption(L["get_mb"](sum(amsr3_get.estimate_mb(inst, c, area) for c in todo if c),
                                           amsr3_get.MAX_PASS_MB))
            ready = bool(user and keyfile and chans and chosen)
            if not ready:
                st.caption(L["get_need"])
            if st.button(L["get_go"], type="primary", disabled=not ready, key="get_go_btn"):
                st.session_state.pop("_msg_get", None)
                with st.spinner(L["get_running"]):
                    try:
                        with contextlib.redirect_stdout(_LiveLog(st.empty())):
                            res = amsr3_get.run(user, keyfile, area, chans, cover, chosen,
                                                inst, out_dir)
                        if res["login"]:             # there was a login, and it worked
                            save_login(user, keyfile)
                        _keep("get", "result", res)
                    except amsr3_get.GetError as e:  # nothing could be done at all
                        _keep("get", "stop", e.kind, e.detail)
                    except Exception as e:           # not foreseen: still say what happened
                        _keep("get", "stop", "other", f"{type(e).__name__}: {e}")
    _show_kept("get")

# ─── Cyclone ──────────────────────────────────────────────────────────────────


def _need_pressure(lat, lon, when):
    """What to download when there is no pressure for this place and hour: size and command."""
    west, east = lon - 30, lon + 30
    if west < -180:                    # across the 180 meridian: E above 180, as era5_get.py needs
        west, east = west + 360, east + 360
    south, north = max(lat - 20, -90), min(lat + 20, 90)
    first, last = when.date() - dt.timedelta(days=1), when.date() + dt.timedelta(days=1)
    if first.month != when.month:       # an order holds days of one calendar month
        first = when.date()
    if last.month != when.month:
        last = when.date()
    mb = era5_get.estimate_mb(era5_get.make_request([west, east, south, north], first, last))
    st.warning(L["cy_need"](mb))
    st.code(f"{PYTHON} era5_get.py --box {west:g} {east:g} {south:g} {north:g} "
            f"--start {first} --end {last}", language=None)


def _layer_missing(name, kind, detail):
    """Why a layer is not in the picture, and how to get its data. Nothing is downloaded here."""
    if kind == "bad":
        st.warning(L["cm_bad"](L["cm_layers"][name]))
        with st.expander(L["get_details"], expanded=False):
            st.code(detail, language=None)
    elif kind in ("unseen", "library"):
        st.info(L[f"cm_{kind}"])
        if kind == "library":
            st.code(f"{PYTHON} -m pip install eccodes", language=None)
    elif name == "clouds":                       # no image, or some strips are missing
        start, strips = detail
        st.info(L["cm_no_clouds"](kind == "part", 2 * len(strips)))
        st.code(f'{PYTHON} himawari_get.py --time "{cyclone.utc(start):%Y-%m-%d %H:%M}" --strips '
                + " ".join(map(str, strips)), language=None)
    elif name == "jma":
        when = cyclone.utc(detail)
        st.info(L["cm_no_jma"])
        st.code(f"https://osdf-director.osg-htc.org/ncar/gdex/d640001/anl_surf125/{when:%Y%m}/"
                f"anl_surf125.{when:%Y%m%d%H}", language=None)
    else:
        st.info(L[f"cm_no_{name}"])


def _small_missing(pic):
    """Which small maps have no data, and the commands that download them. Nothing is downloaded here."""
    need = {}
    for name, kind, detail in pic["missing"]:
        if kind == "bad":
            st.warning(L["cm_bad"](L["cm_maps"][name]))
            with st.expander(L["get_details"], expanded=False):
                st.code(detail, language=None)
        else:                                    # rain has its own order, one order per calendar month
            rain = name.startswith("rain")
            for h in map(cyclone.utc, detail):
                order = need.setdefault((rain, h.year, h.month), {"maps": [], "names": [], "hours": set()})
                order["hours"].add(h)
                if name not in order["maps"]:
                    order["maps"].append(name)
                    order["names"] += [n for n in ["rain" if rain else name] if n not in order["names"]]
    if not need:
        return
    box, mb, lines = cyclone_map.area(pic["centre"]), 0, []
    for (rain, *_), order in need.items():
        first, last = min(order["hours"]).date(), max(order["hours"]).date()
        hours = range(24) if rain else sorted({h.hour for h in order["hours"]})
        mb += era5_get.estimate_mb(era5_get.make_request(box, first, last, order["names"], hours))
        lines.append(f"{PYTHON} era5_get.py --vars {' '.join(order['names'])} "
                     + ("" if rain else f"--hours {' '.join(map(str, hours))} ")
                     + f"--box {' '.join(map(str, box))} --start {first} --end {last}")
    maps = [L["cm_maps"][n] for n in cyclone_map.SMALL if any(n in o["maps"] for o in need.values())]
    st.info(L["cm_no_small"](maps, mb))
    st.code("\n".join(lines), language=None)


def _small_maps(pic, p):
    """The four small maps under the main picture, with their own button to save them."""
    st.markdown(f"#### {L['cm_small']}")
    small = pic["small"]
    if small["maps"]:
        if pic.get("small_lang") != _L:          # drawn again only in another language
            pic["small_fig"] = cyclone_map.draw_small(small, L)
            pic["small_png"], pic["small_lang"] = amsr3_map.png_bytes(pic["small_fig"], dpi=130), _L
        st.columns([4, 1])[0].image(pic["small_png"], width="stretch")
        st.caption(L["cm_small_note"])
        if st.button(L["save"], key="cm_save_small"):
            try:
                used = amsr3_map.save_png(pic["small_fig"],
                                          paths.new(f"cyclone_{p['t']:%Y%m%d_%H%M}_water.png", "maps"))
                st.success(L["saved"](os.path.relpath(used, HERE)))
            except OSError as e:
                _show_stop("write", f"{type(e).__name__}: {e}")
    _small_missing(small)


def _cyclone_picture(cy, p):
    """The main picture for the pass p: a button, a tick box for each layer, the map; then the small maps."""
    st.markdown("---")
    st.markdown(f"#### {L['cm_head']}")
    st.caption(L["cm_help"])
    t = p["t"].timestamp()
    if st.button(L["cm_draw"], type="primary", key="cm_draw"):
        with st.spinner(L["cm_drawing"]):
            names = {k: [os.path.join(HERE, n) for n in files(pattern, folder)] for k, pattern, folder in (
                ("clouds", "HS_H09_*_B13_*.DAT.bz2", "himawari"), ("era5", "era5_*.nc", "era5"),
                ("jma", "anl_surf*.*", "jra3q"), ("wind", "ascat_*.nc", "ascat"))}
            cy["pic"] = {"data": cyclone_map.read(cy["path"], t, names),
                         "small": cyclone_map.read_small(cy["path"], t, names["era5"])}
    pic = cy.get("pic")
    if not pic or pic["data"]["t"] != t:         # nothing drawn yet for this pass
        return
    show = []
    for box, name in zip(st.columns(len(cyclone_map.LAYERS)), cyclone_map.LAYERS):
        there = name in pic["data"]["layers"]
        if not there:
            box.checkbox(L["cm_layers"][name], False, key=f"cm_off_{name}", disabled=True)
        elif box.checkbox(L["cm_layers"][name], True, key=f"cm_on_{name}"):
            show.append(name)
    if pic.get("shown") != (show, _L):           # drawn again only after a change
        pic["fig"] = cyclone_map.draw(pic["data"], show, L)
        pic["png"], pic["shown"] = amsr3_map.png_bytes(pic["fig"], dpi=130), (show, _L)
    st.columns([4, 1])[0].image(pic["png"], width="stretch")
    st.caption(L["cm_note"])
    if st.button(L["save"], key="cm_save"):
        try:
            used = amsr3_map.save_png(pic["fig"], paths.new(f"cyclone_{p['t']:%Y%m%d_%H%M}.png", "maps"))
            st.success(L["saved"](os.path.relpath(used, HERE)))
        except OSError as e:
            _show_stop("write", f"{type(e).__name__}: {e}")
    for item in pic["data"]["missing"]:
        _layer_missing(*item)
    _small_maps(pic, p)


def _download_radius(p):
    """Radius (km) of the circle for the Download tab: cyclone.AROUND_KM, or less so that it
    does not cross the 180 meridian, which that tab cannot do."""
    room = (180 - abs(p["lon"]) - 2 * amsr3_get.MARGIN) * amsr3_get.KM * math.cos(math.radians(p["lat"]))
    return float(min(cyclone.AROUND_KM, room // 10 * 10))


def _to_download(p):
    """Open the Download tab with this pass alone in the list and a circle around the centre."""
    day, lon, lat, r = p["t"].date(), round(p["lon"], 2), round(p["lat"], 2), _download_radius(p)
    area = amsr3_get.Area(circle=(lon, lat, r))
    try:
        maps = pass_preview.pictures(area, [p])
    except Exception:                    # shoreline file missing or damaged: the list still works
        maps = None
    passes = [p]
    # smallest covered part: a little below the estimate, or the chosen pass could be skipped
    cover = max(5, min(90, int((p["cover"] * 100 - 15) // 5 * 5)))
    st.session_state.update({
        "get_inst": p["inst"], "get_d0": day, "get_d1": day, "get_form": 1, "get_lon": lon,
        "get_lat": lat, "get_r": r, "get_cover": cover, "_get_from_cyclone": passes,
        "_get_found": ((p["inst"], day, day, area.text()), passes, maps),
        "_get_n": st.session_state.get("_get_n", 0) + 1, "_tab_idx": _tab_labels.index(L["tab_get"])})


def _pass_maps(passes):
    """Small maps for the list; None if the shoreline file is missing or damaged: the list still works."""
    try:
        return [pass_preview.pictures(p["area"], [p])[0] for p in passes]
    except Exception:
        return None


def _new_pass_list(cy, passes, unknown, mb, saved):
    """Show this list. mb: received from the catalogue; saved: time of the search if it comes from the disk."""
    cy["passes"] = passes, unknown, _pass_maps(passes), mb, saved
    cy.pop("pic", None)
    st.session_state["_cy_n"] = st.session_state.get("_cy_n", 0) + 1


def _cancel_passes(cy, run):
    if "done" not in run:                # a click that comes too late changes nothing
        cy["cancelled"] = True


def _search_passes(cy, path):
    """Ask the catalogue in a second thread, so that "Cancel" works at once. Any click ends this
    run of the page; the search then stops before its next question and its result is dropped."""
    for k in ("fail", "unsaved"):        # the old list stays if the new search fails
        cy.pop(k, None)
    run, stop, before = {}, threading.Event(), coincidence.RECEIVED

    def work():
        try:
            run["found"] = cyclone.find_passes(path, stop.is_set)
        except BaseException as e:       # also SystemExit: shown by the page, below
            run["error"] = e

    thread = threading.Thread(target=work, daemon=True)
    with st.spinner(L["get_searching"]):
        st.button(L["cy_cancel"], key="cy_pass_cancel", on_click=_cancel_passes, args=(cy, run))
        tick = st.empty()
        thread.start()
        try:
            while thread.is_alive():
                thread.join(0.3)
                tick.empty()             # here Streamlit sees a click and ends this run
        finally:
            stop.set()
        run["done"] = True
        try:
            if "error" in run:
                raise run["error"]
            passes, unknown = run["found"]
            try:
                cyclone.save_passes(path, passes, unknown)
            except OSError as e:         # the list is shown all the same
                cy["unsaved"] = "write", f"{type(e).__name__}: {e}"
            _new_pass_list(cy, passes, unknown, (coincidence.RECEIVED - before) / 1e6, None)
        except SystemExit as e:          # get_json stops after its tries
            cy["fail"] = "catalogue", str(e)
        except Exception as e:           # not foreseen: still say what happened
            cy["fail"] = "other", f"{type(e).__name__}: {e}"
    st.rerun()                           # the button now has its place and name for the new list


with tab_cyclone:
    st.caption(L["cy_help"])
    c1, c2, c3, c4 = st.columns(4)
    cy_lat = c1.number_input(L["cy_lat"], -90.0, 90.0, 56.0, step=0.5, format="%.2f", key="cy_lat")
    cy_lon = c2.number_input(L["cy_lon"], -180.0, 360.0, 170.5, step=0.5, format="%.2f", key="cy_lon")
    cy_day = c3.date_input(L["cy_day"], dt.date(2026, 11, 29), format="DD/MM/YYYY",
                           min_value=FIRST_DATA, key="cy_day")
    cy_time = c4.time_input(L["cy_time"], dt.time(14, 0), step=3600, key="cy_time")
    if st.button(L["cy_follow"], type="primary", key="cy_btn"):
        when = dt.datetime.combine(cy_day, cy_time)
        lon = (cy_lon + 180) % 360 - 180
        st.session_state.pop("_cyclone", None)
        try:
            with st.spinner(L["cy_running"]):
                path = cyclone.follow([os.path.join(HERE, n) for n in files("era5_*.nc", "era5")],
                                      cy_lat, lon, when)
            st.session_state["_cyclone"] = {"path": path}
        except cyclone.NoPath as e:
            st.session_state["_cyclone"] = {"stop": e.kind, "at": (cy_lat, lon, when)}
        except (OSError, KeyError, ValueError) as e:     # damaged or unexpected file
            st.session_state["_cyclone"] = {"stop": "file", "detail": f"{type(e).__name__}: {e}"}
    cy = st.session_state.get("_cyclone", {})
    if cy.get("stop") == "no_data":
        _need_pressure(*cy["at"])
    elif cy.get("stop") == "no_centre":
        st.warning(L["cy_no_centre"](cyclone.START_KM))
    elif cy.get("stop"):
        st.error(L["cy_file"])
        with st.expander(L["get_details"], expanded=False):
            st.code(cy["detail"], language=None)
    elif cy:
        path = cy["path"]
        rows = path["rows"]
        st.markdown(L["cy_found"](len(rows), path["km"]))
        st.markdown("\n".join(f"- {L[side](cyclone.utc(r['t']).strftime('%d.%m.%Y %H:%M'), L['cy_why'][why])}"
                              for side, r, why in (("cy_begin", rows[0], path["begin"]),
                                                   ("cy_end", rows[-1], path["end"]))))
        if path["bad"]:
            st.warning(L["cy_bad"](", ".join(os.path.basename(n) for n in path["bad"])))
        if cy.get("lang") != _L:        # drawn once per language
            cy["png"], cy["lang"] = amsr3_map.png_bytes(cyclone.draw_path(path, L), dpi=130), _L
        c1, c2 = st.columns([3, 2])
        c1.image(cy["png"], width="stretch")
        cols = L["cy_cols"]
        c2.dataframe(pd.DataFrame({
            cols["time"]: [f"{cyclone.utc(r['t']):%Y-%m-%d %H:%M}" for r in rows],
            cols["lat"]: [f"{r['lat']:.2f}" for r in rows],
            cols["lon"]: [f"{(r['lon'] + 180) % 360 - 180:.2f}" for r in rows],
            cols["hpa"]: [f"{r['hpa']:.1f}" for r in rows],
            cols["near"]: [L["cy_near"](*r["near"][:2]) if r["near"] else ""
                           for r in rows]}), hide_index=True, width="stretch", height=640)
        st.caption(L["cy_note"])

        # passes over the moving centre: only after the path is accepted
        st.markdown("---")
        if not cy.get("accepted"):
            st.caption(L["cy_accept_help"])
            st.button(L["cy_accept"], type="primary", key="cy_accept", on_click=cy.update,
                      kwargs={"accepted": True})
        else:
            st.markdown(f"#### {L['cy_pass_title']}")
            st.caption(L["cy_pass_help"])
            if "looked" not in cy:               # once per path: were its passes searched before?
                cy["looked"] = True
                kept = cyclone.load_passes(path)
                if kept:
                    _new_pass_list(cy, kept[0], kept[1], None, kept[2])
            if "passes" not in cy and st.button(L["get_search"], key="cy_pass_btn"):
                _search_passes(cy, path)
            if cy.pop("cancelled", False):
                st.info(L["cy_cancelled"])
            for k in ("fail", "unsaved"):
                if k in cy:
                    _show_stop(*cy[k])
            if "passes" in cy:
                passes, unknown, maps, mb, saved = cy["passes"]
                (st.markdown if passes else st.info)(
                    L["cy_pass_saved"](len(passes), f"{saved:%d.%m.%Y %H:%M}", L["cy_again"]) if saved
                    else L["cy_pass_found"](len(passes), mb))
                # below the message: not where "Accept this path" was, so a double click cannot hit it
                if st.button(L["cy_again"], key="cy_pass_again"):
                    _search_passes(cy, path)
                if unknown:
                    st.caption(L["cy_pass_unknown"](unknown))
                if passes:
                    st.caption(L["cy_pass_maps"](cyclone.AROUND_KM) if maps else L["get_no_maps"])
                    cols = L["cy_pass_cols"](cyclone.AROUND_KM)
                    note = L["val"].get("partial orbit: time estimate unreliable",
                                        "partial orbit: time estimate unreliable")
                    data = {"tick": _first_ticks("cy", len(passes)),
                            "map": maps or [None] * len(passes),
                            "time": [p["t"].strftime("%Y-%m-%d %H:%M") for p in passes],
                            "inst": [p["inst"] for p in passes],
                            "pass": [L["asc"] if p["dir"] == "A" else L["desc"] for p in passes],
                            "hpa": [f"{p['hpa']:.1f}" for p in passes],
                            "lat": [f"{p['lat']:.2f}" for p in passes],
                            "lon": [f"{p['lon']:.2f}" for p in passes],
                            "cover": [f"{p['cover'] * 100:.0f}" for p in passes]}
                    if not all(p["full"] for p in passes):
                        data["note"] = ["" if p["full"] else note for p in passes]
                    buttons = st.container()     # filled below, when the ticks are known
                    table = st.data_editor(pd.DataFrame(data), column_config={
                        "tick": st.column_config.CheckboxColumn(cols["tick"]),
                        "map": st.column_config.ImageColumn(cols["map"], width=140 if maps else None),
                        **{k: st.column_config.TextColumn(cols[k]) for k in data if k not in ("tick", "map")}},
                        disabled=[k for k in data if k != "tick"], hide_index=True, width="stretch",
                        row_height=100 if maps else None,
                        key=f"cy_ticks_{st.session_state['_cy_n']}")   # new search: all ticked again
                    _tick_buttons(buttons, "cy", table["tick"])
                    st.caption(L["cy_ticked"](int(table["tick"].sum()), len(passes)))
                    ticked = [i for i, t in enumerate(table["tick"]) if t]
                    if ticked:
                        pick = st.selectbox(
                            L["cy_pick"], ticked, key="cy_pick",
                            format_func=lambda i: f"{data['time'][i]} UTC, {data['inst'][i]}, {data['pass'][i]}")
                        r = _download_radius(passes[pick])
                        st.button(L["cy_dl"], key="cy_dl", on_click=_to_download, args=(passes[pick],),
                                  disabled=r < 100, help=L["cy_dl_help"])
                        if r < cyclone.AROUND_KM:
                            st.caption(L["cy_dl_180"](r if r >= 100 else 0))
                        _cyclone_picture(cy, passes[pick])
