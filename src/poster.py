# -*- coding: utf-8 -*-
"""Renders the FinancePoster: a stacked-panel timeline of markets & money.

Design: 11 shared-x panels (2006-2026) on a dark background. Landmark
events appear as dashed vertical lines on the affected panels with a short
text box placed next to the line in the most relevant panel. Crisis periods
are softly shaded and labelled on top.
"""

import datetime
import math

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# ---------------------------------------------------------------------------
# look & feel
# ---------------------------------------------------------------------------
BG = "#0D1117"
PANEL_BG = "#141B27"
GRID = "#29303F"
TEXT = "#E8EBF2"
TEXT_DIM = "#8A93A6"
LINE_EVENT = "#7C8798"

EVENT_FC = "#202A3A"

PANELS = [
    {"key": "ezb_rate",       "unit": "pct",      "scale": "linear", "color": "#8AA2FF", "w": 0.55, "dec": 2},
    {"key": "fed_rate",       "unit": "pct",      "scale": "linear", "color": "#FF8C5A", "w": 0.55, "dec": 2},
    {"key": "us_2y10y",       "unit": "pp",       "scale": "linear", "color": "#C792EA", "w": 0.55, "dec": 2},
    {"key": "eur_usd",        "unit": "fx",       "scale": "linear", "color": "#4DD6A6", "w": 0.60, "dec": 3},
    {"key": "oil",            "unit": "usd_bbl",  "scale": "log",    "color": "#F2C94C", "w": 0.85, "dec": 1},
    {"key": "gold",           "unit": "usd_oz",   "scale": "log",    "color": "#FFD166", "w": 0.85, "dec": 0},
    {"key": "btc",            "unit": "usd",      "scale": "log",    "color": "#FF9F2E", "w": 0.85, "dec": 0},
    {"key": "nasdaq",         "unit": "points",   "scale": "log",    "color": "#4FC3F7", "w": 0.90, "dec": 0},
    {"key": "sp500",          "unit": "points",   "scale": "log",    "color": "#66BB6A", "w": 0.90, "dec": 0},
    {"key": "eurostoxx600",   "unit": "points",   "scale": "log",    "color": "#BA68C8", "w": 0.90, "dec": 0},
    {"key": "national",       "unit": "points",   "scale": "log",    "color": "#FF5252", "w": 1.00, "dec": 0},
]

_BAND_COLORS = {
    "finanzkrise": "#8AA2FF",
    "corona": "#66BB6A",
    "ukraine": "#F2C94C",
}


def _setup_font():
    fm = matplotlib.font_manager
    names = set(f.name for f in fm.fontManager.ttflist)
    for cand in ("Segoe UI Semibold", "Segoe UI", "Arial", "DejaVu Sans"):
        if cand in names:
            return cand
    return "DejaVu Sans"


FONT = _setup_font()


def _fmt_tick(v, _pos=None):
    if v is None or (isinstance(v, float) and (v != v or math.isinf(v))):
        return ""
    av = abs(v)
    if av >= 1e6:
        return "{:.1f}M".format(v / 1e6)
    if av >= 1e4:
        return "{:.0f}k".format(v / 1e3)
    if v == int(v):
        return "{:,.0f}".format(v)
    return "{:,.2f}".format(v)


def _fmt_value(v, dec):
    if v is None or (isinstance(v, float) and v != v):
        return ""
    return "{:,.{d}f}".format(v, d=dec)


def _last_valid(series):
    s = series.dropna()
    if s.empty:
        return None, None
    return s.index[-1], float(s.iloc[-1])


def _value_at(series, dt, window_days=7):
    """Last valid value on/before dt, if within window_days."""
    s = series.dropna()
    if s.empty:
        return None
    before = s.loc[:dt]
    if before.empty:
        return None
    last = before.iloc[-1]
    if (dt - before.index[-1]).days <= window_days:
        return float(last)
    return None


