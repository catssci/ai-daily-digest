"""AI Daily Digest 웹 뷰어.

사용법:
    python viewer.py          # http://localhost:8080
    python viewer.py 9090     # 포트 지정
"""
import html
import json
import logging
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)
DIGESTS_DIR = Path(__file__).parent / "digests"

# ── CSS ───────────────────────────────────────────────────────────────────────

_STYLE = """
/* ── Theme: Dark (default) ── */
:root, [data-theme="dark"] {
  --bg-base:    #1a1a1a;
  --bg-surface: #242424;
  --bg-raised:  #2e2e2e;
  --bg-hover:   #333333;
  --border:     #3a3a3a;
  --border-hi:  #484848;
  --txt-hi:     #e0ddd5;
  --txt-mid:    #b0aca2;
  --txt-lo:     #807c74;
  --accent:     #6b9eff;
  --accent-bg:  rgba(107,158,255,.10);
  --red:        #f87171;
  --red-bg:     rgba(248,113,113,.08);
  --red-bd:     rgba(248,113,113,.22);
  --ylw:        #fbbf24;
  --ylw-bg:     rgba(251,191,36,.08);
  --ylw-bd:     rgba(251,191,36,.22);
  --grn:        #4ade80;
  --grn-bg:     rgba(74,222,128,.08);
  --grn-bd:     rgba(74,222,128,.22);
  --purple:     #c4b5fd;
  --purple-bg:  rgba(196,181,253,.10);
  --radius:     12px;
  --shadow-card: 0 1px 3px rgba(0,0,0,.2);
  --shadow-hover: 0 4px 16px rgba(0,0,0,.25);
}
[data-theme="light"] {
  --bg-base:    #f5f5f0;
  --bg-surface: #ffffff;
  --bg-raised:  #f0eeeb;
  --bg-hover:   #e8e6e1;
  --border:     #ddd9d3;
  --border-hi:  #ccc7bf;
  --txt-hi:     #1a1a1a;
  --txt-mid:    #4a4740;
  --txt-lo:     #8a857c;
  --accent:     #2563eb;
  --accent-bg:  rgba(37,99,235,.08);
  --red:        #dc2626;
  --red-bg:     rgba(220,38,38,.06);
  --red-bd:     rgba(220,38,38,.18);
  --ylw:        #d97706;
  --ylw-bg:     rgba(217,119,6,.06);
  --ylw-bd:     rgba(217,119,6,.18);
  --grn:        #16a34a;
  --grn-bg:     rgba(22,163,74,.06);
  --grn-bd:     rgba(22,163,74,.18);
  --purple:     #7c3aed;
  --purple-bg:  rgba(124,58,237,.06);
  --shadow-card: 0 1px 3px rgba(0,0,0,.06);
  --shadow-hover: 0 4px 16px rgba(0,0,0,.08);
}
[data-theme="dim"] {
  --bg-base:    #15202b;
  --bg-surface: #1c2938;
  --bg-raised:  #243447;
  --bg-hover:   #2a3c52;
  --border:     #2f3d50;
  --border-hi:  #3d4f65;
  --txt-hi:     #e7e9ea;
  --txt-mid:    #8b98a5;
  --txt-lo:     #5b6b7d;
  --accent:     #1d9bf0;
  --accent-bg:  rgba(29,155,240,.10);
  --red:        #f4212e;
  --red-bg:     rgba(244,33,46,.08);
  --red-bd:     rgba(244,33,46,.22);
  --ylw:        #ffd400;
  --ylw-bg:     rgba(255,212,0,.08);
  --ylw-bd:     rgba(255,212,0,.22);
  --grn:        #00ba7c;
  --grn-bg:     rgba(0,186,124,.08);
  --grn-bd:     rgba(0,186,124,.22);
  --purple:     #7856ff;
  --purple-bg:  rgba(120,86,255,.10);
  --shadow-card: 0 1px 3px rgba(0,0,0,.3);
  --shadow-hover: 0 4px 16px rgba(0,0,0,.35);
}
[data-theme="sepia"] {
  --bg-base:    #f4ecd8;
  --bg-surface: #faf6eb;
  --bg-raised:  #efe8d5;
  --bg-hover:   #e8e0ca;
  --border:     #d9ceb4;
  --border-hi:  #c8bca0;
  --txt-hi:     #3b3022;
  --txt-mid:    #5e5242;
  --txt-lo:     #8c7e6a;
  --accent:     #8b5e3c;
  --accent-bg:  rgba(139,94,60,.08);
  --red:        #b91c1c;
  --red-bg:     rgba(185,28,28,.06);
  --red-bd:     rgba(185,28,28,.18);
  --ylw:        #a16207;
  --ylw-bg:     rgba(161,98,7,.06);
  --ylw-bd:     rgba(161,98,7,.18);
  --grn:        #15803d;
  --grn-bg:     rgba(21,128,61,.06);
  --grn-bd:     rgba(21,128,61,.18);
  --purple:     #6d28d9;
  --purple-bg:  rgba(109,40,217,.06);
  --shadow-card: 0 1px 3px rgba(0,0,0,.06);
  --shadow-hover: 0 4px 16px rgba(0,0,0,.08);
}

/* ── Font size scale ── */
:root, [data-fontsize="medium"] {
  --fs-xs:   11px; --fs-sm: 13px; --fs-base: 15px;
  --fs-md:   17px; --fs-lg: 22px; --fs-xl:   28px;
}
[data-fontsize="small"] {
  --fs-xs:   10px; --fs-sm: 11px; --fs-base: 13px;
  --fs-md:   15px; --fs-lg: 19px; --fs-xl:   24px;
}
[data-fontsize="large"] {
  --fs-xs:   12px; --fs-sm: 14px; --fs-base: 17px;
  --fs-md:   20px; --fs-lg: 26px; --fs-xl:   34px;
}

/* ── Reset ── */
* { box-sizing: border-box; margin: 0; padding: 0; }
::-webkit-scrollbar { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: var(--bg-base); }
::-webkit-scrollbar-thumb { background: var(--border-hi); border-radius: 99px; }

body {
  font-family: 'Pretendard Variable', 'Pretendard', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  background: var(--bg-base); color: var(--txt-hi);
  font-size: var(--fs-base); line-height: 1.7;
  letter-spacing: -0.01em; word-break: keep-all; min-height: 100vh;
}
.layout { display: flex; min-height: 100vh; max-width: 1440px; margin: 0 auto; }

/* ── Sidebar ── */
.sidebar {
  width: 240px; background: var(--bg-surface); border-right: 1px solid var(--border);
  padding: 16px 10px 24px; flex-shrink: 0;
  position: sticky; top: 0; height: 100vh; overflow-y: auto;
  display: flex; flex-direction: column;
}
.sidebar-logo { padding: 4px 10px 12px; border-bottom: 1px solid var(--border); margin-bottom: 12px; }
.sidebar-logo .logo-title { font-size: var(--fs-sm); font-weight: 700; color: var(--accent); letter-spacing: .3px; }
.sidebar-logo .logo-sub { font-size: var(--fs-xs); color: var(--txt-lo); margin-top: 2px; }
.sidebar-section-label {
  font-size: 10px; text-transform: uppercase; letter-spacing: 1.2px;
  color: var(--txt-lo); padding: 4px 10px; margin: 8px 0 2px;
}
.sidebar a {
  display: flex; align-items: center; justify-content: space-between;
  padding: 6px 10px; border-radius: 8px; font-size: var(--fs-sm);
  color: var(--txt-mid); text-decoration: none; margin-bottom: 1px;
  transition: background 120ms, color 120ms;
}
.sidebar a:hover { background: var(--bg-hover); color: var(--txt-hi); }
.sidebar a.active { background: var(--accent-bg); color: var(--accent); font-weight: 600; }
.sidebar-date-label { flex: 1; }

/* settings panel at sidebar bottom */
.settings-panel { border-top: 1px solid var(--border); margin-top: auto; padding-top: 12px; }
.settings-label { font-size: 10px; text-transform: uppercase; letter-spacing: 1px; color: var(--txt-lo); padding: 0 10px; margin-bottom: 6px; }
.settings-row { display: flex; gap: 4px; padding: 2px 10px; margin-bottom: 8px; flex-wrap: wrap; }
.theme-btn, .fontsize-btn {
  font-size: var(--fs-xs); padding: 3px 8px; border-radius: 6px;
  border: 1px solid var(--border); background: transparent; color: var(--txt-mid);
  cursor: pointer; font-family: inherit; transition: all 120ms; white-space: nowrap;
}
.theme-btn:hover, .fontsize-btn:hover { border-color: var(--border-hi); color: var(--txt-hi); }
.theme-btn.active, .fontsize-btn.active { background: var(--accent-bg); border-color: var(--accent); color: var(--accent); font-weight: 600; }
.fontsize-btn[data-fontsize="small"]  { font-size: 10px; }
.fontsize-btn[data-fontsize="medium"] { font-size: 13px; }
.fontsize-btn[data-fontsize="large"]  { font-size: 16px; }

/* ── Main ── */
.main { flex: 1; padding: 24px 40px 60px; min-width: 0; }

/* ── Dashboard header ── */
.dashboard {
  background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 20px 24px; margin-bottom: 16px;
}
.dashboard-top { display: flex; align-items: baseline; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.dashboard-title { font-size: var(--fs-lg); font-weight: 700; }
.dashboard-date { font-size: var(--fs-sm); color: var(--txt-lo); }
.dashboard-stats {
  display: flex; gap: 16px; font-size: var(--fs-sm); color: var(--txt-mid);
  flex-wrap: wrap; align-items: center;
}
.dashboard-stats .ds-item { display: flex; align-items: center; gap: 4px; white-space: nowrap; }
.ds-num { font-weight: 700; }
.ds-num.red { color: var(--red); } .ds-num.ylw { color: var(--ylw); } .ds-num.grn { color: var(--grn); }

/* ── Brief strip (Big Picture one-liner + trend chips) ── */
.brief-strip {
  margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--border);
}
.brief-oneliner {
  font-size: var(--fs-base); font-weight: 600; color: var(--txt-hi);
  line-height: 1.6; margin-bottom: 8px;
  border-left: 3px solid var(--accent); padding-left: 12px;
}
.brief-themes {
  display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 8px;
}
.brief-theme {
  font-size: var(--fs-xs); padding: 2px 8px; border-radius: 6px;
  background: var(--bg-raised); color: var(--txt-mid); border: 1px solid var(--border);
  cursor: default;
}
.brief-trend-row {
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  font-size: var(--fs-xs); color: var(--txt-lo); margin-top: 4px;
}
.brief-chip {
  font-size: var(--fs-xs); padding: 1px 7px; border-radius: 99px;
}
.brief-chip.rising  { background: var(--grn-bg); border: 1px solid var(--grn-bd); color: var(--grn); }
.brief-chip.sustained { background: var(--accent-bg); border: 1px solid var(--border-hi); color: var(--accent); }

/* collapsible detail below brief */
.brief-detail {
  margin-top: 10px; border-top: 1px solid var(--border); padding-top: 10px;
}
.brief-detail summary {
  cursor: pointer; font-size: var(--fs-xs); color: var(--txt-lo);
  list-style: none; user-select: none; display: flex; align-items: center; gap: 4px;
}
.brief-detail summary::-webkit-details-marker { display: none; }
.brief-detail summary::before { content: '▶'; font-size: 8px; transition: transform 150ms; }
.brief-detail[open] summary::before { transform: rotate(90deg); }
.brief-detail-body { margin-top: 10px; }
.bp-theme-card {
  background: var(--bg-raised); border: 1px solid var(--border); border-radius: 8px;
  padding: 10px 14px; margin-bottom: 6px;
}
.bp-theme-title { font-size: var(--fs-sm); font-weight: 600; color: var(--txt-hi); margin-bottom: 4px; }
.bp-theme-desc { font-size: var(--fs-xs); color: var(--txt-mid); line-height: 1.6; }
.bp-tension {
  font-size: var(--fs-xs); color: var(--ylw); background: var(--ylw-bg);
  border: 1px solid var(--ylw-bd); border-radius: 8px;
  padding: 8px 12px; margin-top: 8px; line-height: 1.6;
}

/* ── Toolbar (sticky search + filters) ── */
.toolbar {
  position: sticky; top: 0; z-index: 100;
  background: var(--bg-base); border-bottom: 1px solid var(--border);
  padding: 8px 0; margin-bottom: 16px;
}
.toolbar-inner {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
}
.search-wrap { flex: 1; min-width: 160px; position: relative; }
.search-box {
  width: 100%; background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: 8px; padding: 6px 30px 6px 12px;
  font-size: var(--fs-sm); font-family: inherit; color: var(--txt-hi); outline: none;
  transition: border-color 180ms;
}
.search-box:focus { border-color: var(--accent); }
.search-box::placeholder { color: var(--txt-lo); }
.search-clear {
  position: absolute; right: 8px; top: 50%; transform: translateY(-50%);
  background: none; border: none; color: var(--txt-lo); font-size: 14px;
  cursor: pointer; padding: 2px 4px; display: none;
}
.search-clear.visible { display: block; }
.filter-pills { display: flex; gap: 3px; flex-wrap: wrap; }
.pill {
  font-size: var(--fs-xs); padding: 4px 10px; border-radius: 99px;
  border: 1px solid var(--border); background: transparent; color: var(--txt-mid);
  cursor: pointer; font-family: inherit; transition: all 120ms; white-space: nowrap;
}
.pill:hover { border-color: var(--border-hi); color: var(--txt-hi); }
.pill.active { background: var(--accent-bg); border-color: var(--accent); color: var(--accent); font-weight: 600; }
.pill.p-red.active    { background: var(--red-bg);  border-color: var(--red-bd);  color: var(--red); }
.pill.p-ylw.active    { background: var(--ylw-bg);  border-color: var(--ylw-bd);  color: var(--ylw); }
.pill.p-grn.active    { background: var(--grn-bg);  border-color: var(--grn-bd);  color: var(--grn); }
.pill-sep { width: 1px; height: 16px; background: var(--border); flex-shrink: 0; }
#result-count { font-size: var(--fs-xs); color: var(--txt-lo); white-space: nowrap; }

/* ── Impact group ── */
.impact-group { margin-bottom: 20px; }
.ig-header {
  display: flex; align-items: center; gap: 8px; padding: 8px 0 6px;
  border-bottom: 1px solid var(--border); margin-bottom: 8px;
  cursor: pointer; user-select: none;
}
.ig-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.ig-dot.red    { background: var(--red); }
.ig-dot.yellow { background: var(--ylw); }
.ig-dot.green  { background: var(--grn); }
.ig-title { font-size: var(--fs-sm); font-weight: 600; color: var(--txt-hi); }
.ig-count {
  font-size: var(--fs-xs); padding: 1px 7px; border-radius: 99px;
  background: var(--bg-raised); color: var(--txt-lo); font-weight: 600;
}
.ig-toggle {
  margin-left: auto; font-size: 10px; color: var(--txt-lo);
  transition: transform 150ms;
}
.ig-body { overflow: hidden; }
.ig-body.collapsed { display: none; }

/* ── Article card (clean) ── */
.card {
  position: relative; background: var(--bg-surface);
  border: 1px solid var(--border); border-radius: 10px;
  margin-bottom: 8px; overflow: hidden;
  transition: border-color 150ms, box-shadow 150ms;
  box-shadow: var(--shadow-card);
}
.card:hover { border-color: var(--border-hi); box-shadow: var(--shadow-hover); }
.card.hidden { display: none; }
.card::before {
  content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  border-radius: 10px 0 0 10px;
}
.card.impact-red::before    { background: var(--red); }
.card.impact-yellow::before { background: var(--ylw); }
.card.impact-green::before  { background: var(--grn); }
.card.impact-red { border-color: var(--red-bd); }

/* card collapsed (summary) */
.card > details { list-style: none; }
.card > details > summary {
  list-style: none; cursor: pointer;
  padding: 12px 16px 10px 20px; user-select: none; outline: none;
}
.card > details > summary::-webkit-details-marker { display: none; }

.card-row1 { display: flex; align-items: center; gap: 6px; margin-bottom: 4px; flex-wrap: wrap; }
.card-category {
  font-size: var(--fs-xs); padding: 1px 6px; border-radius: 4px;
  background: var(--bg-raised); color: var(--txt-lo); font-weight: 600;
}
.card-source { font-size: var(--fs-xs); color: var(--txt-lo); }
.card-time { font-size: var(--fs-xs); color: var(--txt-lo); margin-left: auto; white-space: nowrap; }

.card-title {
  font-size: var(--fs-base); font-weight: 600; color: var(--txt-hi); line-height: 1.5;
  margin-bottom: 2px;
}
.card-title a { color: inherit; text-decoration: none; }
.card-title a:hover { color: var(--accent); }

.card-tldr {
  font-size: var(--fs-sm); color: var(--txt-mid); line-height: 1.6;
  display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden;
}
.card-action-preview {
  font-size: var(--fs-xs); color: var(--accent); margin-top: 4px;
  display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden;
}
.card-expand-hint {
  font-size: var(--fs-xs); color: var(--txt-lo); margin-top: 4px;
  display: flex; align-items: center; gap: 4px;
}
.card-expand-hint::before { content: '▶'; font-size: 7px; transition: transform 180ms; }
details[open] .card-expand-hint::before { transform: rotate(90deg); }
details[open] .card-expand-hint { color: var(--accent); }

/* card expanded body */
.card-body {
  padding: 0 16px 14px 20px; border-top: 1px solid var(--border); margin-top: 2px;
}
.card-summary {
  font-size: var(--fs-sm); color: var(--txt-mid); line-height: 1.8;
  margin: 12px 0; letter-spacing: -0.01em;
}
.card-action-box {
  background: var(--accent-bg); border: 1px solid var(--border-hi);
  border-radius: 8px; padding: 8px 12px; font-size: var(--fs-sm); color: var(--accent);
  margin-bottom: 10px; line-height: 1.6;
}
.card-significance {
  font-size: var(--fs-sm); color: var(--ylw);
  border-left: 3px solid var(--ylw); background: var(--ylw-bg);
  padding: 8px 12px; border-radius: 0 8px 8px 0; margin: 10px 0; line-height: 1.6;
}
.keypoints { list-style: none; margin: 10px 0; }
.keypoints li {
  font-size: var(--fs-sm); color: var(--txt-mid);
  padding: 3px 0 3px 16px; position: relative; line-height: 1.6;
}
.keypoints li::before {
  content: ''; position: absolute; left: 2px; top: 10px;
  width: 5px; height: 5px; border-radius: 50%; background: var(--accent);
}

/* confidence badge */
.badge-conf {
  font-size: var(--fs-xs); padding: 1px 6px; border-radius: 4px; margin-left: 6px;
}
.badge-conf.confirmed { background: var(--grn-bg); color: var(--grn); }
.badge-conf.conflicting { background: var(--red-bg); color: var(--red); }
.badge-conf.single { background: var(--bg-raised); color: var(--txt-lo); }

/* deep dive */
.deep-dive {
  margin-top: 12px; padding: 12px; background: var(--bg-raised);
  border: 1px solid var(--border-hi); border-radius: 8px;
}
.deep-dive h4 { margin: 0 0 8px; color: var(--accent); font-size: var(--fs-sm); }
.dd-section { margin-bottom: 6px; }
.dd-section strong { color: var(--txt-hi); font-size: var(--fs-xs); }
.dd-section p, .dd-section ul { margin: 2px 0 0; color: var(--txt-mid); font-size: var(--fs-xs); line-height: 1.6; }
.dd-section ul { padding-left: 16px; }

/* analyst opinions */
.analyst-section {
  margin-top: 12px; padding: 12px; background: var(--purple-bg);
  border: 1px solid var(--border); border-radius: 8px;
}
.analyst-section h4 { margin: 0 0 6px; color: var(--purple); font-size: var(--fs-sm); }
.analyst-opinion { margin-bottom: 4px; font-size: var(--fs-xs); color: var(--txt-mid); line-height: 1.5; }
.analyst-opinion strong { color: var(--txt-hi); }

/* card footer */
.card-footer {
  display: flex; align-items: center; justify-content: space-between;
  margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--border);
}
.link-btn {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: var(--fs-xs); color: var(--accent); text-decoration: none;
  padding: 4px 10px; border: 1px solid var(--border-hi);
  border-radius: 99px; font-family: inherit; transition: background 120ms;
}
.link-btn:hover { background: var(--accent-bg); }
.card-meta-footer { font-size: var(--fs-xs); color: var(--txt-lo); }

/* ── No results ── */
.no-results { display: none; text-align: center; padding: 40px 20px; color: var(--txt-lo); }
.no-results.visible { display: block; }
.no-results h3 { font-size: var(--fs-md); margin-bottom: 6px; color: var(--txt-mid); }

/* ── Failed feeds banner ── */
.failed-banner {
  background: var(--ylw-bg); border: 1px solid var(--ylw-bd);
  border-radius: 8px; padding: 8px 12px; font-size: var(--fs-xs);
  color: var(--ylw); margin-bottom: 12px; line-height: 1.6;
}

/* ── Meta details ── */
.meta-details { margin-top: 20px; border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; }
.meta-details summary {
  cursor: pointer; padding: 10px 14px; font-size: var(--fs-xs);
  color: var(--txt-lo); background: var(--bg-surface); list-style: none;
  display: flex; align-items: center; gap: 6px; user-select: none;
}
.meta-details summary::-webkit-details-marker { display: none; }
.meta-details summary::before { content: '▶'; font-size: 8px; transition: transform 150ms; }
.meta-details[open] summary::before { transform: rotate(90deg); }
.meta-table {
  width: 100%; font-size: var(--fs-xs); border-collapse: collapse; background: var(--bg-base);
}
.meta-table td { padding: 6px 14px; border-top: 1px solid var(--border); vertical-align: top; line-height: 1.6; }
.meta-table td:first-child { color: var(--txt-lo); white-space: nowrap; width: 160px; }
.meta-table td:last-child  { color: var(--txt-mid); }

/* ── Weekly view ── */
.week-chart {
  background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 16px 20px; margin-bottom: 20px;
}
.chart-title { font-size: var(--fs-xs); color: var(--txt-lo); text-transform: uppercase; letter-spacing: .8px; margin-bottom: 10px; }
.chart-row { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.chart-label { width: 40px; font-size: var(--fs-xs); color: var(--txt-mid); text-align: right; flex-shrink: 0; }
.chart-bar-bg { flex: 1; height: 16px; background: var(--bg-raised); border-radius: 4px; overflow: hidden; }
.chart-bar { height: 100%; border-radius: 4px; transition: width 300ms ease; }
.chart-count { width: 22px; font-size: var(--fs-xs); color: var(--txt-lo); text-align: right; flex-shrink: 0; }

.week-section { margin-bottom: 20px; }
.week-section-header {
  display: flex; align-items: center; justify-content: space-between;
  padding-bottom: 6px; border-bottom: 1px solid var(--border); margin-bottom: 6px;
}
.week-date-label { font-size: var(--fs-sm); font-weight: 600; color: var(--txt-mid); }
.week-count-badge {
  font-size: var(--fs-xs); padding: 1px 7px; border-radius: 99px;
  background: var(--bg-raised); color: var(--txt-lo); font-weight: 600;
}
.week-mini-card {
  position: relative; background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: 8px; padding: 8px 12px 8px 16px; margin-bottom: 4px; overflow: hidden;
}
.week-mini-card::before {
  content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  border-radius: 8px 0 0 8px;
}
.week-mini-card.impact-red::before    { background: var(--red); }
.week-mini-card.impact-yellow::before { background: var(--ylw); }
.week-mini-card.impact-green::before  { background: var(--grn); }
.week-mini-title a {
  font-size: var(--fs-sm); color: var(--txt-hi); text-decoration: none;
  font-weight: 500; line-height: 1.5;
}
.week-mini-title a:hover { color: var(--accent); }
.week-mini-meta { font-size: var(--fs-xs); color: var(--txt-lo); margin-top: 2px; }

.week-highlights {
  background: linear-gradient(145deg, var(--bg-raised), var(--bg-base));
  border: 1px solid var(--border-hi); border-radius: var(--radius);
  padding: 20px 24px; margin-bottom: 20px;
}
.week-highlights-title { font-size: var(--fs-xs); text-transform: uppercase; letter-spacing: 1px; color: var(--accent); margin-bottom: 12px; }
.week-highlight-item { display: flex; gap: 10px; align-items: flex-start; padding: 8px 0; }
.week-highlight-item + .week-highlight-item { border-top: 1px solid var(--border); }
.week-highlight-rank { font-size: var(--fs-lg); font-weight: 700; color: var(--accent); min-width: 24px; }
.week-highlight-body { flex: 1; min-width: 0; }
.week-highlight-title { font-size: var(--fs-sm); font-weight: 600; color: var(--txt-hi); line-height: 1.4; }
.week-highlight-title a { color: inherit; text-decoration: none; }
.week-highlight-title a:hover { color: var(--accent); }
.week-highlight-meta { font-size: var(--fs-xs); color: var(--txt-lo); margin-top: 2px; }

/* ── Chat panel ── */
#chat-toggle {
  position: fixed; bottom: 20px; right: 20px; z-index: 1000;
  width: 48px; height: 48px; border-radius: 50%;
  background: var(--accent); color: #fff; border: none;
  font-size: 22px; cursor: pointer; box-shadow: 0 4px 16px rgba(0,0,0,.3);
  transition: transform .2s;
}
#chat-toggle:hover { transform: scale(1.1); }
#chat-toggle.active { background: var(--red); }
#chat-panel {
  position: fixed; bottom: 80px; right: 20px; z-index: 999;
  width: 380px; max-height: 480px; background: var(--bg-surface);
  border: 1px solid var(--border-hi); border-radius: 14px;
  display: flex; flex-direction: column; overflow: hidden;
  box-shadow: 0 8px 32px rgba(0,0,0,.3);
  transform: translateY(20px); opacity: 0; pointer-events: none;
  transition: transform .25s ease, opacity .25s ease;
}
#chat-panel.open { transform: translateY(0); opacity: 1; pointer-events: auto; }
.chat-header { padding: 12px 14px; border-bottom: 1px solid var(--border); font-weight: 600; color: var(--txt-hi); font-size: var(--fs-sm); }
#chat-messages { flex: 1; overflow-y: auto; padding: 10px 14px; min-height: 180px; max-height: 320px; }
.chat-msg { margin-bottom: 8px; padding: 8px 12px; border-radius: 10px; font-size: var(--fs-xs); line-height: 1.6; word-break: break-word; }
.chat-msg.user { background: var(--accent-bg); color: var(--txt-hi); margin-left: 40px; }
.chat-msg.ai { background: var(--bg-raised); color: var(--txt-mid); margin-right: 20px; }
.chat-input-row { display: flex; gap: 6px; padding: 10px; border-top: 1px solid var(--border); }
#chat-input {
  flex: 1; background: var(--bg-base); border: 1px solid var(--border);
  border-radius: 8px; padding: 6px 10px; color: var(--txt-hi);
  font-size: var(--fs-xs); outline: none; font-family: inherit;
}
#chat-input:focus { border-color: var(--accent); }
.chat-send {
  background: var(--accent); color: #fff; border: none; border-radius: 8px;
  padding: 6px 14px; cursor: pointer; font-size: var(--fs-xs); font-weight: 600;
}

/* ── Empty ── */
.empty { text-align: center; padding: 60px 20px; color: var(--txt-lo); }
.empty h2 { font-size: var(--fs-lg); margin-bottom: 8px; color: var(--txt-mid); }

/* ── Responsive ── */
@media (max-width: 768px) {
  .layout { flex-direction: column; }
  .sidebar {
    width: 100%; height: auto; position: relative;
    padding: 10px 12px; flex-direction: row; flex-wrap: wrap; gap: 4px;
    border-right: none; border-bottom: 1px solid var(--border); overflow-y: visible;
  }
  .sidebar-logo, .sidebar-section-label, .settings-panel { display: none; }
  .sidebar a { padding: 4px 8px; font-size: var(--fs-xs); }
  .main { padding: 16px 12px 40px; }
  .dashboard { padding: 14px 16px; }
  .card > details > summary { padding: 10px 12px 8px 16px; }
  .card-body { padding: 0 12px 10px 16px; }
  .card-title { font-size: var(--fs-sm); }
  #chat-panel { width: calc(100vw - 24px); right: 12px; bottom: 76px; }
}

/* ── Health View ── */
.health-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 16px 0; }
.health-card { background: var(--bg-surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 16px; text-align: center; }
.health-card-title { font-size: var(--fs-xs); color: var(--txt-lo); margin-bottom: 8px; text-transform: uppercase; letter-spacing: .5px; }
.health-stat { font-size: 28px; font-weight: 700; color: var(--txt-hi); }
.health-stat-sub { font-size: 14px; font-weight: 400; color: var(--txt-lo); }
.health-stat-detail { font-size: var(--fs-xs); color: var(--txt-mid); margin-top: 4px; }
.health-section { margin: 24px 0; }
.health-section-title { font-size: var(--fs-base); color: var(--txt-hi); margin-bottom: 12px; font-weight: 600; }
.health-table { width: 100%; border-collapse: collapse; font-size: var(--fs-sm); }
.health-table th { text-align: left; padding: 8px 10px; border-bottom: 2px solid var(--border-hi); color: var(--txt-lo); font-weight: 500; font-size: var(--fs-xs); text-transform: uppercase; }
.health-table td { padding: 6px 10px; border-bottom: 1px solid var(--border); }
.feed-name { color: var(--txt-mid); max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.feed-count { color: var(--txt-hi); font-weight: 600; width: 40px; text-align: right; }
.feed-bar { width: 120px; }
.feed-bar-fill { height: 6px; border-radius: 3px; background: var(--accent); }
.feed-status { width: 50px; text-align: center; font-size: var(--fs-xs); font-weight: 600; border-radius: 4px; }
.feed-status.ok { color: var(--grn); }
.feed-status.warn { color: var(--ylw); }
.feed-status.fail { color: var(--red); }
.health-fail-badge { font-size: 10px; color: var(--red); margin-left: 4px; }
.chart-bar-stack { display: inline-block; height: 100%; min-height: 6px; }
.chart-bar-bg { display: flex; align-items: center; height: 8px; border-radius: 4px; overflow: hidden; background: var(--bg-raised); }
.chart-legend { display: flex; gap: 16px; margin-bottom: 8px; font-size: var(--fs-xs); color: var(--txt-mid); }
.legend-item { display: flex; align-items: center; gap: 4px; }
.legend-dot { width: 8px; height: 8px; border-radius: 2px; }

/* ── Feedback buttons ── */
.card-feedback { display: flex; gap: 6px; align-items: center; }
.fb-btn {
  background: none; border: 1px solid var(--border); border-radius: 6px;
  padding: 3px 8px; cursor: pointer; font-size: var(--fs-xs);
  color: var(--txt-lo); transition: all 150ms; font-family: inherit;
}
.fb-btn:hover { border-color: var(--border-hi); color: var(--txt-mid); }
.fb-btn.active-useful { border-color: var(--grn-bd); color: var(--grn); background: var(--grn-bg); }
.fb-btn.active-not-useful { border-color: var(--red-bd); color: var(--red); background: var(--red-bg); }
.fb-btn.sent { opacity: .5; pointer-events: none; }

/* ── Delta section ── */
.delta-strip {
  background: var(--bg-surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 14px 18px; margin-bottom: 12px;
}
.delta-title { font-size: var(--fs-sm); font-weight: 600; color: var(--txt-hi); margin-bottom: 8px; }
.delta-summary { font-size: var(--fs-sm); color: var(--txt-mid); line-height: 1.7; margin-bottom: 10px; }
.delta-tags { display: flex; gap: 6px; flex-wrap: wrap; }
.delta-tag {
  font-size: var(--fs-xs); padding: 2px 8px; border-radius: 6px;
}
.delta-tag.new { background: var(--grn-bg); border: 1px solid var(--grn-bd); color: var(--grn); }
.delta-tag.gone { background: var(--red-bg); border: 1px solid var(--red-bd); color: var(--red); }
.delta-tag.rising { background: var(--ylw-bg); border: 1px solid var(--ylw-bd); color: var(--ylw); }

/* ── Impact heat-map ── */
.heatmap-row { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 8px; }
.heatmap-cell {
  font-size: 10px; padding: 3px 8px; border-radius: 4px;
  border: 1px solid var(--border); color: var(--txt-mid);
}
.heatmap-cell.hot { background: var(--red-bg); border-color: var(--red-bd); color: var(--red); font-weight: 600; }
.heatmap-cell.warm { background: var(--ylw-bg); border-color: var(--ylw-bd); color: var(--ylw); }
.heatmap-cell.cool { background: var(--bg-raised); }
"""

