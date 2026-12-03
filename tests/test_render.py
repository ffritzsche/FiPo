from events import load_events, load_ui
from layout import Fonts
from render import Poster
from settings import ASSETS_DIR, load_formats, load_series_config, load_settings
import data as datamod
from theme import get_theme


def test_a2_renders_all_essential_events_without_crossings():
    st = load_settings()
    cfg = load_series_config()
    data = datamod.load_all(st, [c["key"] for c in cfg["series"]])
    fmt = load_formats()["A2"]
    p = Poster(st, "A2", fmt, load_ui(st), cfg, data, load_events(st),
               Fonts(ASSETS_DIR / "fonts"), get_theme("paper"))
    fig, rep = p.build()
    assert rep["placed"] > 50
    lv = {e.id: e.level for e in p.events}
    assert not [u for u in rep["unplaced"] if lv[u] == 1]   # essential texts always placed
    assert rep["filtered"] > 0          # level 3 hidden on A2
    assert rep["crossings_final"] == 0  # no two leader lines cross
    assert p.lines_max == 1             # A2: event lines only for level 1