def _setup_axes_style(ax):
    ax.set_facecolor(PANEL_BG)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.spines["left"].set_linewidth(0.6)
    ax.spines["bottom"].set_linewidth(0.6)
    ax.tick_params(axis="y", colors=TEXT_DIM, labelsize=7, length=0, pad=2)
    ax.tick_params(axis="x", colors=TEXT_DIM, labelsize=7.5, length=2, width=0.6)
    ax.tick_params(axis="x", which="minor", length=0)
    ax.yaxis.grid(True, color=GRID, lw=0.5, alpha=0.9)
    # monthly subgrid below the yearly ticks
    ax.xaxis.set_minor_locator(mdates.MonthLocator())
    ax.grid(which="minor", axis="x", color=GRID, lw=0.35, alpha=0.4)
    ax.set_axisbelow(True)


def _apply_y_bounds(ax, data, panel):
    """Fix the y-range to [min value, max value * 1.02] of the series."""
    df = data[panel["key"]]["value"].dropna()
    if df.empty:
        return
    vmin = float(df.min())
    vmax = float(df.max())
    if vmax == vmin:
        vmax = vmin + abs(vmin) * 0.02 + 1e-9
    ax.set_ylim(vmin, vmax * 1.02)


def _set_y_scale(ax, scale):
    if scale == "log":
        ax.set_yscale("log")
    else:
        ax.set_yscale("linear")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(_fmt_tick))
    if scale == "log":
        ax.yaxis.set_major_locator(mticker.LogLocator(base=10.0, numticks=6))
    else:
        ax.yaxis.set_major_locator(mticker.MaxNLocator(nbins=4, prune="both"))


def _panel_label_ax(ax, panel, ui, settings, scale):
    """Fills panel with title, unit text and the series line; returns dict."""
    color = panel["color"]
    name = ui["panels"][panel["key"]]
    unit = ui["units"][panel["unit"]]

    ax.text(
        0.012, 0.10, name, transform=ax.transAxes, ha="left", va="bottom",
        fontsize=11.5, fontweight="bold", color=color,
    )
    ax.text(
        0.985, 0.90, unit, transform=ax.transAxes, ha="right", va="top",
        fontsize=8, color=TEXT_DIM,
    )

    ax.set_xlim(
        np.datetime64(settings.date_start) - np.timedelta64(30, "D"),
        np.datetime64(settings.date_end) + np.timedelta64(400, "D"),
    )

    if panel["key"] in ("fed_rate", "ezb_rate", "us_2y10y"):
        ax.axhline(0.0, color=GRID, lw=0.7, ls="-", alpha=0.8, zorder=1)


def _draw_series(ax, data, panel):
    df = data[panel["key"]]["value"]
    if df.empty:
        return
    ax.plot(df.index.to_numpy(), df.to_numpy(), lw=1.7, color=panel["color"],
            solid_capstyle="round", zorder=5)


def _draw_end_value(ax, data, panel):
    df = data[panel["key"]]["value"]
    last_date, last_value = _last_valid(df)
    if last_value is None:
        return
    xy = (mdates.date2num(last_date), last_value)
    frac = ax.transAxes.inverted().transform(ax.transData.transform(xy))[1]
    frac = min(max(frac, 0.05), 0.95)
    ax.annotate(
        _fmt_value(last_value, panel["dec"]),
        xy=xy, xycoords="data",
        xytext=(0.985, frac), textcoords="axes fraction",
        ha="right", va="center", fontsize=9.5, fontweight="bold",
        color=panel["color"],
        bbox=dict(boxstyle="round,pad=0.22", fc=PANEL_BG, ec=panel["color"],
                  lw=0.9, alpha=0.95),
        zorder=9,
    )


def _draw_bands(ax, settings, ui, xmin, xmax):
    for band in settings.crisis_bands:
        s = np.datetime64(band["start"])
        e = np.datetime64(band["end"])
        color = _BAND_COLORS.get(band.get("label_key", ""), "#8AA2FF")
        ax.axvspan(s, e, color=color, alpha=0.055, zorder=0)