# ── JS ────────────────────────────────────────────────────────────────────────

_JS = """
let _activeSource = 'all';
let _activeImpact = 'all';
let _searchQuery  = '';

function _apply() {
  let visible = 0;
  document.querySelectorAll('.card').forEach(card => {
    const srcOk    = _activeSource === 'all' || card.dataset.source === _activeSource;
    const impactOk = _activeImpact === 'all' || card.dataset.impact === _activeImpact;
    const q = _searchQuery.trim().toLowerCase();
    const searchOk = !q ||
      (card.dataset.title  || '').toLowerCase().includes(q) ||
      (card.dataset.source || '').toLowerCase().includes(q) ||
      (card.dataset.summary|| '').toLowerCase().includes(q);
    const show = srcOk && impactOk && searchOk;
    card.classList.toggle('hidden', !show);
    if (show) visible++;
  });
  const el = document.getElementById('result-count');
  if (el) el.textContent = visible + '건';

  /* update group counts & hide empty groups */
  document.querySelectorAll('.impact-group').forEach(g => {
    const cards = g.querySelectorAll('.card');
    const vis = [...cards].filter(c => !c.classList.contains('hidden')).length;
    const cnt = g.querySelector('.ig-count');
    if (cnt) cnt.textContent = vis + '건';
    g.style.display = vis === 0 ? 'none' : '';
  });

  const nr = document.getElementById('no-results');
  if (nr) nr.classList.toggle('visible', visible === 0 && document.querySelectorAll('.card').length > 0);
}

function filterSource(src, btn) {
  _activeSource = src;
  document.querySelectorAll('.pill-src').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  _apply(); _syncURL();
}
function filterImpact(impact, btn) {
  _activeImpact = impact;
  document.querySelectorAll('.pill-imp').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  _apply(); _syncURL();
}
function onSearch(val) {
  _searchQuery = val;
  const clr = document.getElementById('search-clear');
  if (clr) clr.classList.toggle('visible', val.length > 0);
  _apply(); _syncURL();
}
function clearSearch() {
  const box = document.getElementById('search-input');
  if (box) box.value = '';
  onSearch('');
}
function _syncURL() {
  const url = new URL(window.location);
  if (_activeSource !== 'all') url.searchParams.set('source', _activeSource); else url.searchParams.delete('source');
  if (_activeImpact !== 'all') url.searchParams.set('impact', _activeImpact); else url.searchParams.delete('impact');
  if (_searchQuery.trim()) url.searchParams.set('q', _searchQuery.trim()); else url.searchParams.delete('q');
  history.replaceState(null, '', url);
}
function _restoreFromURL() {
  const params = new URLSearchParams(window.location.search);
  const src = params.get('source'), imp = params.get('impact'), q = params.get('q');
  if (src) { _activeSource = src; document.querySelectorAll('.pill-src').forEach(b => b.classList.toggle('active', b.dataset.val === src)); }
  if (imp) { _activeImpact = imp; document.querySelectorAll('.pill-imp').forEach(b => b.classList.toggle('active', b.dataset.val === imp)); }
  if (q) { _searchQuery = q; const box = document.getElementById('search-input'); if (box) box.value = q; }
  if (src || imp || q) _apply();
}

/* impact group toggle */
function toggleGroup(el) {
  const body = el.parentElement.querySelector('.ig-body');
  const arrow = el.querySelector('.ig-toggle');
  if (body.classList.contains('collapsed')) {
    body.classList.remove('collapsed');
    arrow.textContent = '▼';
  } else {
    body.classList.add('collapsed');
    arrow.textContent = '▶';
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const box = document.getElementById('search-input');
  if (box) box.addEventListener('input', e => onSearch(e.target.value));
  document.addEventListener('keydown', e => {
    if (e.key === '/' && document.activeElement !== box) { e.preventDefault(); if (box) box.focus(); }
    if (e.key === 'Escape' && document.activeElement === box) { clearSearch(); if (box) box.blur(); }
  });
  _restoreFromURL();
});

/* ── Q&A chat ── */
let _chatOpen = false;
function toggleChat() {
  _chatOpen = !_chatOpen;
  document.getElementById('chat-panel').classList.toggle('open', _chatOpen);
  document.getElementById('chat-toggle').classList.toggle('active', _chatOpen);
  if (_chatOpen) document.getElementById('chat-input').focus();
}
async function sendChat() {
  const input = document.getElementById('chat-input');
  const q = input.value.trim();
  if (!q) return;
  const msgs = document.getElementById('chat-messages');
  msgs.innerHTML += '<div class="chat-msg user">' + q.replace(/</g,'&lt;') + '</div>';
  input.value = '';
  msgs.scrollTop = msgs.scrollHeight;
  const loadId = 'load-' + Date.now();
  msgs.innerHTML += '<div class="chat-msg ai" id="' + loadId + '">...</div>';
  msgs.scrollTop = msgs.scrollHeight;
  try {
    const params = new URLSearchParams(window.location.search);
    const resp = await fetch('/api/qa', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({question: q, date: params.get('date') || ''})
    });
    const data = await resp.json();
    const el = document.getElementById(loadId);
    if (el) el.innerHTML = (data.answer || '').replace(/\\n/g,'<br>').replace(/</g,'&lt;').replace(/&lt;br>/g,'<br>');
  } catch (e) {
    const el = document.getElementById(loadId);
    if (el) el.textContent = 'Error';
  }
  msgs.scrollTop = msgs.scrollHeight;
}
document.addEventListener('keydown', e => {
  if (e.target.id === 'chat-input' && e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); }
});

/* ── Feedback ── */
async function sendFeedback(btn, title, feedback) {
  btn.classList.add('sent');
  const row = btn.parentElement;
  row.querySelectorAll('.fb-btn').forEach(b => {
    b.classList.remove('active-useful', 'active-not-useful', 'sent');
  });
  btn.classList.add(feedback === 'useful' ? 'active-useful' : 'active-not-useful');
  btn.classList.add('sent');
  try {
    await fetch('/api/feedback', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({title: title, feedback: feedback})
    });
  } catch(e) { console.error('feedback error', e); }
}

/* ── Keyboard navigation ── */
let _focusIdx = -1;
function _getVisibleCards() {
  return [...document.querySelectorAll('.card:not(.hidden)')];
}
function _focusCard(idx) {
  const cards = _getVisibleCards();
  if (idx < 0 || idx >= cards.length) return;
  _focusIdx = idx;
  cards[idx].scrollIntoView({behavior: 'smooth', block: 'center'});
  cards.forEach(c => c.style.outline = 'none');
  cards[idx].style.outline = '2px solid var(--accent)';
}
document.addEventListener('keydown', e => {
  if (document.activeElement.tagName === 'INPUT' || document.activeElement.tagName === 'TEXTAREA') return;
  if (e.key === 'j') { e.preventDefault(); _focusCard(_focusIdx + 1); }
  if (e.key === 'k') { e.preventDefault(); _focusCard(_focusIdx - 1); }
  if (e.key === 'o' && _focusIdx >= 0) {
    e.preventDefault();
    const cards = _getVisibleCards();
    const det = cards[_focusIdx]?.querySelector('details');
    if (det) det.open = !det.open;
  }
});

/* ── Theme & Font Size ── */
function setTheme(t) {
  document.documentElement.setAttribute('data-theme', t);
  localStorage.setItem('digest-theme', t);
  document.querySelectorAll('.theme-btn').forEach(b => b.classList.toggle('active', b.dataset.theme === t));
}
function setFontSize(s) {
  document.documentElement.setAttribute('data-fontsize', s);
  localStorage.setItem('digest-fontsize', s);
  document.querySelectorAll('.fontsize-btn').forEach(b => b.classList.toggle('active', b.dataset.fontsize === s));
}
(function() {
  const t = localStorage.getItem('digest-theme') || 'dark';
  const s = localStorage.getItem('digest-fontsize') || 'medium';
  document.documentElement.setAttribute('data-theme', t);
  document.documentElement.setAttribute('data-fontsize', s);
  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.theme-btn').forEach(b => b.classList.toggle('active', b.dataset.theme === t));
    document.querySelectorAll('.fontsize-btn').forEach(b => b.classList.toggle('active', b.dataset.fontsize === s));
  });
})();
"""

