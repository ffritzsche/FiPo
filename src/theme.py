# -*- coding: utf-8 -*-
"""Visual themes. 'paper' reproduces the look of the MLP wall chart (cream paper, black/gray
hairlines, red as the only accent colour). All widths are in millimetres at A1; the renderer
multiplies them with the format scale."""

THEMES = {
    "paper": {
        "bg": "#F3ECD6",
        "plaque_bg": "#EADFC0",
        "band": "#E9DEC0",          # crisis-phase tint
        "text": "#1B1B1B",
        "text_soft": "#4A4A4A",
        "rule": "#1B1B1B",          # block separators, frames
        "grid": "#CDC2A3",          # horizontal grid per axis
        "year_line": "#D8CEB1",
        "year_line_major": "#BFB495",
        "leader": "#6A6A6A",
        # line roles: colour, width (mm @A1), dash pattern (None = solid)
        "roles": {
            "ink":      {"color": "#161616", "lw": 0.30, "dash": None},
            "ink2":     {"color": "#3C3C3C", "lw": 0.26, "dash": None},
            "ink3":     {"color": "#666666", "lw": 0.24, "dash": None},
            "ink4":     {"color": "#7E7E7E", "lw": 0.22, "dash": None},
            "ink2dash": {"color": "#3C3C3C", "lw": 0.26, "dash": (4.0, 1.6)},
            "red":      {"color": "#BE2B2B", "lw": 0.32, "dash": None},
            "red_dash": {"color": "#BE2B2B", "lw": 0.26, "dash": (4.0, 1.6)},
            "ink_dash": {"color": "#161616", "lw": 0.24, "dash": (4.0, 1.6)},
        },
        "ma_color": "#A29A82",
        "target": "#8C8471",
        "inversion": "#D9A08F",
        # event time lines: opacity near the anchor point / far away, per level; widths in mm @A1
        "event_line_alpha_near": {1: 0.85, 2: 0.65, 3: 0.45},
        "event_line_alpha_far": {1: 0.38, 2: 0.26, 3: 0.17},
        "event_line_lw_near": 0.18,
        "event_line_lw_far": 0.10,
        "event_line_falloff": 18.0,
        "ma_lw": 0.13,
        "title_font": "serif-bold",
        "zero": "#6F6753",
        "grid_free": "#B8AD8E",
        "zero_lw": 0.22,
    },
}

# default: white paper, otherwise identical to the reference look
THEMES["white"] = dict(THEMES["paper"], **{
    "bg": "#FFFFFF",
    "plaque_bg": "#F1F1EE",
    "band": "#EEEEEA",
    "grid": "#D2D2CC",
    "year_line": "#E2E2DD",
    "year_line_major": "#C4C4BC",
    "ma_color": "#A3A39A",
    "target": "#86867C",
    "zero": "#5E5E56",
    "grid_free": "#AEAEA5",
})


def get_theme(name):
    try:
        return THEMES[name]
    except KeyError:
        raise SystemExit("unknown theme '{}', available: {}".format(name, ", ".join(THEMES)))
