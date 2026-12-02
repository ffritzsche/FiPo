from events import load_events, load_ui
from layout import Fonts
from render import Poster
from settings import ASSETS_DIR, load_formats, load_series_config, load_settings
import data as datamod
from theme import get_theme


def test_a2_renders_without_unplaced_events():
    st = load_settings()
    cfg = load_series_config()
    data = datamod.load_all(st, [c["key"] for c in cfg["series"]])
    fmt = load_formats()["A2"]
    p = Poster(st, "A2", fmt, load_ui(st), cfg, data, load_events(st),
               Fonts(ASSETS_DIR / "fonts"), get_theme("paper"))
    fig, rep = p.build()
    assert rep["placed"] > 50
    assert rep["unplaced"] == []
    assert rep["filtered"] > 0          # level 3 hidden on A2
