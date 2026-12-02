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
        },
        "ma_color": "#A29A82",
        "ma_lw": 0.13,
        "title_font": "serif-bold",
    },
}


def get_theme(name):
    try:
        return THEMES[name]
    except KeyError:
        raise SystemExit("unknown theme '{}', available: {}".format(name, ", ".join(THEMES)))