# ── 파서 ──────────────────────────────────────────────────────────────────────

def _impact_class(impact_str: str) -> str:
    if "🔴" in impact_str:
        return "red"
    if "🟡" in impact_str:
        return "yellow"
    return "green"


def parse_big_picture(md_text: str) -> Optional[dict]:
    bp_match = re.search(
        r"## 🔭 오늘의 Big Picture\n(.*?)(?:\n---|\n## )",
        md_text, re.DOTALL,
    )
    if not bp_match:
        return None
    bp_text = bp_match.group(1)
    oneliner_match = re.search(r"\*\*(.+?)\*\*", bp_text)
    one_liner = oneliner_match.group(1) if oneliner_match else ""
    themes = []
    for m in re.finditer(
        r"\*\*(.+?)\*\*(?: · 관련 기사: ([\d# ]+))?\n\n(.+?)(?=\n\n\*\*|\n\n>|\Z)",
        bp_text, re.DOTALL,
    ):
        themes.append({"title": m.group(1), "refs": m.group(2).strip() if m.group(2) else "", "desc": m.group(3).strip()})
    tension_match = re.search(r"> ⚡ \*\*주목할 구도\*\*: (.+)", bp_text)
    tension = tension_match.group(1).strip() if tension_match else ""
    return {"one_liner": one_liner, "themes": themes, "tension": tension}


