"""Coincidence — Streamlit interface (English / Russian).

Run from the project folder:
    python -m streamlit run gui.py --server.port 8510 --server.address localhost
(without --server.address localhost other computers could open it; it then refuses to work)

Only the pair search and the search for passes over a cyclone (JAXA catalogue), the GMI
search (JAXA or NASA catalogue), the Download tab (catalogue and SFTP) and the download buttons
in the Cyclone tab (they start era5_get.py, jra3q_get.py, himawari_get.py and meteosat_get.py, files in
data/era5, data/jra3q, data/himawari and data/meteosat) use the internet;
the rest only reads files already in the folder. Files written: a new CSV after each pair or GMI search,
a new file in data/cyclone_passes after each search for passes over a cyclone, a map or cyclone PNG on
request, and the downloaded areas in data/amsr3_subsets, data/amsr2_subsets or data/gmi_subsets. Data and results are looked for in their subfolders (see paths.py) and at
the top of the project folder. A file that exists is never overwritten (_2, _3 ... are added).
There are two exceptions: data/download_login.json, the last G-Portal user name and key path that
worked (never the key itself), and data/interface.json, the language and the cloud colours chosen last and the
box for remembered logins. The logins themselves are kept by Windows (see logins.py).
"""

import contextlib
import datetime as dt
import glob
import json
import math
import os
import re
import subprocess
import sys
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
import jra3q_get
import logins
import meteosat_get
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
LANGS = {"en": "English", "ru": "Русский"}
PYTHON = "py" if os.name == "nt" else "python3"  # how the commands shown in the Cyclone tab start
FIRST_DATA = dt.date(2012, 7, 1)  # earliest day in the date fields: AMSR2 data start in July 2012
# number fields for places, and how many digits fit before and after the point: end of the field's key -> digits
LAT = {"min_value": -90.0, "max_value": 90.0, "step": 0.1, "format": "%.2f"}
LON = {"min_value": -180.0, "max_value": 180.0, "step": 0.1, "format": "%.2f"}
DIGITS = {"lat": (2, 2), "s": (2, 2), "n": (2, 2), "lon": (3, 2), "w": (3, 2), "e": (3, 2), "r": (4, 0), "gap": (4, 0)}
# buttons that wait while a field in their tab is red (start of the button's key): without this the program
# would go on with the last good value, not with the one that is seen
WAIT = ["ps_btn", "gs_btn", "map_draw", "map_prev", "map_next", "get_search_btn", "get_go_btn", "cy_btn",
        "cy_load_btn", "cy_pass_btn", "cy_pass_again", "cm_draw", "cm_load_"]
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


def load_lang():
    """The language chosen last; Russian if there is none or the file is damaged."""
    return "en" if logins.settings().get("lang") == "en" else "ru"


def save_setting(name, value):
    """Remember a choice of the interface for next time. Returns False if the file cannot be written."""
    try:
        os.makedirs(os.path.dirname(logins.SETTINGS), exist_ok=True)
        text = json.dumps({**logins.settings(), name: value})
        with open(logins.SETTINGS, "w", encoding="utf-8") as f:
            f.write(text)
        return True
    except OSError:
        return False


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


def _result_maps(res):
    """The area files of a finished download that the Map tab can draw, in time order: the new ones
    and those that were already there."""
    names = []
    for r in sorted(res["passes"], key=lambda r: r["pass"]["t"]):
        for path in [*r["files"], *r["have"].values()]:
            name = os.path.relpath(path, HERE)
            if name.endswith(".nc") and name not in names and os.path.exists(path):
                names.append(name)
    return names


def _show_map(names, i):
    """Open the Map tab with the area file names[i] and all its channels, and draw it. The other
    names can then be reached there with "Previous" and "Next"."""
    m, got = re.search(subset_map.NAME, os.path.basename(names[i])), subset_info(names[i])
    if m:
        if st.session_state.get("_box_of"):      # borders changed by hand: take those of the file again
            st.session_state["_box_of"] = "?"
        st.session_state.update({
            "map_inst": [row[2] for row in MAP_INST].index(m[1]), f"map_nc_{m[1]}": names[i],
            **{f"map_ch_{names[i]}_{ch}": True for ch, _ in (got[0] if got else ())},
            "_map_group": names, "_map_go": True, "_tab_idx": _tab_labels.index(L["tab_map"])})


def _show_result(res):
    """Summary, then one line per reason with the passes it concerns, then details."""
    if res["left"]:
        st.info(L["get_cancelled"](res["left"]))
    by = {"written": [], "have": [], "skipped": [], "failed": []}
    for r in res["passes"]:
        by[r["status"]].append(r)
    (st.success if by["written"] or by["have"] else st.info)(L["get_result"](
        len(by["written"]), len(by["have"]), len(by["skipped"]), len(by["failed"]), res["mb"]))
    maps = _result_maps(res)
    if maps:
        st.button(L["get_show"](len(maps)), key="get_show_map", on_click=_show_map, args=(maps, 0),
                  help=L["get_show_help"] if len(maps) > 1 else None)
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


# The download runs in a thread of its own: the page stays free, and "Cancel" can stop it.
def _get_start(user, key, *what):
    if "_get_job" in st.session_state:           # one at a time
        return
    run = st.session_state["_get_job"] = {"job": amsr3_get.Job(), "began": time.time(), "login": (user, key)}
    area, chans, cover, chosen, inst, out_dir = what

    def work():
        amsr3_get._thread.job = run["job"]       # its messages go to the box in the page
        try:
            run["end"] = "result", amsr3_get.run(user, key, area, list(chans), cover, list(chosen), inst,
                                                 out_dir, job=run["job"])
        except amsr3_get.GetError as e:          # nothing could be done at all
            run["end"] = "stop", e.kind, e.detail
        except BaseException as e:               # not foreseen: still say what happened
            run["end"] = "stop", "other", f"{type(e).__name__}: {e}"

    run["thread"] = threading.Thread(target=work, daemon=True)
    run["thread"].start()


def _get_finished(search_id):
    """If the download has ended: keep its result for the message."""
    run = st.session_state.get("_get_job")
    if run and not run["thread"].is_alive():
        del st.session_state["_get_job"]
        if run["end"][0] == "result" and run["end"][1]["login"]:    # there was a login, and it worked
            save_login(*run["login"])
        st.session_state["_get_id"] = search_id  # a message about this download is never out of date
        _keep("get", *run["end"])


@st.fragment(run_every=1)
def _get_progress():
    """What the download is doing now, and "Cancel"; only this box is drawn again every second."""
    run = st.session_state.get("_get_job")
    if not run:
        return
    if not run["thread"].is_alive():
        st.rerun()                               # the whole page: shows the result
    with st.container(border=True):
        c1, c2 = st.columns([3, 1], vertical_alignment="center")
        off = run["job"].cancelled()
        gone = int(time.time() - run["began"])
        c1.markdown(f"**{L['get_stopping'] if off else L['get_running']}** {gone // 60}:{gone % 60:02d}")
        c2.button(L["cy_cancel"], key="get_cancel", on_click=run["job"].cancel, disabled=off, width="stretch")
        st.code("\n".join(run["job"].lines[-15:]) or "…", language=None)
        st.caption(L["get_cancel_help"])


def _tick_all(tab, on):
    """Select all / Deselect all: the list is made anew (new number in its key), all ticked or none."""
    n = st.session_state[f"_{tab}_n"] + 1
    st.session_state.update({f"_{tab}_n": n, f"_{tab}_ticks": (n, on)})


def _first_ticks(tab, count, on=False):
    """The ticks of a new list: none (on=True: all), unless one of the two buttons has made this list."""
    n, made = st.session_state.get(f"_{tab}_ticks", (None, on))
    return [made if n == st.session_state[f"_{tab}_n"] else on] * count


def _tick_buttons(place, tab, ticks):
    """The two buttons above a list (as in Lerma); off when there is nothing to change."""
    c1, c2, _ = place.columns([1, 1, 4])
    c1.button(L["tick_all"], key=f"{tab}_all", on_click=_tick_all, args=(tab, True),
              disabled=bool(ticks.all()), width="stretch")
    c2.button(L["tick_none"], key=f"{tab}_none", on_click=_tick_all, args=(tab, False),
              disabled=not ticks.any(), width="stretch")


