import json

import pandas as pd

from settings import CONFIG_DIR, load_formats, load_series_config

ROOT = CONFIG_DIR


def _load(p):
    return json.load(open(p, encoding="utf-8"))


def test_events_have_texts_levels_and_valid_anchors():
    series = {c["key"] for c in load_series_config()["series"]}
    texts = _load(ROOT / "i18n/de/events.json")
    ids = set()
    for ev in _load(ROOT / "events/global.json")["events"]:
        assert ev["id"] not in ids
        ids.add(ev["id"])
        assert ev["level"] in (1, 2, 3)
        pd.Timestamp(ev["date"])
        assert ev["anchor"] in series
        assert all(a in series for a in ev.get("anchor_alt", []))
        assert texts.get(ev["id"]), ev["id"]
    assert set(texts) == ids


def test_national_events_complete():
    texts = _load(ROOT / "i18n/de/national_dax.json")
    evs = _load(ROOT / "events/national_dax.json")["events"]
    assert {e["id"] for e in evs} == set(texts)
    assert all(e["level"] in (1, 2, 3) for e in evs)


def test_every_level_exists_and_small_formats_filter():
    evs = _load(ROOT / "events/global.json")["events"]
    counts = {l: sum(e["level"] == l for e in evs) for l in (1, 2, 3)}
    assert all(counts.values())
    fm = load_formats()
    assert fm["A2"]["events_max_level"] < fm["A1"]["events_max_level"]


def test_series_config_refers_to_known_blocks_and_ui_names():
    cfg = load_series_config()
    blocks = {b["id"] for b in cfg["blocks"]}
    ui = _load(ROOT / "i18n/de/ui.json")
    for c in cfg["series"]:
        assert c["block"] in blocks
        assert c["level"] in (1, 2, 3)
        assert c["key"] in ui["series"]