def parse_trend(md_text: str) -> Optional[dict]:
    trend_match = re.search(
        r"## 📈 이번 주 트렌드\n(.*?)(?:\n---|\n## )",
        md_text, re.DOTALL,
    )
    if not trend_match:
        return None
    t = trend_match.group(1)
    summary_match = re.search(r"^([^|#\n].+)", t, re.MULTILINE)
    summary = summary_match.group(1).strip() if summary_match else ""

    def _parse_row(label: str) -> list:
        m = re.search(rf"\| {re.escape(label)} \| (.+?) \|", t)
        return [x.strip() for x in m.group(1).split(",") if x.strip()] if m else []

    rising = _parse_row("🆕 부상")
    sustained = _parse_row("🔄 지속")
    kw_match = re.search(r"\| 🔑 핵심 키워드 \| (.+?) \|", t)
    keywords = [x.strip() for x in kw_match.group(1).split("·") if x.strip()] if kw_match else []
    return {"summary": summary, "rising": rising, "sustained": sustained, "keywords": keywords}


def load_digest(date_str: str) -> dict:
    json_path = DIGESTS_DIR / f"{date_str}.json"
    if json_path.exists():
        data = json.loads(json_path.read_text(encoding="utf-8"))
        for a in data.get("articles", []):
            pub = a.get("published", "")
            if pub and "T" in str(pub):
                try:
                    dt = datetime.fromisoformat(pub)
                    a["published"] = dt.strftime("%m/%d %H:%M")
                except ValueError:
                    pass
        return data
    md_path = DIGESTS_DIR / f"{date_str}.md"
    if md_path.exists():
        return parse_digest(md_path.read_text(encoding="utf-8"))
    return {"date": date_str, "articles": [], "meta": {}}


