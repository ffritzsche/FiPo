import pandas as pd

from settings import load_settings
import data as datamod


def test_normalize_series_strips_time_and_duplicates():
    idx = pd.to_datetime(["2020-01-02 14:30", "2020-01-02 20:00", "2020-01-03 08:00"])
    s = datamod.normalize_series(pd.Series([1.0, 2.0, 3.0], index=idx))
    assert list(s.index) == [pd.Timestamp("2020-01-02"), pd.Timestamp("2020-01-03")]
    assert s.iloc[0] == 2.0


def test_cached_series_are_sane():
    st = load_settings()
    for key in ("national", "sp500", "ezb_rate", "fed_rate", "eur_usd"):
        path = st.series_file(key)
        assert path.exists(), path
        s = datamod.read_series(path)
        assert s.index.is_monotonic_increasing and s.index.is_unique
        assert s.index[0] <= pd.Timestamp("2006-01-05")
    ecb = datamod.read_series(st.series_file("ezb_rate"))
    # no artefacts: rate changes of the ECB are at most 1 pp per step
    assert ecb.diff().abs().max() <= 1.0