def _draw_event_lines(ax, event, data):
    ltx = event.ltx
    ax.axvline(ltx, color=LINE_EVENT, lw=0.8, ls=(0, (4, 3)), alpha=0.55, zorder=2)
    df = data[event.panel]["value"]
    yv = _value_at(df, event.date)
    if yv is not None:
        color = next(p["color"] for p in PANELS if p["key"] == event.panel)
        ax.plot([ltx], [yv], "o", ms=4.2, color=color, mec=TEXT, mew=0.6, zorder=7)


def _draw_event_boxes(ax, panel, events, start_ts, end_ts):
    """Place event text boxes for events whose label panel is `panel`."""
    color = panel["color"]
    candidates = [0.16, 0.82, 0.30, 0.70, 0.44, 0.60, 0.22, 0.88, 0.52, 0.06, 0.36]
    placed = []

    for ev in sorted(events, key=lambda e: e.ltx):
        ltx = ev.ltx
        frac = None
        for cand in candidates:
            fits = True
            for (px, py) in placed:
                if abs(px - ltx) < 300 and abs(py - cand) < 0.20:
                    fits = False
                    break
            if fits:
                frac = cand
                break
        if frac is None:
            frac = candidates[len(placed) % len(candidates)]
        placed.append((ltx, frac))

        va = "top" if frac > 0.55 else "bottom"
        ax.annotate(
            ev.text,
            xy=(ltx, frac), xycoords=("data", "axes fraction"),
            xytext=(5.0, 0.0), textcoords="offset points",
            ha="left", va=va,
            fontsize=6.6, color=TEXT, linespacing=1.15, zorder=8,
            bbox=dict(boxstyle="round,pad=0.32", fc=EVENT_FC, ec=color,
                      lw=0.8, alpha=0.96),
        )


def _draw_now_line(ax, settings):
    xnow = mdates.date2num(pd.Timestamp(settings.date_end))
    ax.axvline(xnow, color=TEXT, lw=0.9, alpha=0.35, zorder=3)


def _build_title(fig, gs, ui, settings):
    ax = fig.add_subplot(gs[0])
    ax.set_facecolor(BG)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlim(np.datetime64(settings.date_start) - np.timedelta64(180, "D"),
                np.datetime64(settings.date_end) + np.timedelta64(400, "D"))
    ax.set_ylim(0, 1)

    # subtle event bands visible in the title strip too
    for band in settings.crisis_bands:
        color = _BAND_COLORS.get(band.get("label_key", ""), "#8AA2FF")
        ax.axvspan(np.datetime64(band["start"]), np.datetime64(band["end"]),
                   color=color, alpha=0.16, zorder=0, label="_nolabel_")
        label = ui["crisis"].get(band.get("label_key", ""), band.get("label_key", ""))
        ax.text(np.datetime64(band["start"]), 0.32, "  " + label,
                fontsize=7.5, fontstyle="italic", color=TEXT_DIM,
                ha="left", va="center", zorder=2)

    ax.text(0.0, 0.98, ui["title"] + "  " + ui["timespan"],
            transform=ax.transAxes, ha="left", va="top",
            fontsize=30, fontweight="bold", color=TEXT)
    ax.text(0.0, 0.58, ui["subtitle"], transform=ax.transAxes,
            ha="left", va="top", fontsize=12.5, color=TEXT_DIM)
    ax.text(0.0, 0.03,
            ui["national_pre"] + " {nat}   ·   {as_of} {date}".format(
                nat=settings.national_name,
                as_of=ui["as_of"],
                date=settings.date_end,
            ),
            transform=ax.transAxes, ha="left", va="bottom",
            fontsize=9.5, color=TEXT_DIM)
    ax.text(1.0, 0.03, ui["footer_made"], transform=ax.transAxes,
            ha="right", va="bottom", fontsize=9, color=TEXT_DIM, alpha=0.7)
    return ax


def _build_footer(fig, gs, ui):
    ax = fig.add_subplot(gs[-1])
    ax.set_facecolor(BG)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_ylim(0, 1)
    ax.text(0.0, 0.80, ui["footer_sources"], transform=ax.transAxes,
            ha="left", va="center", fontsize=8, color=TEXT_DIM)
    ax.text(0.0, 0.48, ui["footer_hint"], transform=ax.transAxes,
            ha="left", va="center", fontsize=8, color=TEXT_DIM)
    ax.text(0.0, 0.16, ui["footer_note"], transform=ax.transAxes,
            ha="left", va="center", fontsize=8, color=TEXT_DIM)
    return ax