def parse_digest(md_text: str) -> dict:
    date_match = re.search(r"# AI Daily Digest - (\d{4}-\d{2}-\d{2})", md_text)
    result: dict = {
        "date": date_match.group(1) if date_match else "",
        "articles": [],
        "meta": {},
        "big_picture": parse_big_picture(md_text),
        "trend": parse_trend(md_text),
    }
    for block in re.split(r"\n### \d+\.", md_text)[1:]:
        a = _parse_article_block(block)
        if a:
            result["articles"].append(a)
    meta_match = re.search(r"## 📊 수집 메타데이터\n(.*?)(?:\n##|\Z)", md_text, re.DOTALL)
    if meta_match:
        for row in re.findall(r"\| ([^|]+) \| ([^|]+) \|", meta_match.group(1)):
            result["meta"][row[0].strip()] = row[1].strip()
    return result


def _parse_article_block(block: str) -> Optional[dict]:
    lines = block.strip().splitlines()
    if not lines:
        return None
    title = lines[0].strip()
    meta_line = next((l for l in lines if "**출처**" in l), "")
    source = re.search(r"\*\*출처\*\*: ([^|]+)", meta_line)
    rel = re.search(r"\*\*관련도\*\*: ([0-9.]+)", meta_line)
    pri = re.search(r"\*\*우선순위\*\*: (\w+)", meta_line)
    pub = re.search(r"\*\*발행\*\*: ([^|*\n]+)", meta_line)
    link = re.search(r"\[원문 링크\]\((.+?)\)", block)
    impact_level = ""
    action = ""
    for line in lines[1:5]:
        m = re.match(r"([🔴🟡🟢][^\|]+)\|(.*)", line)
        if m:
            impact_level = m.group(1).strip()
            action = m.group(2).strip()
            break
        if re.match(r"[🔴🟡🟢]", line):
            impact_level = line.strip()
            break
    summary_lines, key_points = [], []
    significance = ""
    in_summary = in_kp = False
    for line in lines[1:]:
        if "**출처**" in line:
            in_summary = True
            continue
        if line.startswith("> 💡 **시사점**:"):
            in_summary = False
            significance = line.replace("> 💡 **시사점**:", "").strip()
            continue
        if "**핵심 포인트:**" in line:
            in_summary, in_kp = False, True
            continue
        if line.startswith("[원문 링크]"):
            in_kp = False
            continue
        if in_summary and line.strip() and not line.startswith(">"):
            summary_lines.append(line.strip())
        if in_kp and line.startswith("- "):
            key_points.append(line[2:].strip())
    return {
        "title": title,
        "source": source.group(1).strip() if source else "",
        "relevance": float(rel.group(1)) if rel else 0.0,
        "priority": pri.group(1).strip() if pri else "medium",
        "published": pub.group(1).strip() if pub else "",
        "link": link.group(1) if link else "#",
        "impact_level": impact_level,
        "impact_class": _impact_class(impact_level) if impact_level else "green",
        "action": action,
        "summary": " ".join(summary_lines),
        "significance": significance,
        "key_points": key_points,
    }


# ── 렌더러 ────────────────────────────────────────────────────────────────────

_LAYOUT = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI Daily Digest</title>
<link rel="stylesheet" as="style" crossorigin href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<style>{style}</style>
</head>
<body>
<div class="layout">
  <nav class="sidebar">{sidebar}</nav>
  <main class="main">{content}</main>
</div>
<button id="chat-toggle" onclick="toggleChat()" title="AI Q&A">💬</button>
<div id="chat-panel">
  <div class="chat-header">AI Q&A</div>
  <div id="chat-messages"></div>
  <div class="chat-input-row">
    <input id="chat-input" placeholder="다이제스트에 대해 질문하세요..." autocomplete="off">
    <button class="chat-send" onclick="sendChat()">전송</button>
  </div>
</div>
<script>{js}</script>
</body>
</html>"""


_CATEGORY_LABELS = {
    "모델출시": "모델", "연구": "논문", "오픈소스": "OSS",
    "비즈니스": "BIZ", "안전규제": "규제", "도구": "도구",
}


def render_card(idx: int, a: dict) -> str:
    ic = a.get("impact_class", "green")
    src_e = html.escape(a.get("source", ""))
    title_e = html.escape(a.get("title", ""))
    title_js = title_e.replace("'", "\\'")
    link_e = html.escape(a.get("link", "#"))
    summary_e = html.escape(a.get("summary", ""))

    # Row 1: category + source + time
    cat = a.get("category", "")
    cat_label = _CATEGORY_LABELS.get(cat, cat)
    cat_html = f'<span class="card-category">{html.escape(cat_label)}</span>' if cat_label else ""

    time_display = a.get("freshness") or a.get("published", "")
    time_html = f'<span class="card-time">{html.escape(str(time_display))}</span>' if time_display else ""

    # TL;DR or summary preview
    tldr = a.get("tldr", "")
    tldr_text = tldr if tldr else (a.get("summary", "")[:80] + ("..." if len(a.get("summary", "")) > 80 else ""))
    tldr_html = f'<div class="card-tldr">{html.escape(tldr_text)}</div>' if tldr_text else ""

    # Action preview for red/yellow
    action_preview = ""
    if a.get("action") and ic in ("red", "yellow"):
        act = a["action"]
        if len(act) > 60:
            act = act[:60] + "..."
        action_preview = f'<div class="card-action-preview">→ {html.escape(act)}</div>'

    # Expanded body parts
    action_html = ""
    if a.get("action"):
        action_html = f'<div class="card-action-box">→ {html.escape(a["action"])}</div>'

    sig_html = ""
    if a.get("significance"):
        sig_html = f'<div class="card-significance">{html.escape(a["significance"])}</div>'

    kp_html = ""
    if a.get("key_points"):
        items = "".join(f"<li>{html.escape(p)}</li>" for p in a["key_points"])
        kp_html = f'<ul class="keypoints">{items}</ul>'

    # Confidence
    conf_html = ""
    conf = a.get("confidence")
    if conf:
        conf_map = {"confirmed": ("confirmed", "교차확인"), "conflicting": ("conflicting", "불일치"), "single_source": ("single", "단일소스")}
        cls, label = conf_map.get(conf, ("single", conf))
        conf_html = f'<span class="badge-conf {cls}">{label}</span>'

    # Deep Dive
    dd_html = ""
    dd = a.get("deep_dive")
    if dd:
        parts = []
        for key, icon in [("background", "배경"), ("innovation", "혁신"), ("practical_impact", "실무영향"), ("risk_or_limitation", "주의점")]:
            if dd.get(key):
                parts.append(f'<div class="dd-section"><strong>{icon}</strong><p>{html.escape(str(dd[key]))}</p></div>')
        if dd.get("related_context"):
            rc = dd["related_context"]
            if isinstance(rc, list):
                rc_html = "".join(f"<li>{html.escape(str(item))}</li>" for item in rc)
                parts.append(f'<div class="dd-section"><strong>관련</strong><ul>{rc_html}</ul></div>')
            else:
                parts.append(f'<div class="dd-section"><strong>관련</strong><p>{html.escape(str(rc))}</p></div>')
        if parts:
            dd_html = f'<div class="deep-dive"><h4>Deep Dive</h4>{"".join(parts)}</div>'

    # Analyst opinions
    analyst_html = ""
    opinions = a.get("analyst_opinions", [])
    if opinions:
        op_items = ""
        for op in opinions:
            persona = html.escape(op.get("persona", ""))
            perspective = html.escape(op.get("perspective", ""))
            if persona and perspective:
                op_items += f'<div class="analyst-opinion"><strong>{persona}</strong>: {perspective}</div>'
        if op_items:
            analyst_html = f'<div class="analyst-section"><h4>다관점 분석</h4>{op_items}</div>'

    rel_pct = int(a.get("relevance", 0) * 100)
    score_str = ""
    if a.get("score") and int(a["score"]) > 0:
        score_str = f' · ▲{a["score"]}'

    open_attr = " open" if ic == "red" else ""

    return f"""
