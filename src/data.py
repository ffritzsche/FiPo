# -*- coding: utf-8 -*-
"""Downloader / loader for the FinancePoster market and indicator data.

Sources (public, free of charge):

* FRED (St. Louis Fed) .. CSV export without API key (Fed funds, US yields, Brent spot)
* ECB ................... 'Changes in ECB interest rates' table, yield-curve API (euro area 10y)
* Frankfurter ........... daily ECB reference exchange rates
* Yahoo Finance ......... daily end-of-day quotes and volumes (unofficial JSON chart API,
                          see data/SOURCES.md for the licensing note)

Every series is stored in ``data/<key>.csv`` (``date,value``); the national index is stored
per index (``data/national_<id>.csv``). ``data/_meta.json`` records source and download time.
A failing download never aborts the run: the cached file (if any) stays in use.
"""

import datetime
import io
import json
import re
import shutil
import subprocess
import sys
import time

import pandas as pd
import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}

# series key -> (source kind, source id ...)
SERIES_DEF = {
    "fed_rate": ("fred", "DFF"),
    "oil": ("fred", "DCOILBRENTEU"),
    "us_2y10y": ("fred_pair", "DGS10", "DGS2"),
    "us_10y": ("fred", "DGS10"),
    "us_cpi": ("fred_yoy", "CPIAUCSL"),
    # since 2026 the ECB publishes HICP in the new dataflow HICP (base 2025=100); older data in ICP
    "eu_hicp": ("ecb_series", "HICP/M.U2.N.000000.4D0.ANR", "ICP/M.U2.N.000000.4.ANR"),
    "ezb_rate": ("ecb_rate",),
    "bund_10y": ("bundesbank_10y",),
    "eur_usd": ("ecb_series", "EXR/D.USD.EUR.SP00.A"),   # ECB reference rate (free reuse with source)
    "gold": ("yahoo", "GC=F"),
    "btc": ("yahoo", "BTC-USD"),
    "nasdaq": ("yahoo", "^IXIC"),
    "sp500": ("yahoo", "^GSPC"),
    "sp500_volume": ("yahoo_volume", "^GSPC"),
    "eurostoxx600": ("yahoo", "^STOXX"),
    "national": ("yahoo", "@SYMBOL@"),
}


