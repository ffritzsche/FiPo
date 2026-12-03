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
        assert ev["anchors"] and all(a in series for a in ev["anchors"])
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


def test_texts_explain_threshold_events():
    """'erstmals über X' alone is not allowed - the text must name a cause after a colon."""
    import re
    texts = dict(_load(ROOT / "i18n/de/events.json"))
    texts.update(_load(ROOT / "i18n/de/national_dax.json"))
    pat = re.compile(r"erstmals über|überschreitet|übertrifft|überspringt|durchbricht")
    for k, t in texts.items():
        if pat.search(t):
            assert ":" in t and len(t.split(":", 1)[1].split()) >= 4, k


def test_abbreviations_are_in_glossary():
    import re
    texts = list(_load(ROOT / "i18n/de/events.json").values()) + list(_load(ROOT / "i18n/de/national_dax.json").values())
    gl = _load(ROOT / "i18n/de/glossary.json")["entries"]
    names = {"USA", "US", "EU", "DAX", "USD", "VW", "KfW", "IKB", "SAP", "AIG", "BNP", "UBS", "FTX", "CARES",
             "SVB", "BTC", "J", "AA", "CS", "MDax", "S", "II"}
    for t in texts:
        for tok in re.findall(r"\b[A-ZÄÖÜ][A-ZÄÖÜ0-9]{1,}\b", t):
            if tok in names:
                continue
            assert any(re.search(p, tok) for e in gl for p in e.get("match", [e["term"]])), (tok, t)
