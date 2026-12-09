# operations/home_dashboard/home_ops/home_styles.py

import re

import streamlit as st

from core.styles import (
    COLOR_MAP,
    FONT_FAMILY,
)

# Tokens: {{color-key}} -> COLOR_MAP value, plus {{font}}
# Accent colors come from the CSS variables set by the app shell
# (--accent, --accent-dark, --accent-soft, --accent-end) with COLOR_MAP fallbacks.
_CSS = """
<style>
    .card, .card * {font-family:{{font}}; font-variant-numeric:tabular-nums;}
    .card {
        position:relative; overflow:hidden;
        background:linear-gradient(180deg,#FFFFFF 0%,{{bg-surface}} 100%);
        border:1px solid {{card-border}}; border-radius:14px;
        padding:14px 18px 14px; color:{{text-primary}}; font-size:12.5px; line-height:1.4;
        box-shadow:0 12px 26px -18px rgba(15,23,42,.45);
    }
    .card::before {
        content:""; position:absolute; inset:0 0 auto 0; height:3px;
        background:linear-gradient(90deg,var(--accent,{{blue-60}}),var(--accent-end,{{teal-50}}));
    }

    /* ---------- summary strip: holiday / VIX / USD-INR / Gold ---------- */
    .strip {display:flex; align-items:center; gap:18px; flex-wrap:wrap;}
    .strip .grp {display:flex; align-items:center; gap:10px;}
    .strip .gtx {display:flex; flex-direction:column; gap:1px; min-width:0;}
    .strip .row {display:flex; align-items:baseline; gap:8px; flex-wrap:wrap;}
    .strip .grow {margin-left:auto;}
    .strip .lbl {font-size:10.5px; font-weight:600; letter-spacing:.07em; text-transform:uppercase; color:{{text-secondary}};}
    .strip .val {font-size:19px; font-weight:800; letter-spacing:-.01em; color:{{text-primary}};}
    .strip .txt {font-size:13px; font-weight:600; color:{{text-primary}};}
    .strip .muted {color:{{text-secondary}}; font-weight:500;}
    .strip .when {font-size:11.5px; font-weight:700; color:{{orange-70}};
                  background:{{orange-30}}55; border:1px solid {{orange-30}}; border-radius:999px; padding:2px 10px;}

    /* icon badges */
    .ico {display:grid; place-items:center; flex:0 0 34px; width:34px; height:34px; border-radius:10px;
          font-size:15px; color:#fff; box-shadow:0 6px 12px -6px rgba(15,23,42,.45);}
    .ico i {line-height:1; color:#fff;}
    .ico.amber  {background:linear-gradient(135deg,{{orange-70}},{{yellow-50}});}
    .ico.violet {background:linear-gradient(135deg,{{violet-70}},{{blue-60}});}
    .ico.cyan   {background:linear-gradient(135deg,{{blue-60}},#06B6D4);}
    .ico.gold   {background:linear-gradient(135deg,#F59E0B,#FACC15); }

    /* equal-width columns (VIX | USD/INR | Gold) */
    .strip.split {display:grid; grid-template-columns:1fr 1fr; gap:0; align-items:stretch;}
    .strip.split.c3 {grid-template-columns:repeat(3,minmax(0,1fr));}
    .strip.split .grp {padding:0 18px;}
    .strip.split .grp:first-child {padding-left:0;}
    .strip.split .grp + .grp {border-left:1px solid {{border-light}};}

    .tag {font-size:10.5px; font-weight:700; letter-spacing:.03em; color:{{violet-70}};
          background:{{ai-accent-bg}}; border:1px solid {{violet-30}}; border-radius:999px; padding:1px 9px;}
    .chg {font-size:11px; font-weight:700; border-radius:999px; padding:1px 8px;}
    .chg.neg {color:{{bearish}}; background:{{bearish-bg}};}
    .chg.pos {color:{{bullish}}; background:{{bullish-bg}};}
    .neg {color:{{bearish}};} .pos {color:{{bullish}};}
    .expiry {color:{{text-secondary}}; font-size:11px;}

    /* ---------- chips (shared) ---------- */
    .chips {display:flex; gap:6px; flex-wrap:wrap;}
    .chip {display:inline-flex; align-items:baseline; gap:6px; font-size:11px;
           border:1px solid {{border-light}}; border-radius:999px; padding:2px 10px; background:{{bg-surface}};}
    .chip .k {color:{{text-secondary}}; font-weight:500;}
    .chip .n {font-weight:800;}
    .chip.up {border-color:{{green-40}}; background:{{bullish-bg}};}   .chip.up .n {color:{{bullish}};}
    .chip.down {border-color:{{red-30}}; background:{{bearish-bg}};}   .chip.down .n {color:{{bearish}};}
    .chip.flat .n {color:{{text-primary}};}

    /* ---------- index SRT heatmap ---------- */
    .srt-head {display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;
               border-bottom:1px solid {{border-light}}; padding-bottom:10px; margin:2px 0 10px;}
    .srt-title {font-size:15px; font-weight:800; color:{{text-primary}}; letter-spacing:-.005em;}
    .srt-title .sub {font-size:11px; font-weight:600; color:var(--accent-dark,{{blue-80}});
                     background:var(--accent-soft,{{blue-100}}); border-radius:999px; padding:2px 10px; margin-left:10px;}
    .srt-rank {display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:6px;}
    .srt-rank .rl {font-size:10.5px; font-weight:700; letter-spacing:.07em; text-transform:uppercase;
                   min-width:66px; color:{{text-secondary}};}
    .srt-rank.lead .rl {color:{{bullish}};}
    .srt-rank.lag  .rl {color:{{bearish}};}
    .srt-groups {display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px 24px; margin-top:14px;}
    .srt-group.wide {grid-column:1 / -1;}
    .srt-gt {display:flex; align-items:center; gap:8px; font-size:11px; font-weight:700; color:{{text-primary}};
             text-transform:uppercase; letter-spacing:.07em; margin-bottom:7px;}
    .srt-gt::before {content:""; width:8px; height:8px; border-radius:50%;
             background:linear-gradient(135deg,var(--accent,{{blue-60}}),var(--accent-end,{{teal-50}}));
             box-shadow:0 0 0 3px var(--accent-soft,{{blue-100}});}
    .srt-gt .cnt {font-weight:700; font-size:10px; color:{{text-secondary}}; background:{{gray-10}};
             border-radius:999px; padding:0 7px;}
    .srt-grid {display:grid; grid-template-columns:repeat(auto-fill,minmax(132px,1fr)); gap:5px;}
    .srt-tile {display:flex; justify-content:space-between; align-items:baseline; gap:6px;
               padding:5px 8px; border-radius:7px; border:1px solid {{border-light}}; border-left:3px solid {{gray-30}};
               font-size:11px; line-height:1.25; transition:transform 120ms ease, box-shadow 120ms ease;}
    .srt-tile:hover {transform:translateY(-1px); box-shadow:0 6px 12px -8px rgba(15,23,42,.5);}
    .srt-tile.up   {border-left-color:{{bullish}};}
    .srt-tile.down {border-left-color:{{bearish}};}
    .srt-tile .n {overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:{{text-primary}}; font-weight:500;}
    .srt-tile .v {font-weight:800; color:{{text-primary}};}
    .srt-tile.up .v {color:{{green-90}};}
    .srt-tile.down .v {color:{{red-90}};}
    .srt-tile.stale {opacity:.45; border-style:dashed;}
    .srt-note {margin-top:14px; padding-top:10px; border-top:1px dashed {{border-light}};
               font-size:10.5px; color:{{text-muted}};}
    @media (max-width: 900px) {.srt-groups {grid-template-columns:1fr;}}

    /* ---------- news ---------- */
    .news-head {display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;
                border-bottom:1px solid {{border-light}}; padding-bottom:10px; margin:2px 0 2px;}
    .news-head h2 {display:flex; align-items:center; gap:8px; margin:0; padding:0;
                   color:{{text-primary}}; font-size:15px; font-weight:800; white-space:nowrap;}
    .news-head h2 i {display:grid; place-items:center; width:26px; height:26px; border-radius:8px; font-size:13px;
                     color:#fff; background:linear-gradient(135deg,var(--accent,{{blue-60}}),var(--accent-end,{{teal-50}}));}
    .news-meta {font-size:10.5px; font-weight:600; color:{{text-secondary}}; text-align:right; max-width:100%;}
    .news-scroll {max-height:340px; overflow-y:auto; padding-right:6px;}
    .news-scroll::-webkit-scrollbar {width:6px;}
    .news-scroll::-webkit-scrollbar-thumb {background:{{gray-30}}; border-radius:6px;}
    .news-day {position:sticky; top:0; z-index:1; background:#FFFFFF; padding:9px 4px 5px;
               font-size:10.5px; font-weight:800; letter-spacing:.08em; text-transform:uppercase;
               color:var(--accent-dark,{{blue-80}}); border-bottom:2px solid var(--accent-soft,{{blue-100}});}
    .news-row {display:grid; grid-template-columns:50px 1fr; gap:10px; padding:7px 4px;
               border-bottom:1px solid {{table-border}}; font-size:12.5px; line-height:1.4;}
    .news-row:last-child {border-bottom:none;}
    .news-row:hover {background:{{hover-bg}};}
    .news-row .tm {align-self:start; text-align:center; font-size:10.5px; font-weight:700;
                   color:var(--accent-dark,{{blue-80}}); background:var(--accent-soft,{{blue-100}});
                   border-radius:6px; padding:2px 0;}
    .news-row a {color:{{text-primary}}; text-decoration:none; font-weight:500;}
    .news-row a:hover {color:var(--accent,{{blue-70}}); text-decoration:underline;}
    .news-empty {padding:12px 4px; color:{{text-secondary}}; font-size:12px;}
</style>
"""


def _build_css() -> str:
    extra = {"font": FONT_FAMILY}

    def sub(m):
        key = m.group(1)
        return extra[key] if key in extra else COLOR_MAP[key]

    return re.sub(r"\{\{([\w-]+)\}\}", sub, _CSS)


def inject_home_styles():
    st.markdown(_build_css(), unsafe_allow_html=True)