def today_utc():
    """Last day in the date fields."""
    return dt.datetime.now(dt.timezone.utc).date()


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
    d0 = c1.date_input(L["get_start"], format="DD/MM/YYYY", min_value=FIRST_DATA, max_value=today_utc(), key=k0,
                       on_change=_sync_last)
    d1 = c2.date_input(L["get_end"], format="DD/MM/YYYY", min_value=FIRST_DATA, max_value=today_utc(),
                       key=k1)
    return d0, d1


def area_inputs(prefix):
    """Rectangle or circle, same fields in every tab (keys start with prefix).
    Returns the area, or None (with a message) if the numbers do not make an area."""
    form = st.radio(L["get_area"], [0, 1], horizontal=True, key=f"{prefix}_form",
                    format_func=lambda i: [L["get_box"], L["get_circle"]][i])
    if form == 0:
        cw, ce, cs, cn = st.columns(4)
        args = {"box": [
            cw.number_input(L["west"], value=52.3, key=f"{prefix}_w", **LON),
            ce.number_input(L["east"], value=55.2, key=f"{prefix}_e", **LON),
            cs.number_input(L["south"], value=40.2, key=f"{prefix}_s", **LAT),
            cn.number_input(L["north"], value=42.7, key=f"{prefix}_n", **LAT)]}
    else:
        for k, v in (("lon", 53.6), ("lat", 41.3), ("r", 60.0)):   # the Cyclone tab can set them
            st.session_state.setdefault(f"{prefix}_{k}", v)
        cx, cy, cr = st.columns(3)
        args = {"circle": [
            cx.number_input(L["get_lon"], key=f"{prefix}_lon", **LON),
            cy.number_input(L["get_lat"], key=f"{prefix}_lat", **{**LAT, "min_value": -85.0, "max_value": 85.0}),
            cr.number_input(L["get_radius"], 1.0, 2000.0, step=5.0, format="%.0f", key=f"{prefix}_r")]}
    try:
        area = amsr3_get.Area(**args)
    except ValueError:
        st.error(L["get_bad_area"])
        return None
    if not area.one_box():
        st.error(L["get_no_box"])
        return None
    return area


def _job_stop(job):
    """Stop a download for the picture of the cyclone, with the commands that still wait."""
    job["cancelled"] = True
    proc, reader, lines = job["proc"], job["reader"], job["lines"]
    deleting = st.session_state.setdefault("_cm_deleting", {})
    if proc and proc.poll() is None:
        if _order_number(lines) == "":           # the page stays free while the number is on its way
            threading.Thread(target=_order_wait, args=(proc, lines, deleting), daemon=True).start()
            return
        proc.kill()
        reader.join(2)                           # the last lines
        _order_forget(_order_number(lines), deleting)


def _loading():
    """Is a download running in the Download or the Cyclone tab? One that is being cancelled does not count."""
    get = st.session_state.get("_get_job")
    return bool(get and get["thread"].is_alive() and not get["job"].cancelled()
                or any(run["proc"].poll() is None for run in st.session_state.get("_cy_load", {}).get("runs", {}).values())
                or any(job["thread"].is_alive() and not job["cancelled"]
                       for job in st.session_state.get("_cm_jobs", {}).values()))


def _order_number(lines):
    """Number of the last Meteosat order; "" while it is sent but has no number yet; None if there is no order."""
    last = re.findall(r"^  (?:(sending the order)|order number: ([\w-]+)|FAILED: .*)$", "\n".join(lines), re.M)
    return (last[-1][1] or ("" if last[-1][0] else None)) if last else None


def _order_wait(proc, lines, deleting):
    """"Cancel" between the order and its number: wait for the number, then delete the order. If "Exit" ends
    this wait, meteosat_get.py sees that nobody reads its lines any more and deletes the order itself."""
    while proc.poll() is None and _order_number(lines) == "":
        time.sleep(0.1)
    _order_forget(_order_number(lines), deleting)
    proc.kill()