def log(msg):
    print(msg, file=sys.stderr)


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def _as_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_series(series):
    """Float series with a timezone-free, day-normalised, sorted, unique index."""
    s = pd.Series(series, dtype=float)
    idx = pd.DatetimeIndex(s.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    s.index = idx.normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.dropna()


def _download_bytes(url, retries=3):
    """Download with ``requests`` (retries); falls back to the ``curl`` binary if present."""
    last = None
    for attempt in range(retries):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=90)
            resp.raise_for_status()
            return resp.content
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (attempt + 1))
    curl = shutil.which("curl")
    if curl:
        proc = subprocess.run([curl, "-sSL", "-m", "120", url],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout
    raise RuntimeError("download failed for {}: {!r}".format(url, last))


def _read_csv_url(url, **kwargs):
    text = _download_bytes(url).decode("utf-8", errors="replace")
    return pd.read_csv(io.StringIO(text), **kwargs)


# ----------------------------------------------------------------------------
# FRED
# ----------------------------------------------------------------------------
def _fetch_fred(series_id):
    df = _read_csv_url("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + series_id)
    date_col = [c for c in df.columns if c.lower() in ("observation_date", "date")][0]
    val_col = [c for c in df.columns if c != date_col][0]
    s = pd.Series(pd.to_numeric(df[val_col], errors="coerce").values,
                  index=pd.to_datetime(df[date_col]))
    return normalize_series(s)


def _fetch_fred_pair(id_long, id_short):
    merged = pd.concat([_fetch_fred(id_long).rename("l"), _fetch_fred(id_short).rename("s")], axis=1)
    merged = merged.ffill().dropna()
    return normalize_series(merged["l"] - merged["s"])


def _fetch_fred_yoy(series_id):
    """Year-on-year change in percent of a monthly FRED index (e.g. CPI); dated at month start."""
    level = _fetch_fred(series_id)
    level = level.resample("MS").last().dropna()
    return normalize_series(level.pct_change(12, fill_method=None) * 100.0)


# ----------------------------------------------------------------------------
# ECB
# ----------------------------------------------------------------------------
def _fetch_ecb_series(*flow_keys):
    """Series of the ECB data portal, e.g. 'EXR/D.USD.EUR.SP00.A'. With several keys the first is
    preferred and the others only fill in older periods (e.g. a renamed dataflow)."""
    parts = []
    for flow_key in flow_keys:
        url = "https://data-api.ecb.europa.eu/service/data/{}?format=csvdata&startPeriod=2004-01".format(flow_key)
        try:
            df = _read_csv_url(url)
            parts.append(normalize_series(pd.Series(pd.to_numeric(df["OBS_VALUE"], errors="coerce").values,
                                                    index=pd.to_datetime(df["TIME_PERIOD"]))))
        except Exception as exc:  # noqa: BLE001
            log("   ECB series {} failed ({!r})".format(flow_key, exc))
    if not parts:
        raise RuntimeError("no ECB series available: {}".format(flow_keys))
    s = parts[0]
    for older in parts[1:]:
        s = s.combine_first(older[older.index < s.index.min()])
    return normalize_series(s)


_BUBA_10Y = "BBSIS/D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A"


def _fetch_bundesbank_10y():
    """Yield of German federal securities, 10 years residual maturity, daily (Bundesbank).
    Falls back to the euro-area AAA curve of the ECB."""
    url = "https://api.statistiken.bundesbank.de/rest/data/{}?startPeriod=2006-01-01".format(_BUBA_10Y)
    try:
        resp = requests.get(url, timeout=90, headers=dict(HEADERS, Accept="application/vnd.sdmx.data+csv;version=1.0.0"))
        resp.raise_for_status()
        df = pd.read_csv(io.StringIO(resp.content.decode("utf-8-sig")), sep=";", na_values=["."])
        s = pd.Series(pd.to_numeric(df["OBS_VALUE"], errors="coerce").values,
                      index=pd.to_datetime(df["TIME_PERIOD"]))
        s = normalize_series(s)
        if s.empty:
            raise RuntimeError("empty")
        return s
    except Exception as exc:  # noqa: BLE001
        log("   Bundesbank API failed ({!r}); using ECB euro-area AAA 10y yield".format(exc))
        return _fetch_ecb_yield_10y()
_ECB_PAGE = ("https://www.ecb.europa.eu/stats/policy_and_exchange_rates/"
             "key_ecb_interest_rates/html/index.en.html")
_ECB_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def _fetch_ecb_rate():
    """Main refinancing rate (fixed rate, before 2008-10 the minimum bid rate) as daily step series.

    Rows without a main refinancing rate (deposit-facility-only rows) are skipped on purpose;
    an earlier version approximated them as deposit rate + 0.15, which produced spikes in Oct. 2008.
    """
    html = _download_bytes(_ECB_PAGE).decode("utf-8", errors="replace")
    tables = pd.read_html(io.StringIO(html))
    if not tables:
        raise RuntimeError("ECB page: no interest-rate table found")
    t = tables[0]
    t.columns = ["year", "daymonth", "depo", "mro_fixed", "mro_var", "mrf"]
    t["year"] = pd.to_numeric(t["year"], errors="coerce").ffill()

    dates, rates = [], []
    date_re = re.compile(r"(\d{1,2})\s+([A-Za-z]{3,4})")
    for _idx, row in t.iterrows():
        m = date_re.match(str(row["daymonth"]).strip())
        year = row["year"]
        if m is None or year != year:
            continue
        month = _ECB_MONTHS.get(m.group(2).lower()[:3])
        if month is None:
            continue
        mro = _as_float(row["mro_fixed"])
        if mro is None:
            mro = _as_float(row["mro_var"])
        if mro is None:
            continue
        dates.append(datetime.date(int(year), month, int(m.group(1))))
        rates.append(mro)
    series = normalize_series(pd.Series(rates, index=pd.DatetimeIndex(dates)))
    today = pd.Timestamp(datetime.date.today())
    return normalize_series(series.reindex(pd.date_range(series.index.min(), today, freq="D")).ffill())


def _fetch_ecb_yield_10y():
    """Euro-area 10y spot yield (AAA-rated government bonds), daily - ECB data portal."""
    url = ("https://data-api.ecb.europa.eu/service/data/YC/"
           "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y?format=csvdata&startPeriod=2006-01-01")
    try:
        df = _read_csv_url(url)
        s = pd.Series(pd.to_numeric(df["OBS_VALUE"], errors="coerce").values,
                      index=pd.to_datetime(df["TIME_PERIOD"]))
        return normalize_series(s)
    except Exception as exc:  # noqa: BLE001
        log("   ECB yield API failed ({!r}); trying FRED monthly German 10y".format(exc))
        return _fetch_fred("IRLTLT01DEM156N")


# ----------------------------------------------------------------------------
# Frankfurter (ECB reference rates)
# ----------------------------------------------------------------------------
def _fetch_frankfurter(start, end):
    url = "https://api.frankfurter.app/{}..{}?from=EUR&to=USD".format(start, end)
    resp = requests.get(url, headers=HEADERS, timeout=90)
    resp.raise_for_status()
    rates = resp.json().get("rates", {})
    s = pd.Series({pd.to_datetime(d): float(v["USD"]) for d, v in rates.items() if "USD" in v})
    return normalize_series(s)


# ----------------------------------------------------------------------------
# Yahoo Finance
# ----------------------------------------------------------------------------
def _fetch_yahoo(symbol, start, end, field="close"):
    import urllib.parse

    p1 = int(pd.Timestamp(start).timestamp())
    p2 = int((pd.Timestamp(end) + pd.Timedelta(days=2)).timestamp())
    quoted = urllib.parse.quote(symbol, safe="")
    last_exc = None
    for host in ("query1", "query2"):
        url = ("https://{h}.finance.yahoo.com/v8/finance/chart/{s}"
               "?period1={a}&period2={b}&interval=1d").format(h=host, s=quoted, a=p1, b=p2)
        try:
            resp = requests.get(url, headers=HEADERS, timeout=120)
            resp.raise_for_status()
            payload = resp.json()
            result = payload.get("chart", {}).get("result")
            if not result:
                raise RuntimeError("Yahoo error for {}: {}".format(symbol, payload.get("chart", {}).get("error")))
            entry = result[0]
            offset = int(entry.get("meta", {}).get("gmtoffset", 0))
            stamps = entry.get("timestamp", [])
            values = entry["indicators"]["quote"][0].get(field, [])
            rows = {pd.to_datetime(t + offset, unit="s"): float(v)
                    for t, v in zip(stamps, values) if v is not None}
            return normalize_series(pd.Series(rows))
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            time.sleep(2)
    raise RuntimeError("Yahoo fetch failed for {}: {!r}".format(symbol, last_exc))


# ----------------------------------------------------------------------------
# orchestration
# ----------------------------------------------------------------------------
def source_of(key, settings):
    kind = list(SERIES_DEF[key])
    if len(kind) > 1 and kind[1] == "@SYMBOL@":
        kind[1] = settings.national_symbol
    return kind


def _download(key, settings):
    kind = source_of(key, settings)
    start = settings.date_start
    end = settings.date_end or datetime.date.today().isoformat()
    name = kind[0]
    if name == "fred":
        s = _fetch_fred(kind[1])
    elif name == "fred_pair":
        s = _fetch_fred_pair(kind[1], kind[2])
    elif name == "fred_yoy":
        s = _fetch_fred_yoy(kind[1])
    elif name == "ecb_series":
        s = _fetch_ecb_series(*kind[1:])
    elif name == "bundesbank_10y":
        s = _fetch_bundesbank_10y()
    elif name == "ecb_rate":
        s = _fetch_ecb_rate()
    elif name == "ecb_yield_10y":
        s = _fetch_ecb_yield_10y()
    elif name == "frankfurter":
        s = _fetch_frankfurter(start, end)
    elif name == "yahoo":
        s = _fetch_yahoo(kind[1], start, end, "close")
    elif name == "yahoo_volume":
        s = _fetch_yahoo(kind[1], start, end, "volume")
        s = s[s > 0]
    else:
        raise ValueError("unknown source kind: " + name)
    return s.loc[pd.Timestamp(start):]


def _meta_path(settings):
    return settings.data_dir / "_meta.json"


def _read_meta(settings):
    try:
        return json.loads(_meta_path(settings).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_series(path, series):
    out = pd.DataFrame({"value": series})
    out.index.name = "date"
    out.to_csv(path, date_format="%Y-%m-%d")


def read_series(path):
    df = pd.read_csv(path, parse_dates=["date"])
    return normalize_series(pd.Series(df["value"].values, index=df["date"]))


def fetch_all(settings, keys, force=False, on_each=None):
    """Download the given series keys; cached files stay if a download fails or ``force`` is off."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    meta = _read_meta(settings)
    result = {}
    for key in keys:
        path = settings.series_file(key)
        if path.exists() and not force:
            result[key] = read_series(path)
            if on_each:
                on_each(key, "cached")
            continue
        try:
            s = _download(key, settings)
            if s.empty:
                raise RuntimeError("no data returned")
            save_series(path, s)
            meta[path.stem] = {
                "source": source_of(key, settings),
                "fetched_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "first": str(s.index[0].date()), "last": str(s.index[-1].date()), "rows": int(len(s)),
            }
            result[key] = s
            status = "downloaded"
        except Exception as exc:  # noqa: BLE001
            status = "FAILED ({})".format(str(exc)[:120])
            if path.exists():
                result[key] = read_series(path)
                status += ", using cached file"
        if on_each:
            on_each(key, status)
    _meta_path(settings).write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def load_all(settings, keys):
    """Read cached series. Missing files are reported and skipped (the poster omits them)."""
    result = {}
    for key in keys:
        path = settings.series_file(key)
        if path.exists():
            result[key] = read_series(path)
        else:
            log("[data] no file for '{}' ({}) - series omitted; run with --fetch".format(key, path.name))
    return result
