"""Coincidence — Streamlit interface (English / Russian).

Run from the project folder:
    python -m streamlit run gui.py

This version only reads files already in the folder (no internet).
The only file it writes is a map PNG, on request, under a new name
(_2, _3 ... if the name exists); nothing is ever overwritten.
"""

import glob
import os
import re
import time

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

import amsr3_map
from locales import _T

st.set_page_config(
    page_title="Coincidence",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="expanded",
)

HERE = os.path.dirname(os.path.abspath(__file__))  # data and results are looked for here


def files(pattern):
    """Names (not paths) of the files in the folder matching pattern, sorted."""
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(HERE, pattern)))


def show_table(df, keep):
    """Table with translated column names and values (the CSV itself is not changed)."""
    df = df[[c for c in keep if c in df.columns]].copy()
    for c in ("pass", "note", "icesat2_dir"):
        if c in df.columns:
            df[c] = df[c].map(lambda v: L["val"].get(v, v))
    if "status" in df.columns:
        df["status"] = df["status"].map(lambda v: L.get(v, v))
    st.dataframe(df.rename(columns=L["cols"]), hide_index=True, width="stretch")


# ─── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    _lang = st.selectbox("🌐 Language / Язык", ["English", "Русский"], index=1,
                         label_visibility="collapsed", key="_lang_sel")
    _L = "ru" if _lang == "Русский" else "en"
    L = _T[_L]   # shorthand accessor
    st.markdown("---")
    st.caption(L["folder"](HERE))
    st.caption(L["offline"])
    st.markdown("---")
    if st.button(L["btn_help"], width="stretch", key="k_help"):
        st.session_state["_show_help"] = True
    st.markdown("---")
    if st.button(L["btn_exit"], help=L["exit_help"], width="stretch", key="k_exit"):
        st.warning(L["shutting"])
        time.sleep(1)  # let the message reach the browser
        os._exit(0)    # stops the program (same as Lerma)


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
_tab_labels = [L["tab_pairs"], L["tab_ice"], L["tab_map"]]
st.session_state["_tab_key"] = _tab_labels[st.session_state["_tab_idx"]]


def _on_tab_change():
    if st.session_state["_tab_key"] in _tab_labels:
        st.session_state["_tab_idx"] = _tab_labels.index(st.session_state["_tab_key"])


tab_pairs, tab_ice, tab_map = st.tabs(_tab_labels, key="_tab_key", on_change=_on_tab_change)

# ─── AMSR2 / AMSR3 pairs ──────────────────────────────────────────────────────
with tab_pairs:
    st.caption(L["pairs_help"])
    names = files("*pairs*.csv")
    if not names:
        st.info(L["no_files"]("*pairs*.csv"))
    else:
        name = st.selectbox(L["file"], names, key="pairs_file")
        df = pd.read_csv(os.path.join(HERE, name), dtype=str, encoding="utf-8-sig",
                         keep_default_na=False)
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
        st.markdown(L["n_pairs"](int(keep.sum()), len(df)))
        show_table(df[keep], ["date_utc", "pass", "amsr2_utc", "amsr3_utc",
                              "gap_min_amsr3_minus_amsr2", "note",
                              "amsr2_quality", "amsr3_quality"])

# ─── ICESat-2 crossings ───────────────────────────────────────────────────────
with tab_ice:
    st.caption(L["ice_help"])
    names = files("icesat2*crossings*.csv")
    if not names:
        st.info(L["no_files"]("icesat2*crossings*.csv"))
    else:
        name = st.selectbox(L["file"], names, key="ice_file")
        df = pd.read_csv(os.path.join(HERE, name), dtype=str, encoding="utf-8-sig",
                         keep_default_na=False)
        if st.checkbox(L["only_obs"], key="ice_obs") and "status" in df.columns:
            shown = df[df["status"] == "observed"]
        else:
            shown = df
        st.markdown(L["n_cross"](len(shown), len(df)))
        show_table(shown, ["status", "icesat2_utc", "icesat2_dir", "beams", "n_points",
                           "amsr2_utc", "amsr3_utc", "gap_min_icesat2_minus_amsr2",
                           "gap_min_icesat2_minus_amsr3", "gap_min_amsr3_minus_amsr2"])

# ─── AMSR3 map ────────────────────────────────────────────────────────────────
with tab_map:
    st.caption(L["map_help"])
    ncs = files("GGWAM3_*S1BTBB*.nc")
    if not ncs:
        st.info(L["no_files"]("GGWAM3_*S1BTBB*.nc"))
    else:
        def nc_label(n):
            m = re.search(r"GGWAM3_(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)([AD])", n)
            if not m:
                return n
            y, mo, d, h, mi, ad = m.groups()
            return f"{y}-{mo}-{d} {h}:{mi}, {L['asc' if ad == 'A' else 'desc']} — {n}"

        nc = st.selectbox(L["nc"], ncs, format_func=nc_label, key="map_nc")
        tracks = [""] + files("bathy_*_atl13.csv")
        track = st.selectbox(L["track"], tracks, key="map_track",
                             index=tracks.index("bathy_20260618_1011_atl13.csv")
                             if "bathy_20260618_1011_atl13.csv" in tracks else 0,
                             format_func=lambda n: n or L["no_track"])
        shores = files("*shoreline*.csv")
        shore = st.selectbox(L["shore"], shores, key="map_shore") if shores else ""

        st.markdown(L["box"])
        cw, ce, cs, cn = st.columns(4)
        W = cw.number_input(L["west"], value=52.3, step=0.1, format="%.2f", key="box_w")
        E = ce.number_input(L["east"], value=55.2, step=0.1, format="%.2f", key="box_e")
        S = cs.number_input(L["south"], value=40.2, step=0.1, format="%.2f", key="box_s")
        N = cn.number_input(L["north"], value=42.7, step=0.1, format="%.2f", key="box_n")

        if st.button(L["draw"], type="primary", key="map_draw"):
            if not (W < E and S < N):
                st.error(L["box_bad"])
            else:
                with st.spinner(L["drawing"]):
                    if "_map" in st.session_state:  # free the previous figure
                        plt.close(st.session_state.pop("_map")[0])
                    try:
                        fig, out = amsr3_map.draw_map(
                            os.path.join(HERE, nc),
                            os.path.join(HERE, shore) if shore else "none",
                            os.path.join(HERE, track) if track else "none",
                            [W, E, S, N], lang=_L)
                        st.session_state["_map"] = (fig, out, nc, _L)
                    except SystemExit as e:  # the script stops with a message
                        st.error(str(e))

        if "_map" in st.session_state:
            fig, out, src, map_lang = st.session_state["_map"]
            st.caption(L["map_of"](src))
            if map_lang != _L:  # drawn before a language switch
                st.info(L["redraw"])
            st.pyplot(fig, width="stretch")
            if st.button(L["save"], key="map_save"):
                used = amsr3_map.save_png(fig, os.path.join(HERE, out))
                st.success(L["saved"](os.path.basename(used)))