def _order_forget(number, deleting):
    """A killed meteosat_get.py cannot delete its order at EUMETSAT, where the space for orders is
    limited. A small hidden program does it; it goes on after "Exit" too. If it fails, it leaves a note."""
    if number:                                   # the orders before the last one are deleted already
        try:
            deleting[number] = subprocess.Popen(
                [sys.executable, os.path.join(HERE, "meteosat_get.py"), f"--forget={number}"], cwd=HERE,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:                          # not started
            meteosat_get.keep_note(number)


def _orders_left():
    """A warning for every Meteosat order that could not be deleted at EUMETSAT, with "Delete again"."""
    deleting = st.session_state.setdefault("_cm_deleting", {})

    def running():
        return [n for n, proc in list(deleting.items()) if proc.poll() is None]

    def show():
        busy = running()
        if at_work != bool(busy):
            st.rerun()                           # the whole page: look every 3 seconds, or no more
        for p in sorted(glob.glob(os.path.join(glob.escape(paths.folder("meteosat")), "meteosat_order_*.txt"))):
            number = re.fullmatch(r"meteosat_order_([\w-]+)\.txt", os.path.basename(p))
            if not number:
                continue
            number = number[1]
            if number in busy:
                st.info(L["cm_order_deleting"](number))
            else:
                st.warning(L["cm_order_left"](number, number in deleting))
                st.button(L["cm_order_again"], key=f"cm_order_{number}", on_click=_order_forget,
                          args=(number, deleting))

    at_work = bool(running())
    st.fragment(show, run_every=3 if at_work else None)()


# The browser remembers these choices by their label. When the labels change (other
# language, other instrument), the old label fits none of the new ones and the choice
# is lost, so the choice itself is set again.
def _keep_choices():
    for k in list(st.session_state):
        if (k in ("ps_form", "gs_form", "get_form", "pairs_pass", "gs_pairs", "map_set", "map_track",
                  "map_scale", "map_region", "cy_pick", "cy_for")
                or str(k).startswith(("get_chans_", "map_nc_", "map_ch_", "cm_on_"))):
            st.session_state[k] = st.session_state[k]


def _on_remember():
    if not save_setting("remember_logins", st.session_state["adv_remember"]):
        st.session_state["_remember_msg"] = "fail"


def _forget_logins():
    st.session_state["_remember_msg"] = "gone" if logins.delete_all() else "fail"


def _on_lang():
    _keep_choices()
    save_setting("lang", "ru" if st.session_state["_lang_sel"] == LANGS["ru"] else "en")


# ─── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    if "_lang_sel" not in st.session_state:      # the page has just been opened
        st.session_state["_lang_sel"] = LANGS[load_lang()]
    _lang = st.selectbox("🌐 Language / Язык", list(LANGS.values()),
                         label_visibility="collapsed", key="_lang_sel", on_change=_on_lang)
    _L = "ru" if _lang == LANGS["ru"] else "en"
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
    # Streamlit cannot limit the digits of a number field, so the page does it. It knows the field by its
    # key: a digit too many is not taken; of a pasted number the extra digits after the point are cut.
    st.html(r"""<span class="coin-cal-locale"></span>
<script>
(function () {
  if (window.coinDigits) return;
  window.coinDigits = true;
  var digits = DIGITS, before = new WeakMap();
  function rule(el) {
    var box = el.closest && el.closest(".stNumberInput"), own = box && box.closest("[class*='st-key-']");
    var key = own && /st-key-\w+_([a-z]+)(\s|$)/.exec(own.className);
    return key && digits[key[1]];
  }
  function fits(text, r) {
    var m = /^-?(\d*)(\.(\d*))?$/.exec(text);
    return m && m[1].length <= r[0] && (m[2] ? r[1] > 0 && m[3].length <= r[1] : true);
  }
  document.addEventListener("beforeinput", function (ev) {
    if (rule(ev.target) && ev.target.value !== "") before.set(ev.target, ev.target.value);
  }, true);
  document.addEventListener("input", function (ev) {
    var el = ev.target, r = rule(el), text = el.value;
    if (!r || fits(text, r)) return;
    if (ev.inputType !== "insertText")
      text = text.replace(/\.\d*$/, function (p) { return r[1] ? p.slice(0, r[1] + 1) : ""; });
    if (!fits(text, r)) text = before.get(el) || "";
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, text);
  }, true);
})();
</script>""".replace("DIGITS", json.dumps(DIGITS)), unsafe_allow_javascript=True)
    # Only the page knows that a field is red. It stops the click, names the field and goes to it.
    st.html(r"""<span class="coin-cal-locale"></span>
<script>
(function () {
  window.coinRedText = TEXT;                     // new after a change of the language
  if (window.coinRed) return;
  window.coinRed = true;
  var wait = WAIT, note = null, timer = 0;
  function waits(button) {
    for (var el = button; el; el = el.parentElement)
      for (var name of el.classList)
        if (name.startsWith("st-key-")) return wait.some(function (k) { return name.startsWith("st-key-" + k); });
    return false;
  }
  function red(box) {
    var v = box.matches(".stNumberInput") && box.querySelector("input").validity;
    return v && (v.badInput || v.rangeOverflow || v.rangeUnderflow) ||
      box.querySelector("[aria-invalid='true'], [data-invalid='true']");
  }
  function hide() { if (note) note.remove(); note = null; }
  document.addEventListener("click", function (ev) {
    var button = ev.target.closest && ev.target.closest("button"), tab = button && button.closest("[role='tabpanel']");
    hide();
    if (!tab || !waits(button)) return;
    var box = Array.from(tab.querySelectorAll(".stNumberInput, .stDateInput, .stTimeInput")).find(red);
    if (!box) return;
    ev.preventDefault();
    ev.stopImmediatePropagation();
    var label = box.querySelector("[data-testid='stWidgetLabel']"), at = button.getBoundingClientRect();
    note = document.createElement("div");
    note.setAttribute("role", "alert");
    note.className = "coin-red-note";
    note.textContent = window.coinRedText.replace("{}", label ? label.innerText.trim() : "");
    note.style.cssText = "position:fixed; z-index:1000000; max-width:26rem; padding:.6rem .9rem; border-radius:.5rem;" +
      "background:#fff3cd; color:#3d2f00; border:1px solid #d9b44a; box-shadow:0 2px 8px rgba(0,0,0,.25);" +
      "left:" + Math.max(8, at.left) + "px; top:" + Math.min(at.bottom + 6, window.innerHeight - 90) + "px";
    document.body.append(note);
    var field = box.querySelector("[role='spinbutton'], input");
    if (field) field.focus({preventScroll: false});
    clearTimeout(timer);
    timer = setTimeout(hide, 7000);
  }, true);
  document.addEventListener("input", hide, true);
})();
</script>""".replace("TEXT", json.dumps(L["red_field"])).replace("WAIT", json.dumps(WAIT)),
            unsafe_allow_javascript=True)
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
        st.session_state["adv_remember"] = logins.remembered()
        st.checkbox(L["adv_remember"], key="adv_remember", help=L["adv_remember_help"],
                    on_change=_on_remember, disabled=not logins.AVAILABLE)
        st.button(L["adv_forget"], key="adv_forget", on_click=_forget_logins, disabled=not logins.AVAILABLE)
        if msg := st.session_state.pop("_remember_msg", ""):
            (st.success if msg == "gone" else st.error)(L["adv_remember_msg"][msg])
    st.markdown("---")
    if st.button(L["btn_help"], width="stretch", key="k_help"):
        st.session_state["_show_help"] = True
    st.markdown("---")
    leave = st.button(L["btn_exit"], help=L["exit_help"], width="stretch", key="k_exit")
    if leave and _loading():                     # ask first: the window is opened below
        st.session_state["_ask_exit"], leave = True, False
    if leave or st.session_state.pop("_exit_sure", False):
        st.warning(L["shutting"])
        for run in st.session_state.get("_cy_load", {}).get("runs", {}).values():
            run["proc"].kill()  # no download goes on unseen
        for job in st.session_state.get("_cm_jobs", {}).values():
            _job_stop(job)
        # Last: when the tab is closed, Streamlit ends this script at its next use of st, session_state
        # too. With anything of st after this line, os._exit is not reached and the program goes on.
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


# ─── Exit while a download is running ─────────────────────────────────────────
def _exit_answer(sure):
    st.session_state.update(_ask_exit=False, _exit_sure=sure)


@st.dialog(" ", on_dismiss=lambda: _exit_answer(False))
def _exit_dialog():
    st.markdown(L["exit_sure"])
    st.caption(L["exit_sure_help"])
    c1, c2 = st.columns(2)
    yes = c1.button(L["exit_yes"], type="primary", key="exit_yes", on_click=_exit_answer, args=(True,), width="stretch")
    no = c2.button(L["exit_no"], key="exit_no", on_click=_exit_answer, args=(False,), width="stretch")
    if yes or no:
        st.rerun()


# The window stays when one of several downloads ends; when the last one ends, there is nothing more to ask
if st.session_state.get("_ask_exit"):
    if _loading():
        _exit_dialog()
    else:
        st.session_state["_ask_exit"] = False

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
        gs_gap = c2.number_input(L["gs_gap"], min_value=1, max_value=1440, value=90, step=5, key="gs_gap",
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
                end = 180.0 if k in ("box_w", "box_e") else 90.0      # the fields take nothing beyond
                st.session_state[k] = max(-end, min(end, float(v)))
            st.session_state["_box_of"] = box_of
        st.markdown(L["box"])
        cw, ce, cs, cn = st.columns(4)
        W = cw.number_input(L["west"], key="box_w", **LON)
        E = ce.number_input(L["east"], key="box_e", **LON)
        S = cs.number_input(L["south"], key="box_s", **LAT)
        N = cn.number_input(L["north"], key="box_n", **LAT)

        go = st.session_state.pop("_map_go", False)      # sent here by "Show the map", "Previous", "Next"
        if go and not chans:                             # damaged file: no old map under its message
            for k in ("_map", "_depth"):
                if k in st.session_state:
                    plt.close(st.session_state.pop(k)[0])
            for k in ("_map_png", "_depth_png"):
                st.session_state.pop(k, None)
        draw = st.button(L["draw"], type="primary", key="map_draw", disabled=not chans)
        group = [n for n in st.session_state.get("_map_group", []) if n in ncs]
        if nc in group and len(group) > 1:               # several files of one download
            i = group.index(nc)
            c1, c2, c3 = st.columns([1, 1, 2], vertical_alignment="center")
            c1.button(L["map_prev"], key="map_prev", on_click=_show_map, args=(group, i - 1),
                      disabled=i == 0, width="stretch")
            c2.button(L["map_next"], key="map_next", on_click=_show_map, args=(group, i + 1),
                      disabled=i == len(group) - 1, width="stretch")
            c3.markdown(L["map_group"](i + 1, len(group)))
        if draw or (go and chans):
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


def _leave_short(back):
    """Out of the short form of the Download tab: back to the cyclone, or to all the settings."""
    st.session_state["_get_short"] = False
    if back:
        st.session_state["_tab_idx"] = _tab_labels.index(L["tab_cyclone"])


with tab_get:
    kept = st.session_state.get("_get_found")
    # short form: one pass sent from the Cyclone tab, only what matters for it
    short = bool(st.session_state.get("_get_short") and kept
                 and kept[1] is st.session_state.get("_get_from_cyclone"))
    if short:
        for k in ("get_inst", "get_d0", "get_d1", "get_form", "get_lon", "get_lat", "get_r", "get_cover",
                  "get_user", "get_keyfile"):      # fields that are not shown lose their value otherwise
            if k in st.session_state:
                st.session_state[k] = st.session_state[k]
        inst_key, d0, d1 = (st.session_state[k] for k in ("get_inst", "get_d0", "get_d1"))
        inst, cover = amsr3_get.INSTRUMENTS[inst_key], st.session_state["get_cover"]
        lon, lat, r = (st.session_state[k] for k in ("get_lon", "get_lat", "get_r"))
        area = amsr3_get.Area(circle=(lon, lat, r))
        st.info(L["get_short"](inst_key, f"{kept[1][0]['t']:%d.%m.%Y %H:%M}", lat, lon, r))
        c1, c2, _ = st.columns([1, 1, 2])
        c1.button(L["get_back"], key="get_back", on_click=_leave_short, args=(True,), width="stretch")
        c2.button(L["get_all"], key="get_all_settings", on_click=_leave_short, args=(False,), width="stretch")
    else:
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
    user, keyfile = st.session_state["get_user"], st.session_state["get_keyfile"]
    # hidden in the short form if they are the saved ones and the last try did not fail
    if not (short and user and keyfile and (user, keyfile) == load_login()
            and st.session_state.get("_msg_get", ("",))[0] != "stop"):
        cu, ck = st.columns(2)
        user = cu.text_input(L["get_user"], max_chars=64, key="get_user")
        keyfile = ck.text_input(L["get_key"], max_chars=260, help=L["get_key_help"], key="get_keyfile")
        keyfile = keyfile.strip().strip('"')  # Windows "Copy as path" adds quotes
    out_dir = inst["out"]
    if not short:
        st.caption(L["get_out"](out_dir))

    if d1 < d0:
        st.error(L["get_bad_dates"])
    ok = area is not None and d1 >= d0
    search_id = (inst_key, d0, d1, area.text() if area else "")
    _get_finished(search_id)
    if st.session_state.get("_get_id") != search_id:  # other settings: the old message is out of date
        st.session_state["_get_id"] = search_id
        st.session_state.pop("_msg_get", None)

    if not short and st.button(L["get_search"], disabled=not ok, key="get_search_btn"):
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
        sent = bool(passes) and passes is st.session_state.get("_get_from_cyclone")   # the one pass chosen there
        if sent and not short:
            st.info(L["get_from_cy"](inst_key, passes[0]["t"].strftime("%d.%m.%Y %H:%M")))
        if not passes:
            st.info(L["get_none"])
        else:
            chosen = passes                      # short form: the one pass, without the list
            if not short:
                st.markdown(L["get_found"](len(passes)))
                st.caption(L["get_maps"] if maps else L["get_no_maps"])
                up, down = ((L["asc"], L["desc"]) if inst_key == "GMI"   # GMI passes at any hour
                            else (L["pass_day"], L["pass_night"]))
                cols = L["get_cols"]
                buttons = st.container()             # filled below, when the ticks are known
                table = st.data_editor(pd.DataFrame({
                    "tick": _first_ticks("get", len(passes), sent),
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
                    key=f"get_ticks_{st.session_state['_get_n']}")   # new search: a new list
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
                st.caption(L["get_need_short" if short else "get_need"])
            if st.button(L["get_go"], type="primary", key="get_go_btn",
                         disabled=not ready or "_get_job" in st.session_state):
                st.session_state.pop("_msg_get", None)
                _get_start(user, keyfile, area, chans, cover, chosen, inst, out_dir)
                st.rerun()                       # the button is now off, the progress is shown
    if "_get_job" in st.session_state:
        _get_progress()
    _show_kept("get")

# ─── Cyclone ──────────────────────────────────────────────────────────────────


def _load_one(script, args):
    """Start a download program of its own: the page stays free, and "Cancel" can stop it."""
    proc = subprocess.Popen(
        [sys.executable, "-u", os.path.join(HERE, script), *args], cwd=HERE,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    lines = []

    def read():
        for line in proc.stdout:                 # a progress bar sends its line again and again
            if line.strip():
                if lines and "%|" in line and "%|" in lines[-1]:
                    lines.pop()
                lines.append(line.rstrip())

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    return {"proc": proc, "reader": reader, "lines": lines}


def _load_start(at, commands):
    """Start the downloads for this place and time together. commands: {source: (script, arguments)}."""
    if "_cy_load" in st.session_state:           # one at a time; also a second click
        return
    runs, ended = {}, {}
    for source, command in commands.items():
        try:
            runs[source] = _load_one(*command)
        except OSError as e:
            ended[source] = "other", f"{type(e).__name__}: {e}"
    st.session_state["_cy_ended"] = ended
    if runs:
        st.session_state["_cy_load"] = {"at": at, "began": time.time(), "runs": runs}


def _load_cancel():
    for run in st.session_state.get("_cy_load", {}).get("runs", {}).values():
        if run["proc"].poll() is None:           # a click that comes too late changes nothing
            run["proc"].kill()
            run["cancelled"] = True


def _load_why(known, text):
    """Kind of the failure, from what the download program printed. known: the kinds that have a text."""
    low = text.lower()
    for kind, signs in (("library", ("cdsapi is missing",)),
                        ("key", ("configuration file", "401 client", "authentication failed")),
                        ("big", ("not downloaded: larger than",)),
                        ("late", ("none of the data you have requested is available",
                                  "file(s) not found")),
                        ("licence", ("licences not accepted", "licence not accepted")),
                        ("net", ("could not connect", "connection", "timed out", "getaddrinfo",
                                 "max retries", "did not arrive"))):
        if any(s in low for s in signs) and kind in known:
            return kind
    return "other"


def _load_finished():
    """Remember how the downloads that have ended went. Returns their sources and the place and time."""
    load = st.session_state.get("_cy_load")
    if not load:
        return [], None
    over = [s for s, run in load["runs"].items() if run["proc"].poll() is not None]
    for source in over:
        run = load["runs"].pop(source)
        run["reader"].join(5)                    # the last lines
        text = "\n".join(run["lines"])
        st.session_state["_cy_ended"][source] = (
            ("cancelled", "") if run.get("cancelled")
            else (_load_why(L["cy_load_why"][source], text), text) if run["proc"].returncode else ("done", ""))
    if not load["runs"]:
        del st.session_state["_cy_load"]
    return over, load["at"]


def _load_stage(source, lines):
    text = "\n".join(lines)
    if source == "jma":                          # one line for each file that is dealt with
        todo = re.search(r"To download: (\d+) files", text)
        done = text.count("Written: ") + text.count("NOT FOUND")
        return L["cy_jma_stage"](min(done + 1, int(todo[1])), int(todo[1])) if todo else L["cy_jma_start"]
    return L["cy_era5_stage"][
        "load" if "Real size:" in text else "prepare" if "updated to running" in text
        else "queue" if "updated to accepted" in text else "start"]


@st.fragment(run_every=1)
def _load_progress():
    """What the downloads are doing now; only this part of the page is drawn again every second."""
    load = st.session_state.get("_cy_load")
    if not load:
        return
    if any(run["proc"].poll() is not None for run in load["runs"].values()):
        st.rerun()                               # the whole page: shows the result
    with st.container(border=True):
        for source, run in load["runs"].items():
            st.markdown(_load_stage(source, list(run["lines"])))
        gone = int(time.time() - load["began"])
        st.caption(L["cy_load_time"](f"{gone // 60}:{gone % 60:02d}"))
        st.button(L["cy_cancel"], key="cy_load_cancel", on_click=_load_cancel)
        with st.expander(L["get_details"], expanded=False, key="cy_load_log"):
            for run in load["runs"].values():
                st.code("\n".join(run["lines"][-15:]) or "…", language=None)


def _load_result():
    """How the last downloads ended; stays until the next one or the next "Follow"."""
    ended = st.session_state.get("_cy_ended", {})
    done = [s for s, (kind, _) in ended.items() if kind == "done"]
    if done:
        st.success(" ".join(L["cy_load_done"][s] for s in done))
    if any(kind == "cancelled" for kind, _ in ended.values()):
        st.info(L["cy_load_cancelled"])
    for source, (kind, detail) in ended.items():
        if kind not in ("done", "cancelled"):
            (st.error if source == "era5" else st.warning)(L["cy_load_why"][source][kind])
            with st.expander(L["get_details"], expanded=False, key=f"cy_why_{source}"):
                st.code(detail, language=None)


# Downloads for the picture: one for each button, side by side, each with its own progress and "Cancel".
def _job_start(source, t, commands):
    """Run the commands [(script, arguments)] one after the other for the picture of the pass at t."""
    jobs = st.session_state.setdefault("_cm_jobs", {})
    if source in jobs:                           # a second click
        return
    st.session_state.setdefault("_cm_ended", {}).pop(source, None)
    job = jobs[source] = {"t": t, "began": time.time(), "count": len(commands), "n": 0, "proc": None,
                          "reader": None, "lines": [], "log": [], "cancelled": False, "failed": False}

    def work():
        for n, command in enumerate(commands, 1):
            if job["cancelled"]:
                return
            try:
                run = _load_one(*command)
            except OSError as e:
                job["log"].append(f"{type(e).__name__}: {e}")
                job["failed"] = True
                return
            job.update(reader=run["reader"], lines=run["lines"], n=n)
            job["proc"] = run["proc"]            # last: _job_stop looks at it first
            if job["cancelled"]:                 # "Cancel" came while the program was starting
                run["proc"].kill()
            code = run["proc"].wait()
            run["reader"].join(5)                # the last lines
            job["log"] += run["lines"]
            job["lines"] = []
            if code:
                job["failed"] = True
                return

    job["thread"] = threading.Thread(target=work, daemon=True)
    job["thread"].start()


def _job_stage(source, job):
    lines = list(job["lines"])
    if source == "small":
        part = L["cm_job_part"](job["n"], job["count"]) if job["n"] and job["count"] > 1 else ""
        return _load_stage("era5", lines) + part
    todo = re.search(r"To download: (\d+) files", "\n".join(lines))
    done = sum(line.startswith("Written: ") for line in lines)
    return L["cm_job_stage"](source, min(done + 1, int(todo[1])) if todo else 0, int(todo[1]) if todo else 0)


@st.fragment(run_every=1)
def _job_progress(source):
    """What this download is doing now; only this box is drawn again every second."""
    job = st.session_state.get("_cm_jobs", {}).get(source)
    if not job:
        return
    if not job["thread"].is_alive():
        st.rerun()                               # the whole page: shows the result
    with st.container(border=True):
        off = job["cancelled"]                   # only while a Meteosat order has no number yet
        st.markdown(f"**{L['get_stopping']}**" if off else _job_stage(source, job))
        gone = int(time.time() - job["began"])
        st.caption(L["cm_job_time"](cyclone.utc(round(job["t"] / 60) * 60), f"{gone // 60}:{gone % 60:02d}"))
        st.button(L["cy_cancel"], key=f"cm_cancel_{source}", on_click=_job_stop, args=(job,), disabled=off)
        with st.expander(L["get_details"], expanded=False, key=f"cm_log_{source}"):
            st.code("\n".join((job["log"] + job["lines"])[-15:]) or "…", language=None)


def _jobs_finished():
    """Remember how the downloads that have ended went. Returns the times of the passes with new files."""
    jobs, fresh = st.session_state.get("_cm_jobs", {}), set()
    for source in [s for s, job in jobs.items() if not job["thread"].is_alive()]:
        job = jobs.pop(source)
        text = "\n".join(job["log"])
        kind = ("cancelled" if job["cancelled"] and (job["failed"] or job["n"] < job["count"])
                else _load_why(L["cm_job_why"][source], text) if job["failed"] else "done")
        st.session_state.setdefault("_cm_ended", {})[source] = kind, text, job["t"]
        if kind == "done" or "Written: " in text:
            fresh.add(job["t"])
    return fresh


def _job_result(source, t):
    """How the last download for this pass ended; stays until the next one or the next picture."""
    kind, text, at = st.session_state.get("_cm_ended", {}).get(source, ("", "", None))
    if at != t:
        return
    if kind == "done":
        st.success(L["cm_job_done"][source])
    elif kind == "cancelled":
        st.info(L["cy_load_cancelled"])
    else:
        st.warning(L["cm_job_why"][source][kind])
        with st.expander(L["get_details"], expanded=False, key=f"cm_why_{source}"):
            st.code(text, language=None)


def _job_button(source, mb, t, commands):
    st.button(L["cm_job_load"](source, mb), key=f"cm_load_{source}", on_click=_job_start,
              args=(source, t, commands))


def _need_pressure(lat, lon, when):
    """What to download when there is no pressure for this place and hour: size, button and commands."""
    west, east = lon - 30, lon + 30
    if west < -180:                    # across the 180 meridian: E above 180, as era5_get.py needs
        west, east = west + 360, east + 360
    south, north = max(lat - 20, -90), min(lat + 20, 90)
    first, last = when.date() - dt.timedelta(days=1), when.date() + dt.timedelta(days=1)
    jma = ["--start", str(first), "--end", str(last)]
    jma_mb = len(jra3q_get.missing(jra3q_get.times(first, last))) * jra3q_get.FILE_MB
    if first.month != when.month:       # an order holds days of one calendar month
        first = when.date()
    if last.month != when.month:
        last = when.date()
    mb = era5_get.estimate_mb(era5_get.make_request([west, east, south, north], first, last))
    st.warning(L["cy_need"](mb, jma_mb))
    era5 = ["--box", *(f"{v:g}" for v in (west, east, south, north)),
            "--start", str(first), "--end", str(last)]
    commands = {"era5": ("era5_get.py", era5), "jma": ("jra3q_get.py", jma)}
    busy = "_cy_load" in st.session_state        # for another place
    st.button(L["cy_load"], type="primary", key="cy_load_btn", on_click=_load_start,
              args=((lat, lon, when), commands), disabled=busy, help=L["cy_load_busy"] if busy else None)
    with st.expander(L["cy_by_hand"], expanded=False):
        st.caption(L["cy_by_hand_help"])
        st.code("\n".join(f"{PYTHON} {script} {' '.join(args)}" for script, args in commands.values()),
                language=None)


def _find_first(cy):
    """While there is no ERA5 path: a first path from the JMA files in the folder, if they are there."""
    cy.pop("first", None)
    names = [os.path.join(HERE, n) for n in files("anl_surf125.*", "jra3q")]
    try:
        cy["first"] = {"path": cyclone.first_path(names, *cy["at"])}
    except cyclone.NoPath as e:
        if e.kind == "no_centre":
            cy["first"] = {"stop": e.kind}
    except ImportError:
        cy["first"] = {"stop": "library"}


def _show_first(first):
    st.markdown(f"#### {L['cy_first']}")
    if first.get("stop") == "library":
        st.info(L["cm_library"])
        st.code(f"{PYTHON} -m pip install eccodes", language=None)
    elif first.get("stop"):
        st.info(L["cy_first_none"](cyclone.START_KM))
    else:
        rows, start = first["path"]["rows"], first["path"]["start"]
        st.info(L["cy_first_help"])
        st.markdown(L["cy_first_found"](len(rows), f"{cyclone.utc(rows[start]['t']):%d.%m.%Y %H:%M}",
                                        first["path"]["km"]))
        _show_path(first, "cy_6hourly", L["cy_first_note"])


def _show_path(cy, dots, note, save=False):
    """Begin and end, map and table of the path cy["path"]. save: with a button under the map to save it."""
    path, rows = cy["path"], cy["path"]["rows"]
    st.markdown("\n".join(f"- {L[side](cyclone.utc(r['t']).strftime('%d.%m.%Y %H:%M'), L['cy_why'][why])}"
                          for side, r, why in (("cy_begin", rows[0], path["begin"]),
                                               ("cy_end", rows[-1], path["end"]))))
    if path["bad"]:
        st.warning(L["cy_bad"](", ".join(os.path.basename(n) for n in path["bad"])))
    if cy.get("lang") != _L:        # drawn once per language
        cy["path_fig"] = cyclone.draw_path(path, L, dots)
        cy["png"], cy["lang"] = amsr3_map.png_bytes(cy["path_fig"], dpi=130), _L
    c1, c2 = st.columns([3, 2])
    c1.image(cy["png"], width="stretch")
    if save and c1.button(L["save"], key="cy_path_save"):
        first, last = cyclone.utc(rows[0]["t"]), cyclone.utc(rows[-1]["t"])
        try:
            used = amsr3_map.save_png(cy["path_fig"], paths.new(
                f"cyclone_{first:%Y%m%d%H}_{last:%Y%m%d%H}_path.png", "maps"))
            c1.success(L["saved"](os.path.relpath(used, HERE)))
        except OSError as e:
            _show_stop("write", f"{type(e).__name__}: {e}")
    cols = L["cy_cols"]
    c2.dataframe(pd.DataFrame({
        cols["time"]: [f"{cyclone.utc(r['t']):%Y-%m-%d %H:%M}" for r in rows],
        cols["lat"]: [f"{r['lat']:.2f}" for r in rows],
        cols["lon"]: [f"{(r['lon'] + 180) % 360 - 180:.2f}" for r in rows],
        cols["hpa"]: [f"{r['hpa']:.1f}" for r in rows],
        cols["near"]: [L["cy_near"](*r["near"][:2]) if r["near"] else ""
                       for r in rows]}), hide_index=True, width="stretch",
        height=min(640, 38 + 35 * len(rows)))
    st.caption(note)
    far = cyclone.long_steps(rows)
    if far:
        st.warning(L["cy_long"](cyclone.LONG_STEP) + "\n\n" + "\n".join(
            "- " + L["cy_long_step"](*(cyclone.utc(t).strftime("%d.%m.%Y %H:%M") for t in (a, b)), km)
            for a, b, km in far))


def _pressure_graph(cy):
    """Graph of the pressure in the centre against time, with the largest fall in 24 hours and its own button to save it."""
    path, rows = cy["path"], cy["path"]["rows"]
    st.markdown(f"#### {L['cg_head']}")
    names = tuple(os.path.join(HERE, n) for n in files("anl_surf125.*", "jra3q"))
    if cy.get("jma_names") != names:             # read again only when JMA files have come or gone
        cy["jma_names"], cy["jma_library"] = names, True
        try:
            cy["jma"] = cyclone.jma_points(rows, names)
        except ImportError:
            cy["jma"], cy["jma_library"] = [], False
        cy.pop("graph_lang", None)
    if cy.get("graph_lang") != _L:               # drawn again only in another language
        cy["graph_fig"] = cyclone.draw_pressure(path, cy["jma"], L)
        cy["graph_png"], cy["graph_lang"] = amsr3_map.png_bytes(cy["graph_fig"], dpi=130), _L
    st.columns([4, 1])[0].image(cy["graph_png"], width="stretch")
    fall = cyclone.largest_fall(rows)
    if fall is None:
        st.info(L["cg_short"])
    elif fall["hpa"] <= 0:
        st.info(L["cg_no_fall"])
    else:
        a, b = (cyclone.utc(fall[k]["t"]).strftime("%d.%m.%Y %H:%M") for k in ("a", "b"))
        if fall["limit"] is None:
            st.markdown(L["cg_low_lat"](fall["hpa"], a, b, cyclone.LOW_LAT))
        else:
            st.markdown(L["cg_result"](fall["hpa"], a, b, fall["limit"], fall["lat"], fall["ratio"]))
    st.caption(L["cg_note"])
    if not cy["jma"]:
        st.caption(L["cg_no_jma"] if cy["jma_library"] else L["cg_library"])
    if st.button(L["save"], key="cg_save"):
        first, last = cyclone.utc(rows[0]["t"]), cyclone.utc(rows[-1]["t"])
        try:
            used = amsr3_map.save_png(cy["graph_fig"], paths.new(
                f"cyclone_{first:%Y%m%d%H}_{last:%Y%m%d%H}_pressure.png", "maps"))
            st.success(L["cg_saved"](os.path.relpath(used, HERE)))
        except OSError as e:
            _show_stop("write", f"{type(e).__name__}: {e}")


def _transport_map(cy):
    """Wide map of the water vapour transport for one hour of the ERA5 files, with its own button to save it.
    Nothing is shown if no file has the transport near this path."""
    path = cy["path"]
    names = tuple(os.path.join(HERE, n) for n in files("era5_*.nc", "era5"))
    if cy.get("ct_names") != names:              # read again only when files have come or gone
        cy["ct_names"] = names
        cy.pop("ct_shown", None)
        cy.pop("ct_stop", None)
        try:
            cy["ct_hours"] = cyclone_map.transport_hours(path, names)
        except cyclone_map.BROKEN as e:
            cy["ct_hours"], cy["ct_stop"] = [], f"{type(e).__name__}: {e}"
    if "ct_stop" in cy:
        st.warning(L["ct_bad"])
        with st.expander(L["get_details"], expanded=False, key="ct_why"):
            st.code(cy["ct_stop"], language=None)
    hours = cy["ct_hours"]
    if not hours:
        return
    st.markdown(f"#### {L['ct_head']}")
    start = path["rows"][path["start"]]["t"]
    t = st.columns([1, 3])[0].selectbox(
        L["ct_hour"], hours, index=min(range(len(hours)), key=lambda i: abs(hours[i] - start)),
        key=f"ct_hour_{path['rows'][0]['t']}", format_func=lambda s: f"{cyclone.utc(s):%d.%m.%Y %H:%M}")
    if cy.get("ct_shown") != (t, _L):            # drawn again only after a change
        cy.pop("ct_shown", None)
        try:
            with st.spinner(L["cm_drawing"]):
                cy["ct_fig"] = cyclone_map.draw_transport(cyclone_map.read_transport(path, t, names), L)
                cy["ct_png"], cy["ct_shown"] = amsr3_map.png_bytes(cy["ct_fig"], dpi=130), (t, _L)
        except (cyclone_map.Missing, *cyclone_map.BROKEN) as e:
            st.warning(L["ct_bad"])
            with st.expander(L["get_details"], expanded=False, key="ct_why_hour"):
                st.code(f"{type(e).__name__}: {e}", language=None)
            return
    st.image(cy["ct_png"], width="stretch")
    st.caption(L["ct_note"])
    if st.button(L["save"], key="ct_save"):
        try:
            used = amsr3_map.save_png(cy["ct_fig"], paths.new(
                f"cyclone_{cyclone.utc(t):%Y%m%d_%H%M}_transport.png", "maps"))
            st.success(L["saved"](os.path.relpath(used, HERE)))
        except OSError as e:
            _show_stop("write", f"{type(e).__name__}: {e}")


def _follow(lat, lon, when):
    """Follow the centre from this place and time; the result stays for the next redraws."""
    st.session_state.pop("_cyclone", None)
    try:
        with st.spinner(L["cy_running"]):
            path = cyclone.follow([os.path.join(HERE, n) for n in files("era5_*.nc", "era5")],
                                  lat, lon, when)
        st.session_state["_cyclone"] = {"path": path, "given": (lat, lon, when)}
    except cyclone.NoPath as e:
        cy = st.session_state["_cyclone"] = {"stop": e.kind, "at": (lat, lon, when)}
        if e.kind == "no_data":
            _find_first(cy)
    except (OSError, KeyError, ValueError) as e:     # damaged or unexpected file
        st.session_state["_cyclone"] = {"stop": "file", "detail": f"{type(e).__name__}: {e}"}


def _layer_missing(name, kind, detail, t):
    """Why a layer is not in the picture, and how to get its data. A button downloads only when pressed."""
    if kind in ("bad", "avhrr_bad"):
        st.warning(L["cm_avhrr_bad"] if kind == "avhrr_bad" else L["cm_bad"](L["cm_layers"][name]))
        with st.expander(L["get_details"], expanded=False):
            st.code(detail, language=None)
    elif kind in ("unseen", "library"):
        st.info(L[f"cm_{kind}"])
        if kind == "library":
            st.code(f"{PYTHON} -m pip install eccodes", language=None)
    elif kind in ("meteosat", "meteosat_bad"):   # clouds where Himawari-9 does not see
        if kind == "meteosat_bad":               # the file is there, but damaged: it can be downloaded again
            detail, text = detail
            _layer_missing(name, "bad", text, t)
        else:
            st.info(L["cm_no_meteosat"])
        command = ["--time", f"{cyclone.utc(round(t / 60) * 60):%Y-%m-%d %H:%M}", "--box", *map(str, detail)]
        if logins.use("eumetsat"):
            _job_button("meteosat", 1.5, t, [("meteosat_get.py", [*command, "--yes"])])
        else:                                    # the key and the secret can only be typed in a window of their own
            st.markdown(L["cm_meteosat_key"])
            st.code(f'cd {HERE}\n{PYTHON} meteosat_get.py --time "{command[1]}" {" ".join(command[2:])}', language=None)
    elif name == "clouds":                       # no image, or some strips are missing
        start, strips = detail
        st.info(L["cm_no_clouds"](kind == "part", 2 * len(strips)))
        _job_button("clouds", 2 * len(strips), t, [("himawari_get.py", [
            "--time", f"{cyclone.utc(start):%Y-%m-%d %H:%M}", "--strips", *map(str, strips)])])
    elif name == "jma":
        when = cyclone.utc(detail)
        st.info(L["cm_no_jma"])
        _job_button("jma", jra3q_get.FILE_MB, t, [("jra3q_get.py", [
            "--start", f"{when:%Y-%m-%d}", "--hours", str(when.hour)])])
    else:
        st.info(L[f"cm_no_{name}"])


def _small_missing(pic):
    """Which small maps have no data, and the button that downloads them."""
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
    if not need or "small" in st.session_state.get("_cm_jobs", {}):      # nothing, or on its way
        return
    box, mb, commands = cyclone_map.area(pic["centre"]), 0, []
    for (rain, *_), order in need.items():
        first, last = min(order["hours"]).date(), max(order["hours"]).date()
        hours = range(24) if rain else sorted({h.hour for h in order["hours"]})
        mb += era5_get.estimate_mb(era5_get.make_request(box, first, last, order["names"], hours))
        commands.append(("era5_get.py", ["--vars", *order["names"],
                                         *([] if rain else ["--hours", *map(str, hours)]),
                                         "--box", *map(str, box), "--start", str(first), "--end", str(last)]))
    maps = [L["cm_maps"][n] for n in cyclone_map.SMALL if any(n in o["maps"] for o in need.values())]
    st.info(L["cm_no_small"](maps, mb))
    _job_button("small", mb, pic["t"], commands)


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
    if "small" in st.session_state.get("_cm_jobs", {}):
        _job_progress("small")
    _job_result("small", small["t"])
    _small_missing(small)


def _wind_map(pic, p):
    """The map of ASCAT wind speed under the main picture, if there is wind, with its own button to save it."""
    if "wind" not in pic["data"]["layers"]:
        return
    st.markdown(f"#### {L['cm_speed']}")
    if pic.get("wind_lang") != _L:               # drawn again only in another language
        pic["wind_fig"] = cyclone_map.draw_wind(pic["data"], L)
        pic["wind_png"], pic["wind_lang"] = amsr3_map.png_bytes(pic["wind_fig"], dpi=130), _L
    st.columns([4, 1])[0].image(pic["wind_png"], width="stretch")
    st.caption(L["cm_speed_note"])
    if st.button(L["save"], key="cm_save_wind"):
        try:
            used = amsr3_map.save_png(pic["wind_fig"], paths.new(f"cyclone_{p['t']:%Y%m%d_%H%M}_wind.png", "maps"))
            st.success(L["saved"](os.path.relpath(used, HERE)))
        except OSError as e:
            _show_stop("write", f"{type(e).__name__}: {e}")


def _read_picture(cy, t):
    """Read the files for the picture and the small maps at the time t."""
    with st.spinner(L["cm_drawing"]):
        names = {k: [os.path.join(HERE, n) for n in files(pattern, folder)] for k, pattern, folder in (
            ("clouds", "HS_H09_*_B13_*.DAT.bz2", "himawari"), ("era5", "era5_*.nc", "era5"),
            ("jma", "anl_surf*.*", "jra3q"), ("wind", "ascat_*.nc", "ascat"))}
        names["clouds"] += [os.path.join(HERE, n) for n in files("MSG*_IR_108_*.nat", "meteosat")
                            + files("Metop-*_IR_108_*.nc", "avhrr")]
        cy["pic"] = {"data": cyclone_map.read(cy["path"], t, names),
                     "small": cyclone_map.read_small(cy["path"], t, names["era5"])}


def _on_colours():
    save_setting("cloud_colours", st.session_state["cm_colours"])


def _cyclone_picture(cy, p):
    """The main picture for the pass p: a button, a tick box for each layer, the map; then wind speed and the small maps."""
    st.markdown("---")
    st.markdown(f"#### {L['cm_head']}")
    st.caption(L["cm_help"])
    t = p["t"].timestamp()
    fresh = _jobs_finished()
    if st.button(L["cm_draw"], type="primary", key="cm_draw"):
        st.session_state.pop("_cm_ended", None)
        _read_picture(cy, t)
    elif t in fresh and cy.get("pic", {}).get("data", {}).get("t") == t:     # new files for this picture
        _read_picture(cy, t)
    pic, jobs = cy.get("pic"), st.session_state.get("_cm_jobs", {})
    if not pic or pic["data"]["t"] != t:         # nothing drawn yet for this pass
        for source in list(jobs):                # downloads for another pass
            _job_progress(source)
        return
    show = []
    for box, name in zip(st.columns(len(cyclone_map.LAYERS)), cyclone_map.LAYERS):
        there = name in pic["data"]["layers"]
        if not there:
            box.checkbox(L["cm_layers"][name], False, key=f"cm_off_{name}", disabled=True)
        elif box.checkbox(L["cm_layers"][name], True, key=f"cm_on_{name}"):
            show.append(name)
    names = list(cyclone_map.CLOUD_COLOURS)
    if st.session_state.get("cm_colours") not in names:      # first time, or another tab was open: the last choice
        kept = logins.settings().get("cloud_colours")
        st.session_state["cm_colours"] = kept if kept in names else names[0]
    colours = st.session_state["cm_colours"]
    if "clouds" in show:
        colours = st.columns([1, 2])[0].selectbox(L["cm_colours"], names, key="cm_colours", on_change=_on_colours,
                                                  format_func=lambda k: L["cm_colour_names"][k])
    if pic.get("shown") != (show, _L, colours):  # drawn again only after a change
        pic["fig"] = cyclone_map.draw(pic["data"], show, L, colours)
        pic["png"], pic["shown"] = amsr3_map.png_bytes(pic["fig"], dpi=130), (show, _L, colours)
    st.columns([4, 1])[0].image(pic["png"], width="stretch")
    st.caption(L["cm_note"])
    if st.button(L["save"], key="cm_save"):
        try:
            used = amsr3_map.save_png(pic["fig"], paths.new(f"cyclone_{p['t']:%Y%m%d_%H%M}.png", "maps"))
            st.success(L["saved"](os.path.relpath(used, HERE)))
        except OSError as e:
            _show_stop("write", f"{type(e).__name__}: {e}")
    for source in ("clouds", "meteosat", "jma"):
        if source in jobs:
            _job_progress(source)
        _job_result(source, t)
    for name, kind, detail in pic["data"]["missing"]:
        if name not in jobs and kind.removesuffix("_bad") not in jobs:     # otherwise on its way
            _layer_missing(name, kind, detail, t)
    _wind_map(pic, p)
    _small_maps(pic, p)


def _download_radius(p):
    """Radius (km) of the circle for the Download tab: cyclone.AROUND_KM, or less so that it
    does not cross the 180 meridian, which that tab cannot do."""
    room = (180 - abs(p["lon"]) - 2 * amsr3_get.MARGIN) * amsr3_get.KM * math.cos(math.radians(p["lat"]))
    r = float(min(cyclone.AROUND_KM, room // 10 * 10))
    if abs(p["lat"]) > 85:                       # no circle is possible there
        return 0.0
    while r >= 100 and not amsr3_get.Area(circle=(p["lon"], p["lat"], r)).one_box():
        r -= 10
    return r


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
        "_get_short": True,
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


@st.cache_data(show_spinner=False, max_entries=2)
def _saved_cyclones(state):
    """The list, read again only when a file has come or gone. state: names, times and sizes."""
    return cyclone.saved_cyclones()


def _archive_state():
    state = []
    for name in cyclone.archive_files():
        with contextlib.suppress(OSError):
            s = os.stat(name)
            state.append((name, s.st_mtime_ns, s.st_size))
    return tuple(state)


def _saved_label(e):
    first, last, low = e["rows"][0], e["rows"][-1], e["low"]
    return L["ca_line"](e["name"], cyclone.utc(first["t"]), cyclone.utc(last["t"]), low["hpa"], low["lat"], low["lon"])


def _open_saved(e):
    """Show a saved cyclone: its accepted path; the saved passes follow by themselves."""
    path = cyclone.saved_path(e, [os.path.join(HERE, n) for n in files("era5_*.nc", "era5")])
    row = path["rows"][path["start"]]
    lat, lon, when = e["given"] or (row["lat"], row["lon"], cyclone.utc(row["t"]))
    if "_cy_load" not in st.session_state:
        st.session_state.pop("_cy_ended", None)
    st.session_state.pop("cy_pick", None)
    st.session_state.update({
        "_cyclone": {"path": path, "given": (lat, lon, when), "accepted": True, "opened": e},
        "cy_lat": round(float(lat), 2), "cy_lon": round((float(lon) + 180) % 360 - 180, 2),
        "cy_day": when.date(), "cy_time": when.time()})


def _accept(cy):
    """Accept the path and put the cyclone on the list of saved cyclones."""
    cy["accepted"] = True
    try:
        cyclone.save_cyclone(cy["path"], st.session_state.get("cy_name", "").strip(), cy["given"])
    except OSError as e:                 # the work can go on all the same
        cy["unsaved_cyclone"] = f"{type(e).__name__}: {e}"


@st.dialog(" ")
def _remove_dialog(e):
    st.markdown(L["ca_sure"])
    st.markdown(_saved_label(e))
    st.caption(L["ca_sure_help"])
    c1, c2 = st.columns(2)
    if c1.button(L["ca_remove"], type="primary", key="ca_yes", width="stretch"):
        try:
            cyclone.remove_cyclone(e)
        except OSError as err:
            _show_stop("write", f"{type(err).__name__}: {err}")
        else:
            st.rerun()
    if c2.button(L["ca_keep"], key="ca_no", width="stretch"):
        st.rerun()


def _saved_list():
    """The saved cyclones in order of time, each with "Open" and "Remove from the list"."""
    saved = _saved_cyclones(_archive_state())
    if not saved:
        return
    with st.expander(L["ca_title"](len(saved)), expanded="_cyclone" not in st.session_state):
        for i, e in enumerate(saved):
            c1, c2, c3 = st.columns([5, 1.3, 2], vertical_alignment="center")
            c1.markdown(_saved_label(e))
            c2.button(L["ca_open"], key=f"ca_open_{i}", on_click=_open_saved, args=(e,), width="stretch")
            if c3.button(L["ca_remove"], key=f"ca_remove_{i}", width="stretch"):
                _remove_dialog(e)


def _typed_time(path):
    """Day and time (UTC) typed by hand for the picture. Returns the time, or None while it is outside
    the hours of the path. A new path starts with the time that was given for "Follow"; after that
    the typed time is kept (_cy_at), also while the fields are not shown."""
    rows = path["rows"]
    span = rows[0]["t"], rows[-1]["t"]
    first, last = cyclone.utc(span[0]), cyclone.utc(span[1])
    kept = st.session_state.get("_cy_at")
    if not kept or kept[0] != span:              # a new path: the time that was given for "Follow"
        start = cyclone.utc(rows[path["start"]]["t"])
        kept = span, start.date(), start.time().replace(second=0, microsecond=0)
        st.session_state.pop("cy_at_day", None)
    if not {"cy_at_day", "cy_at_time"} <= set(st.session_state):     # new, or not shown for a while
        st.session_state.update({"cy_at_day": kept[1], "cy_at_time": kept[2]})
    c1, c2, _ = st.columns([1, 1, 2])
    day = c1.date_input(L["cy_day"], format="DD/MM/YYYY", min_value=first.date(), max_value=last.date(),
                        key="cy_at_day")
    clock = c2.time_input(L["cy_time"], step=600, key="cy_at_time")
    st.caption(L["cy_at_help"](first, last))
    st.session_state["_cy_at"] = span, day, clock
    when = dt.datetime.combine(day, clock, tzinfo=dt.timezone.utc)
    if not first <= when <= last:
        st.warning(L["cy_at_out"])
        return None
    return when


with tab_cyclone:
    _orders_left()
    _saved_list()
    st.caption(L["cy_help"])
    c1, c2, c3, c4 = st.columns(4)
    cy_lat = c1.number_input(L["cy_lat"], -90.0, 90.0, 56.0, step=0.5, format="%.2f", key="cy_lat")
    cy_lon = c2.number_input(L["cy_lon"], -180.0, 360.0, 170.5, step=0.5, format="%.2f", key="cy_lon")
    cy_day = c3.date_input(L["cy_day"], dt.date(2026, 11, 29), format="DD/MM/YYYY",
                           min_value=FIRST_DATA, max_value=today_utc(), key="cy_day")
    cy_time = c4.time_input(L["cy_time"], dt.time(14, 0), step=3600, key="cy_time")
    if st.button(L["cy_follow"], type="primary", key="cy_btn"):
        if "_cy_load" not in st.session_state:
            st.session_state.pop("_cy_ended", None)
        _follow(cy_lat, (cy_lon + 180) % 360 - 180, dt.datetime.combine(cy_day, cy_time))
    over, place = _load_finished()
    if over and st.session_state.get("_cyclone", {}).get("at") == place:    # still waited for
        if st.session_state["_cy_ended"].get("era5", ("",))[0] == "done":
            _follow(*place)
        elif "jma" in over and st.session_state["_cyclone"]["stop"] == "no_data":
            _find_first(st.session_state["_cyclone"])
    _load_result()
    if "_cy_load" in st.session_state:
        _load_progress()
    cy = st.session_state.get("_cyclone", {})
    if cy.get("stop") == "no_data":
        if st.session_state.get("_cy_load", {}).get("at") != cy["at"]:      # not on its way
            _need_pressure(*cy["at"])
        if "first" in cy:
            _show_first(cy["first"])
    elif cy.get("stop") == "no_centre":
        st.warning(L["cy_no_centre"](cyclone.START_KM))
    elif cy.get("stop"):
        st.error(L["cy_file"])
        with st.expander(L["get_details"], expanded=False):
            st.code(cy["detail"], language=None)
    elif cy:
        path = cy["path"]
        rows = path["rows"]
        st.markdown(L["ca_opened"](_saved_label(cy["opened"])) if "opened" in cy
                    else L["cy_found"](len(rows), path["km"]))
        if "opened" not in cy and path["km"] > cyclone.FAR_KM:
            st.warning(L["cy_far"](path["km"]))
        _show_path(cy, "cy_hourly", L["cy_note"], save=True)
        _pressure_graph(cy)
        if cy.get("accepted"):
            _transport_map(cy)

        # passes over the moving centre: only after the path is accepted
        st.markdown("---")
        if not cy.get("accepted"):
            st.caption(L["cy_accept_help"])
            st.text_input(L["ca_name"], key="cy_name", max_chars=60, placeholder=L["ca_name_hint"])
            st.button(L["cy_accept"], type="primary", key="cy_accept", on_click=_accept, args=(cy,))
        else:
            if "unsaved_cyclone" in cy:
                st.warning(L["ca_unsaved"])
                with st.expander(L["get_details"], expanded=False, key="ca_why"):
                    st.code(cy["unsaved_cyclone"], language=None)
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
            ticked = []                          # the ticked passes, for the picture and the download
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
                        key=f"cy_ticks_{st.session_state['_cy_n']}")   # new search: a new list
                    _tick_buttons(buttons, "cy", table["tick"])
                    st.caption(L["cy_ticked"](int(table["tick"].sum()), len(passes)))
                    ticked = [i for i, t in enumerate(table["tick"]) if t]
            # the picture: for a pass of the list, or for a time typed by hand (needs no list, so no catalogue)
            st.session_state.setdefault("cy_for", 0)
            by_hand = st.radio(L["cy_for"], [0, 1], format_func=lambda i: L["cy_for_opts"][i], horizontal=True,
                               key="cy_for")       # stored as integer, language-independent
            if by_hand:
                when = _typed_time(path)
                if when:
                    _cyclone_picture(cy, {"t": when})
            elif not ticked:
                st.info(L["cy_tick_one"] if cy.get("passes", [None])[0] else L["cy_for_none"])
            else:
                pick = st.selectbox(
                    L["cy_pick"], ticked, key="cy_pick",
                    format_func=lambda i: f"{data['time'][i]} UTC, {data['inst'][i]}, {data['pass'][i]}")
                _cyclone_picture(cy, passes[pick])
                st.markdown("---")
                r = _download_radius(passes[pick])
                st.button(L["cy_dl"](passes[pick]["inst"]), key="cy_dl", on_click=_to_download, args=(passes[pick],),
                          disabled=r < 100, help=L["cy_dl_help"])
                if r < cyclone.AROUND_KM:
                    st.caption(L["cy_dl_180"](r if r >= 100 else 0))