def render(settings, ui, data, events, national_events, output_paths=None):
    """Renders the poster. If output_paths given: {format: path} -> saved."""
    wr = settings["output"]
    fig_w = float(wr.get("fig_width", 16.0))
    fig_h = float(wr.get("fig_height", 22.0))

    plt.rcParams["font.family"] = FONT
    plt.rcParams["font.sans-serif"] = [FONT]
    plt.rcParams["axes.unicode_minus"] = False

    fig = plt.figure(figsize=(fig_w, fig_h), facecolor=BG)

    from matplotlib.gridspec import GridSpec

    title_h, footer_h = 1.7, 1.1
    ratios = [title_h] + [p["w"] for p in PANELS] + [footer_h]
    gs = GridSpec(
        len(ratios), 1, height_ratios=ratios,
        left=0.030, right=0.985, top=0.975, bottom=0.025, hspace=0.14,
    )

    _build_title(fig, gs, ui, settings)

    all_events = events + national_events
    show_events = [(ev, ev.panel) for ev in all_events]

    start_ts = pd.Timestamp(settings.date_start)
    end_ts = pd.Timestamp(settings.date_end)

    axes = []
    first_ax = None
    for i, panel in enumerate(PANELS, start=1):
        ax = fig.add_subplot(gs[i], sharex=first_ax)
        if first_ax is None:
            first_ax = ax
        axes.append(ax)
        _setup_axes_style(ax)
        _set_y_scale(ax, panel["scale"])
        _draw_bands(ax, settings, ui, start_ts, end_ts)
        _panel_label_ax(ax, panel, ui, settings, panel["scale"])
        _draw_series(ax, data, panel)
        _apply_y_bounds(ax, data, panel)
        _draw_end_value(ax, data, panel)
        _draw_now_line(ax, settings)

    # events: lines on panels they affect, boxes on their label panel
    for ev, _key in show_events:
        for panel_ax, panel in zip(axes, PANELS):
            if ev.national:
                if panel["key"] == "national":
                    _draw_event_lines(panel_ax, ev, data)
            elif panel["key"] in ev.panels or "all" in ev.panels:
                _draw_event_lines(panel_ax, ev, data)

    by_panel = {}
    for ev, key in show_events:
        by_panel.setdefault(key, []).append(ev)
    for panel_ax, panel in zip(axes, PANELS):
        if panel["key"] in by_panel:
            _draw_event_boxes(panel_ax, panel, by_panel[panel["key"]], start_ts, end_ts)

    # bottom axis gets the yearly ticks
    bottom = axes[-1]
    bottom.tick_params(axis="x", labelbottom=True)
    bottom.tick_params(axis="x", which="minor", length=3, width=0.6,
                       colors=TEXT_DIM)
    years = []
    for y in range(2006, 2027):
        if (y - 2006) % 2 == 0:
            years.append(np.datetime64("{}-07-01".format(y)))
    bottom.set_xticks(years)
    bottom.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    for ax in axes[:-1]:
        ax.tick_params(axis="x", labelbottom=False)

    _build_footer(fig, gs, ui)

    if output_paths:
        for fmt, path in output_paths.items():
            dpi = int(wr.get("png_dpi", 200))
            fig.savefig(path, dpi=dpi, facecolor=fig.get_facecolor(), bbox_inches=None)
    return fig


def render_to(save_dir, settings, ui, data, events, national_events, tag=""):
    """Render and write PNG + SVG; returns list of created files."""
    save_dir.mkdir(parents=True, exist_ok=True)
    base = "finance_poster{}".format("_" + tag if tag else "")
    paths = {
        "png": save_dir / (base + ".png"),
        "svg": save_dir / (base + ".svg"),
    }
    render(settings, ui, data, events, national_events, output_paths=paths)
    return list(paths.values())