<div class="card impact-{ic}" data-source="{src_e}" data-impact="{ic}" data-title="{title_e}" data-summary="{summary_e}">
  <details{open_attr}>
    <summary>
      <div class="card-row1">
        {cat_html}
        <span class="card-source">{src_e}</span>
        {conf_html}
        {time_html}
      </div>
      <div class="card-title"><a href="{link_e}" target="_blank" onclick="event.stopPropagation()">{title_e}</a></div>
      {tldr_html}
      {action_preview}
      <div class="card-expand-hint">상세 보기</div>
    </summary>
    <div class="card-body">
      {action_html}
      <p class="card-summary">{summary_e}</p>
      {sig_html}
      {kp_html}
      {dd_html}
      {analyst_html}
      <div class="card-footer">
        <a class="link-btn" href="{link_e}" target="_blank">원문</a>
        <div class="card-feedback">
          <button class="fb-btn" onclick="sendFeedback(this,'{title_js}','useful')">👍</button>
          <button class="fb-btn" onclick="sendFeedback(this,'{title_js}','not_useful')">👎</button>
        </div>
        <span class="card-meta-footer">관련도 {rel_pct}%{score_str}</span>
      </div>
    </div>
  </details>
</div>"""


def render_daily(parsed: dict) -> str:
    articles = parsed.get("articles", [])
    date_str = parsed.get("date", "")
    meta = parsed.get("meta", {})

    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        date_fmt = dt.strftime("%Y년 %m월 %d일")
    except Exception:
        date_fmt = date_str

    # Stats
    ic_count = {"red": 0, "yellow": 0, "green": 0}
    for a in articles:
        ic_count[a.get("impact_class", "green")] += 1
    sources = sorted({a.get("source", "") for a in articles})

    stats_html = f"""
    <div class="dashboard-stats">
      <span class="ds-item"><span class="ds-num">{len(articles)}</span>건</span>
      <span class="ds-item"><span class="ds-num">{len(sources)}</span> 소스</span>
      <span class="ds-item"><span class="ds-num red">{ic_count['red']}</span> 즉시</span>
      <span class="ds-item"><span class="ds-num ylw">{ic_count['yellow']}</span> 주시</span>
      <span class="ds-item"><span class="ds-num grn">{ic_count['green']}</span> 참고</span>
    </div>"""

    # Brief strip: Big Picture one-liner + themes + trend chips
    bp = parsed.get("big_picture")
    trend = parsed.get("trend")
    brief_html = ""

    has_brief = (bp and bp.get("one_liner")) or (trend and (trend.get("rising") or trend.get("sustained")))
    if has_brief:
        oneliner = ""
        if bp and bp.get("one_liner"):
            oneliner = f'<div class="brief-oneliner">{html.escape(bp["one_liner"])}</div>'

        # Theme tags
        theme_tags = ""
        if bp and bp.get("themes"):
            tags = "".join(f'<span class="brief-theme">{html.escape(t["title"])}</span>' for t in bp["themes"])
            theme_tags = f'<div class="brief-themes">{tags}</div>'

        # Trend chips
        trend_chips = ""
        if trend:
            chips = ""
            for kw in trend.get("rising", []):
                chips += f'<span class="brief-chip rising">↑ {html.escape(kw)}</span>'
            for kw in trend.get("sustained", []):
                chips += f'<span class="brief-chip sustained">{html.escape(kw)}</span>'
            if chips:
                trend_chips = f'<div class="brief-trend-row">트렌드 {chips}</div>'

        # Collapsible detail (themes + tension)
        detail_html = ""
        if bp and (bp.get("themes") or bp.get("tension")):
            detail_body = ""
            for t in bp.get("themes", []):
                desc = html.escape(t.get("description") or t.get("desc", ""))
                detail_body += f'<div class="bp-theme-card"><div class="bp-theme-title">{html.escape(t["title"])}</div><div class="bp-theme-desc">{desc}</div></div>'
            if bp.get("tension"):
                detail_body += f'<div class="bp-tension">⚡ {html.escape(bp["tension"])}</div>'
            detail_html = f'<details class="brief-detail"><summary>Big Picture 상세</summary><div class="brief-detail-body">{detail_body}</div></details>'

        brief_html = f'<div class="brief-strip">{oneliner}{theme_tags}{trend_chips}{detail_html}</div>'

    # Impact heat-map by category
    cat_counts: dict[str, int] = {}
    for a in articles:
        cat = a.get("category", "기타")
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
    if cat_counts:
        max_cat = max(cat_counts.values()) if cat_counts else 1
        heatmap_cells = ""
        for cat, cnt in sorted(cat_counts.items(), key=lambda x: -x[1]):
            level = "hot" if cnt >= max_cat * 0.7 else ("warm" if cnt >= max_cat * 0.3 else "cool")
            heatmap_cells += f'<span class="heatmap-cell {level}">{html.escape(cat)} {cnt}</span>'
        heatmap_html = f'<div class="heatmap-row">{heatmap_cells}</div>'
    else:
        heatmap_html = ""

    dashboard = f"""
<div class="dashboard">
  <div class="dashboard-top">
    <div><span class="dashboard-title">AI Daily Digest</span> <span class="dashboard-date">{date_fmt}</span></div>
    {stats_html}
  </div>
  {brief_html}
  {heatmap_html}
</div>"""

    # Delta section (어제 대비 변화)
    delta = parsed.get("delta")
    delta_html = ""
    if delta:
        delta_body = ""
        if delta.get("summary"):
            delta_body += f'<div class="delta-summary">{html.escape(delta["summary"])}</div>'
        tags = ""
        for t in delta.get("new_topics", []):
            tags += f'<span class="delta-tag new">🆕 {html.escape(t)}</span>'
        for t in delta.get("rising_topics", []):
            tags += f'<span class="delta-tag rising">📈 {html.escape(t)}</span>'
        for t in delta.get("gone_topics", []):
            tags += f'<span class="delta-tag gone">📉 {html.escape(t)}</span>'
        if tags:
            delta_body += f'<div class="delta-tags">{tags}</div>'
        if delta_body:
            delta_html = f'<div class="delta-strip"><div class="delta-title">🔄 어제 대비 변화</div>{delta_body}</div>'

    # Failed feeds banner
    failed_feeds = meta.get("failed_feeds", [])
    failed_html = ""
    if failed_feeds and isinstance(failed_feeds, list) and len(failed_feeds) > 0:
        feeds_str = ", ".join(str(f) for f in failed_feeds)
        failed_html = f'<div class="failed-banner">⚠️ 수집 실패: {html.escape(feeds_str)}</div>'

    # Toolbar
    src_pills = '<button class="pill pill-src active" data-val="all" onclick="filterSource(\'all\',this)">전체</button>'
    for src in sources:
        src_pills += f'<button class="pill pill-src" data-val="{html.escape(src)}" onclick="filterSource(\'{html.escape(src)}\',this)">{html.escape(src)}</button>'

    toolbar = f"""
<div class="toolbar">
  <div class="toolbar-inner">
    <div class="search-wrap">
      <input id="search-input" class="search-box" type="text" placeholder="검색...">
      <button id="search-clear" class="search-clear" onclick="clearSearch()">×</button>
    </div>
    <div class="filter-pills">
      <button class="pill pill-imp p-red active" data-val="all" onclick="filterImpact('all',this)">전체</button>
      <button class="pill pill-imp p-red" data-val="red" onclick="filterImpact('red',this)">즉시 {ic_count['red']}</button>
      <button class="pill pill-imp p-ylw" data-val="yellow" onclick="filterImpact('yellow',this)">주시 {ic_count['yellow']}</button>
      <button class="pill pill-imp p-grn" data-val="green" onclick="filterImpact('green',this)">참고 {ic_count['green']}</button>
    </div>
    <span id="result-count">{len(articles)}건</span>
  </div>
  <div style="display:flex;gap:3px;flex-wrap:wrap;margin-top:6px">{src_pills}</div>
</div>"""

    # Group articles by impact
    groups = [
        ("red", "즉시 확인", [a for a in articles if a.get("impact_class") == "red"]),
        ("yellow", "주시", [a for a in articles if a.get("impact_class") == "yellow"]),
        ("green", "참고", [a for a in articles if a.get("impact_class") == "green"]),
    ]

    idx = 0
    groups_html = ""
    for ic, label, group_articles in groups:
        if not group_articles:
            continue
        cards = ""
        for a in group_articles:
            idx += 1
            cards += render_card(idx, a)

        collapsed = ' collapsed' if ic == 'green' and len(group_articles) > 5 else ''
        arrow = '▶' if collapsed else '▼'
        groups_html += f"""
<div class="impact-group">
  <div class="ig-header" onclick="toggleGroup(this)">
    <span class="ig-dot {ic}"></span>
    <span class="ig-title">{label}</span>
    <span class="ig-count">{len(group_articles)}건</span>
    <span class="ig-toggle">{arrow}</span>
  </div>
  <div class="ig-body{collapsed}">{cards}</div>
</div>"""

    # Meta
    meta_rows = "".join(
        f"<tr><td>{html.escape(str(k))}</td><td>{html.escape(str(v))}</td></tr>"
        for k, v in meta.items()
    )
    meta_html = f"""
<details class="meta-details">
  <summary>수집 메타데이터</summary>
  <table class="meta-table"><tbody>{meta_rows}</tbody></table>
</details>""" if meta else ""

    return f"""
{dashboard}
{delta_html}
{failed_html}
{toolbar}
{groups_html}
<div id="no-results" class="no-results"><h3>검색 결과 없음</h3><p>다른 검색어나 필터를 시도해 보세요.</p></div>
{meta_html}"""


def render_weekly(dates: list) -> str:
    week_dates = dates[:7]
    all_articles_by_date: dict = {}
    all_sources: Counter = Counter()
    total = 0

    for d in week_dates:
        parsed = load_digest(d)
        if parsed.get("articles"):
            all_articles_by_date[d] = parsed["articles"]
            for a in parsed["articles"]:
                all_sources[a.get("source", "")] += 1
            total += len(parsed["articles"])

    avg_per_day = round(total / len(week_dates), 1) if week_dates else 0
    impact_total = {"red": 0, "yellow": 0, "green": 0}
    for arts in all_articles_by_date.values():
        for a in arts:
            impact_total[a.get("impact_class", "green")] += 1

    stats = f"""
<div class="dashboard">
  <div class="dashboard-top">
    <div><span class="dashboard-title">주간 리포트</span> <span class="dashboard-date">최근 {len(week_dates)}일</span></div>
    <div class="dashboard-stats">
      <span class="ds-item"><span class="ds-num">{total}</span>건</span>
      <span class="ds-item"><span class="ds-num">{avg_per_day}</span>/일</span>
      <span class="ds-item"><span class="ds-num red">{impact_total['red']}</span> 즉시</span>
      <span class="ds-item"><span class="ds-num ylw">{impact_total['yellow']}</span> 주시</span>
    </div>
  </div>
</div>"""

    # Bar chart
    max_count = max((len(all_articles_by_date.get(d, [])) for d in week_dates), default=1) or 1
    bars = ""
    for d in week_dates:
        cnt = len(all_articles_by_date.get(d, []))
        pct = int(cnt / max_count * 100)
        try:
            dt = datetime.strptime(d, "%Y-%m-%d")
            day_label = dt.strftime("%m/%d")
        except Exception:
            day_label = d[-5:]
        rc = sum(1 for a in all_articles_by_date.get(d, []) if a.get("impact_class") == "red")
        yc = sum(1 for a in all_articles_by_date.get(d, []) if a.get("impact_class") == "yellow")
        r_pct = int(rc / cnt * 100) if cnt else 0
        y_pct = int(yc / cnt * 100) if cnt else 0
        gradient = f"linear-gradient(90deg, var(--red) {r_pct}%, var(--ylw) {r_pct}% {r_pct+y_pct}%, var(--grn) {r_pct+y_pct}%)"
        bars += f'<div class="chart-row"><span class="chart-label">{day_label}</span><div class="chart-bar-bg"><div class="chart-bar" style="width:{pct}%;background:{gradient}"></div></div><span class="chart-count">{cnt}</span></div>'

    chart_html = f'<div class="week-chart"><div class="chart-title">일별 기사 수</div>{bars}</div>'

    # Top 5 highlights
    all_flat = []
    for d in week_dates:
        for a in all_articles_by_date.get(d, []):
            a_copy = dict(a)
            a_copy["_date"] = d
            all_flat.append(a_copy)
    all_flat.sort(key=lambda x: (x.get("impact_score", 1), x.get("relevance", 0)), reverse=True)
    top5 = all_flat[:5]

    highlights_html = ""
    if top5:
        items_html = ""
        for rank, a in enumerate(top5, 1):
            try:
                dt = datetime.strptime(a["_date"], "%Y-%m-%d")
                d_label = dt.strftime("%m/%d")
            except Exception:
                d_label = a["_date"]
            items_html += f"""
<div class="week-highlight-item">
  <span class="week-highlight-rank">{rank}</span>
  <div class="week-highlight-body">
    <div class="week-highlight-title"><a href="{html.escape(a.get('link', '#'))}" target="_blank">{html.escape(a.get('title', ''))}</a></div>
    <div class="week-highlight-meta">{html.escape(a.get('source', ''))} · {d_label} · 관련도 {int(a.get('relevance', 0) * 100)}%</div>
  </div>
</div>"""
        highlights_html = f'<div class="week-highlights"><div class="week-highlights-title">Top 5</div>{items_html}</div>'

    # Daily sections
    sections = ""
    for d in week_dates:
        day_articles = all_articles_by_date.get(d, [])
        try:
            dt = datetime.strptime(d, "%Y-%m-%d")
            date_fmt = dt.strftime("%m/%d (%a)")
        except Exception:
            date_fmt = d
        cards = ""
        for a in day_articles:
            ic = a.get("impact_class", "green")
            cards += f"""
<div class="week-mini-card impact-{ic}">
  <div class="week-mini-title"><a href="{html.escape(a.get('link', '#'))}" target="_blank">{html.escape(a.get('title', ''))}</a></div>
  <div class="week-mini-meta">{html.escape(a.get('source', ''))} · {int(a.get('relevance', 0) * 100)}%</div>
</div>"""
        no_art = '<p style="font-size:var(--fs-xs);color:var(--txt-lo)">기사 없음</p>'
        sections += f"""
<div class="week-section">
  <div class="week-section-header">
    <span class="week-date-label">{date_fmt}</span>
    <span class="week-count-badge">{len(day_articles)}건</span>
  </div>
  {cards if cards else no_art}
</div>"""

    return f"{stats}{highlights_html}{chart_html}{sections}"


# ── 수집 상태 뷰 ──────────────────────────────────────────────────────────────

def _load_daily_stats() -> list[dict]:
    """collection_health.json + 과거 digest JSON meta를 합쳐 일별 통계를 반환한다."""
    daily: dict[str, dict] = {}

    # 1) 과거 digest JSON에서 meta 추출
    for f in sorted(DIGESTS_DIR.glob("202*.json")):
        if f.stem == "collection_health":
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        meta = data.get("meta", {})
        articles = data.get("articles", [])
        sources = Counter(a.get("source", "") for a in articles)
        daily[f.stem] = {
            "date": f.stem,
            "rss": meta.get("rss_count", 0),
            "hn": meta.get("hn_count", 0),
            "arxiv": meta.get("arxiv_count", 0),
            "reddit": meta.get("reddit_count", 0),
            "total_collected": meta.get("total_collected", len(articles)),
            "seen_removed": meta.get("seen_removed", 0),
            "failed_feeds": meta.get("failed_feeds", []),
            "final_articles": len(articles),
            "sources": dict(sources),
        }

    # 2) collection_health.json으로 최신 데이터 보강/덮어쓰기
    health_path = DIGESTS_DIR / "collection_health.json"
    if health_path.exists():
        try:
            history = json.loads(health_path.read_text(encoding="utf-8"))
            if not isinstance(history, list):
                history = [history]
            for h in history:
                d = h.get("date", "")
                if not d:
                    continue
                src = h.get("sources", {})
                rss = src.get("rss", {})
                daily[d] = {
                    "date": d,
                    "rss": rss.get("articles", 0),
                    "hn": src.get("hacker_news", {}).get("articles", 0),
                    "arxiv": src.get("arxiv", {}).get("articles", 0),
                    "reddit": src.get("reddit", {}).get("articles", 0),
                    "total_collected": h.get("summary", {}).get("total_articles", 0),
                    "seen_removed": h.get("summary", {}).get("seen_removed", 0),
                    "failed_feeds": rss.get("failed_list", []),
                    "rss_total_feeds": rss.get("total_feeds", 0),
                    "rss_success": rss.get("success", 0),
                    "per_feed": rss.get("per_feed", {}),
                    "zero_feeds": rss.get("zero_article_feeds", []),
                    "final_articles": daily.get(d, {}).get("final_articles", h.get("summary", {}).get("total_articles", 0)),
                    "sources": daily.get(d, {}).get("sources", {}),
                }
        except Exception:
            pass

    return [daily[k] for k in sorted(daily.keys())]


def render_health() -> str:
    """수집 상태 대시보드를 렌더링한다."""
    all_days = _load_daily_stats()
    if not all_days:
        return '<div class="empty"><h2>수집 상태 데이터 없음</h2><p>파이프라인을 실행하면 수집 상태가 기록됩니다.</p></div>'

    latest = all_days[-1]
    rss_count = latest.get("rss", 0)
    hn_count = latest.get("hn", 0)
    arxiv_count = latest.get("arxiv", 0)
    reddit_count = latest.get("reddit", 0)
    total_feeds = latest.get("rss_total_feeds", 0)
    rss_ok = latest.get("rss_success", total_feeds - len(latest.get("failed_feeds", [])))
    health_pct = int(rss_ok / total_feeds * 100) if total_feeds else 100
    health_color = "grn" if health_pct >= 90 else ("ylw" if health_pct >= 70 else "red")

    # ── 1. 오버뷰 헤더 ──
    overview = f"""
<div class="dashboard">
  <div class="dashboard-top">
    <div><span class="dashboard-title">수집 상태</span> <span class="dashboard-date">{html.escape(latest['date'])}</span></div>
    <div class="dashboard-stats">
      <span class="ds-item"><span class="ds-num">{latest.get('total_collected', 0)}</span>건 수집</span>
      <span class="ds-item"><span class="ds-num">{latest.get('seen_removed', 0)}</span>건 중복제거</span>
      <span class="ds-item"><span class="ds-num">{latest.get('final_articles', 0)}</span>건 최종</span>
      <span class="ds-item"><span class="ds-num {health_color}">{health_pct}%</span> 피드 OK</span>
    </div>
  </div>
</div>"""

    # ── 2. 소스별 카드 ──
    source_cards = f"""
<div class="health-grid">
  <div class="health-card"><div class="health-card-title">RSS</div>
    <div class="health-stat">{rss_count}<span class="health-stat-sub">개</span></div>
    <div class="health-stat-detail">{rss_ok}/{total_feeds} 피드 성공</div></div>
  <div class="health-card"><div class="health-card-title">Hacker News</div>
    <div class="health-stat">{hn_count}<span class="health-stat-sub">개</span></div></div>
  <div class="health-card"><div class="health-card-title">arXiv</div>
    <div class="health-stat">{arxiv_count}<span class="health-stat-sub">개</span></div></div>
  <div class="health-card"><div class="health-card-title">Reddit</div>
    <div class="health-stat">{reddit_count}<span class="health-stat-sub">개</span></div></div>
</div>"""

    # ── 3. 일별 소스별 추이 (스택 바 차트) ──
    max_total = max((d.get("rss", 0) + d.get("hn", 0) + d.get("arxiv", 0) + d.get("reddit", 0)) for d in all_days) or 1
    trend_rows = ""
    for day in all_days:
        d = day["date"]
        try:
            dt = datetime.strptime(d, "%Y-%m-%d")
            d_label = f"{dt.month}/{dt.day}"
        except Exception:
            d_label = d
        r, h, a, rd = day.get("rss", 0), day.get("hn", 0), day.get("arxiv", 0), day.get("reddit", 0)
        day_total = r + h + a + rd
        pct_r = r / max_total * 100
        pct_h = h / max_total * 100
        pct_a = a / max_total * 100
        pct_rd = rd / max_total * 100
        fails = day.get("failed_feeds", [])
        fail_badge = f' <span class="health-fail-badge">{len(fails)}f</span>' if fails else ""
        final = day.get("final_articles", "?")
        trend_rows += f"""<div class="chart-row">
  <span class="chart-label">{d_label}</span>
  <div class="chart-bar-bg">
    <div class="chart-bar-stack" style="width:{pct_r}%;background:var(--accent)" title="RSS {r}"></div><div class="chart-bar-stack" style="width:{pct_h}%;background:var(--ylw)" title="HN {h}"></div><div class="chart-bar-stack" style="width:{pct_a}%;background:var(--purple)" title="arXiv {a}"></div><div class="chart-bar-stack" style="width:{pct_rd}%;background:var(--grn)" title="Reddit {rd}"></div>
  </div>
  <span class="chart-count">{day_total} &rarr; {final}{fail_badge}</span>
</div>"""

    legend = """<div class="chart-legend">
  <span class="legend-item"><span class="legend-dot" style="background:var(--accent)"></span>RSS</span>
  <span class="legend-item"><span class="legend-dot" style="background:var(--ylw)"></span>HN</span>
  <span class="legend-item"><span class="legend-dot" style="background:var(--purple)"></span>arXiv</span>
  <span class="legend-item"><span class="legend-dot" style="background:var(--grn)"></span>Reddit</span>
</div>"""

    trend_chart = f"""
<div class="health-section">
  <h3 class="health-section-title">일별 소스별 수집 추이</h3>
  {legend}
  <div class="week-chart">{trend_rows}</div>
</div>"""

    # ── 4. 일별 최종 기사 수 추이 ──
    max_final = max((d.get("final_articles", 0) for d in all_days), default=1) or 1
    final_rows = ""
    for day in all_days:
        d = day["date"]
        try:
            dt = datetime.strptime(d, "%Y-%m-%d")
            d_label = f"{dt.month}/{dt.day}"
        except Exception:
            d_label = d
        final = day.get("final_articles", 0)
        pct = final / max_final * 100
        final_rows += f'<div class="chart-row"><span class="chart-label">{d_label}</span><div class="chart-bar-bg"><div class="chart-bar" style="width:{pct}%;background:var(--accent)"></div></div><span class="chart-count">{final}건</span></div>'

    final_chart = f"""
<div class="health-section">
  <h3 class="health-section-title">일별 최종 다이제스트 기사 수</h3>
  <div class="week-chart">{final_rows}</div>
</div>"""

    # ── 5. RSS 피드별 상세 테이블 (최신일 기준) ──
    per_feed = latest.get("per_feed", {})
    failed_list = latest.get("failed_feeds", [])
    zero_list = latest.get("zero_feeds", [])

    feed_rows = ""
    for name, count in sorted(per_feed.items(), key=lambda x: -x[1]):
        bar_w = min(count * 5, 100)
        feed_rows += f'<tr><td class="feed-name">{html.escape(name)}</td><td class="feed-count">{count}</td><td class="feed-bar"><div class="feed-bar-fill" style="width:{bar_w}%"></div></td><td class="feed-status ok">OK</td></tr>'
    for name in zero_list:
        feed_rows += f'<tr><td class="feed-name">{html.escape(name)}</td><td class="feed-count">0</td><td class="feed-bar"></td><td class="feed-status warn">0건</td></tr>'
    for name in failed_list:
        feed_rows += f'<tr><td class="feed-name">{html.escape(name)}</td><td class="feed-count">-</td><td class="feed-bar"></td><td class="feed-status fail">실패</td></tr>'

    feed_table = f"""
<div class="health-section">
  <h3 class="health-section-title">RSS 피드별 현황 ({html.escape(latest['date'])})</h3>
  <table class="health-table">
    <thead><tr><th>피드</th><th>기사</th><th>비율</th><th>상태</th></tr></thead>
    <tbody>{feed_rows}</tbody>
  </table>
</div>"""

    # ── 6. 일별 상세 테이블 ──
    detail_rows = ""
    for day in reversed(all_days):
        d = day["date"]
        try:
            dt = datetime.strptime(d, "%Y-%m-%d")
            d_label = f"{dt.month}/{dt.day} ({['월','화','수','목','금','토','일'][dt.weekday()]})"
        except Exception:
            d_label = d
        fails = day.get("failed_feeds", [])
        fail_str = f'<span class="feed-status fail">{", ".join(html.escape(f) for f in fails)}</span>' if fails else '<span class="feed-status ok">-</span>'
        detail_rows += f"""<tr>
  <td>{d_label}</td>
  <td class="feed-count">{day.get('rss', 0)}</td>
  <td class="feed-count">{day.get('hn', 0)}</td>
  <td class="feed-count">{day.get('arxiv', 0)}</td>
  <td class="feed-count">{day.get('reddit', 0)}</td>
  <td class="feed-count" style="font-weight:700">{day.get('final_articles', 0)}</td>
  <td>{fail_str}</td>
</tr>"""

    detail_table = f"""
<div class="health-section">
  <h3 class="health-section-title">일별 수집 상세</h3>
  <table class="health-table">
    <thead><tr><th>날짜</th><th>RSS</th><th>HN</th><th>arXiv</th><th>Reddit</th><th>최종</th><th>실패 피드</th></tr></thead>
    <tbody>{detail_rows}</tbody>
  </table>
</div>"""

    return overview + source_cards + trend_chart + final_chart + detail_table + feed_table


# ── HTTP 핸들러 ────────────────────────────────────────────────────────────────

class DigestHandler(BaseHTTPRequestHandler):

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass

    _qa_agent = None

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        query = self.path[len(path) + 1:] if "?" in self.path else ""
        params = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        if path == "/":
            self._serve_index(params.get("date"), params.get("view"))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self) -> None:
        path = self.path.split("?")[0]
        if path == "/api/qa":
            self._handle_qa()
        elif path == "/api/feedback":
            self._handle_feedback()
        else:
            self.send_response(404)
            self.end_headers()

    def _handle_qa(self) -> None:
        import json as _json
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = _json.loads(self.rfile.read(length)) if length else {}
            question = body.get("question", "").strip()
            target_date = body.get("date", "").strip() or None
            if not question:
                self._json_response({"answer": "질문을 입력해주세요."})
                return
            if DigestHandler._qa_agent is None:
                from src.config import get_config
                from src.agents.qa_agent import QAAgent
                config = get_config()
                if "qa" not in config:
                    config["qa"] = {}
                config["qa"]["enabled"] = True
                DigestHandler._qa_agent = QAAgent(config)
            answer = DigestHandler._qa_agent.ask(question, target_date=target_date)
            self._json_response({"answer": answer})
        except Exception as e:
            self._json_response({"answer": f"오류: {e}"})

    def _handle_feedback(self) -> None:
        import json as _json
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = _json.loads(self.rfile.read(length)) if length else {}
            title = body.get("title", "")
            feedback = body.get("feedback", "")
            if title and feedback in ("useful", "not_useful"):
                try:
                    from src.config import get_config
                    from src.agents.personalization import PersonalizationAgent
                    config = get_config()
                    agent = PersonalizationAgent(config)
                    agent.record_feedback(title, feedback)
                except Exception as e:
                    logger.warning("feedback record failed: %s", e)
            self._json_response({"ok": True})
        except Exception as e:
            self._json_response({"error": str(e)})

    def _json_response(self, data: dict) -> None:
        import json as _json
        body = _json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _get_dates(self) -> list:
        if not DIGESTS_DIR.exists():
            return []
        md_dates = {f.stem for f in DIGESTS_DIR.glob("*.md") if not f.stem.startswith(".")}
        json_dates = {f.stem for f in DIGESTS_DIR.glob("*.json")
                      if not f.stem.startswith(".") and f.stem != "collection_health"}
        return sorted(md_dates | json_dates, reverse=True)

    def _build_sidebar(self, dates: list, selected_date: Optional[str], view: Optional[str]) -> str:
        today = datetime.now().date()
        yesterday = today - timedelta(days=1)

        weekly_active = "active" if view == "weekly" else ""
        sidebar = '<div class="sidebar-logo"><div class="logo-title">AI Digest</div><div class="logo-sub">Daily Briefing</div></div>'
        health_active = "active" if view == "health" else ""
        sidebar += '<div class="sidebar-section-label">뷰</div>'
        sidebar += f'<a href="/?view=weekly" class="{weekly_active}">주간 리포트</a>'
        sidebar += f'<a href="/?view=health" class="{health_active}">수집 상태</a>'
        sidebar += '<div class="sidebar-section-label">날짜별</div>'

        for i, d in enumerate(dates):
            active = "active" if (not view or view != "weekly") and (
                d == selected_date or (not selected_date and i == 0)
            ) else ""
            try:
                dt = datetime.strptime(d, "%Y-%m-%d").date()
                if dt == today:
                    label = f"오늘 ({dt.month}/{dt.day})"
                elif dt == yesterday:
                    label = f"어제 ({dt.month}/{dt.day})"
                else:
                    label = f"{dt.month}/{dt.day}"
            except Exception:
                label = d
            sidebar += f'<a href="/?date={d}" class="{active}"><span class="sidebar-date-label">{html.escape(label)}</span></a>\n'

        if not dates:
            sidebar += '<p style="font-size:11px;color:var(--txt-lo);padding:8px 10px">아직 없음</p>'

        sidebar += """
<div class="settings-panel">
  <div class="settings-label">테마</div>
  <div class="settings-row">
    <button class="theme-btn" data-theme="dark" onclick="setTheme('dark')">Dark</button>
    <button class="theme-btn" data-theme="light" onclick="setTheme('light')">Light</button>
    <button class="theme-btn" data-theme="dim" onclick="setTheme('dim')">Dim</button>
    <button class="theme-btn" data-theme="sepia" onclick="setTheme('sepia')">Sepia</button>
  </div>
  <div class="settings-label">글자 크기</div>
  <div class="settings-row">
    <button class="fontsize-btn" data-fontsize="small" onclick="setFontSize('small')">가</button>
    <button class="fontsize-btn" data-fontsize="medium" onclick="setFontSize('medium')">가</button>
    <button class="fontsize-btn" data-fontsize="large" onclick="setFontSize('large')">가</button>
  </div>
</div>"""
        return sidebar

    def _serve_index(self, selected_date: Optional[str], view: Optional[str]) -> None:
        dates = self._get_dates()
        sidebar = self._build_sidebar(dates, selected_date, view)

        if view == "weekly":
            content = render_weekly(dates)
        elif view == "health":
            content = render_health()
        else:
            target = selected_date or (dates[0] if dates else None)
            if target:
                parsed = load_digest(target)
                if parsed.get("articles") or parsed.get("big_picture"):
                    content = render_daily(parsed)
                else:
                    content = '<div class="empty"><h2>파일 없음</h2></div>'
            else:
                content = '<div class="empty"><h2>다이제스트가 없습니다</h2><p>python -m src.main 을 실행하세요.</p></div>'

        body = _LAYOUT.format(style=_STYLE, js=_JS, sidebar=sidebar, content=content).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)


# ── 진입점 ────────────────────────────────────────────────────────────────────

def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    server = HTTPServer(("", port), DigestHandler)
    print(f"뷰어 실행: http://localhost:{port}")
    print("종료: Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n종료됨")


if __name__ == "__main__":
    main()
