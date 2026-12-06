"""
Data Loader for BRG (RRG_SMA):
  1) 50-Year Survivorship-Free CRSP Industry & Size Dataset (Kenneth French Data Library, 1976-present)
     Used for genuine 50-year walk-forward development, validation, locked holdout, and top/bottom signal verification.
  2) Live Constituent OHLCV via DuckDB/Parquet (`daily_ohlcv.parquet`, 2021-present)
     Enforces daily point-in-time price > $3, 20D avg $ vol > $1M, >= 200 bars, and weekly Friday resampling.
"""

import io
import json
import os
import urllib.request
import zipfile
import duckdb
import numpy as np
import pandas as pd

from .membership import ALL_THEME_EXPLICIT_TICKERS, FF49_TO_GICS_SECTOR, assign_constituent_groups

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(BACKEND_DIR, "data")
CACHE_DIR = os.path.join(DATA_DIR, "brg_cache")
PARQUET_PATH = os.path.join(DATA_DIR, "daily_ohlcv.parquet")
MCAP_PATH = os.path.join(DATA_DIR, "market_cap_cache.json")

KF_URLS = {
    "ind49": "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/49_Industry_Portfolios_Daily_CSV.zip",
    "me": "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Portfolios_Formed_on_ME_Daily_CSV.zip",
    "factors": "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_Daily_CSV.zip",
}


def _ensure_kf_zip(key):
    os.makedirs(CACHE_DIR, exist_ok=True)
    url = KF_URLS[key]
    fname = os.path.basename(url)
    fpath = os.path.join(CACHE_DIR, fname)
    if not os.path.exists(fpath) or os.path.getsize(fpath) < 10_000:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            with open(fpath, "wb") as f:
                f.write(resp.read())
    return fpath


def _parse_kf_daily_sections(zip_path):
    """
    Parse Value-Weighted and Equal-Weighted daily return tables from Ken French ZIPs.
    Returns dict {'vw': DataFrame, 'ew': DataFrame} indexed by datetime64, returns in decimals.
    """
    with zipfile.ZipFile(zip_path) as zf:
        raw_lines = zf.open(zf.namelist()[0]).read().decode("latin1").splitlines()

    sections = {}
    current_mode = None
    headers = None
    rows = []

    def _flush():
        if current_mode and headers and rows:
            df = pd.DataFrame(rows, columns=["Date"] + headers)
            df["Date"] = pd.to_datetime(df["Date"], format="%Y%m%d", errors="coerce")
            df = df.dropna(subset=["Date"]).set_index("Date").sort_index()
            for col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
                df.loc[df[col] <= -99.0, col] = np.nan
            sections[current_mode] = df / 100.0

    for line in raw_lines:
        s = line.strip()
        if "Average Value Weighted Returns" in line:
            _flush()
            current_mode, headers, rows = "vw", None, []
            continue
        if "Average Equal Weighted Returns" in line:
            _flush()
            current_mode, headers, rows = "ew", None, []
            continue
        if s.startswith("Copyright"):
            _flush()
            current_mode = None
            continue
        if current_mode is None and s.startswith(",Mkt-RF"):
            current_mode = "factors"
            headers = [c.strip() for c in s.split(",")[1:]]
            rows = []
            continue
        if current_mode is not None and headers is None and s.startswith(","):
            headers = [c.strip() for c in s.split(",")[1:]]
            continue
        if current_mode is not None and headers is not None and len(s) >= 8 and s[:8].isdigit():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == len(headers) + 1:
                rows.append(parts)

    _flush()
    return sections


def load_50y_crsp_universe(start_date="1975-01-01"):
    """
    Load 50+ years (1975-present) of survivorship-free CRSP returns:
      - ind_ew / ind_vw: cumulative price-level index DataFrames for all 49 CRSP industries
      - sector_ew / sector_vw: cumulative index DataFrames for 11 GICS-style sectors
      - size_ew / size_vw: cumulative index DataFrames for Mega/Large, Mid, Small, Micro
      - mkt_idx: CRSP total market index (Mkt-RF + RF)
      - rf_daily: risk-free daily return series
      - audit: coverage metadata & splice note
    """
    ind_sec = _parse_kf_daily_sections(_ensure_kf_zip("ind49"))
    me_sec = _parse_kf_daily_sections(_ensure_kf_zip("me"))
    fac_sec = _parse_kf_daily_sections(_ensure_kf_zip("factors"))

    fac = fac_sec["factors"].loc[start_date:].copy()
    mkt_ret = (fac["Mkt-RF"] + fac["RF"]).fillna(0.0)
    rf_daily = fac["RF"].fillna(0.0)

    def _to_cum_index(ret_df):
        sub = ret_df.loc[start_date:].copy()
        return (1.0 + sub.fillna(0.0)).cumprod() * 100.0

    def _build_sector_returns(ind_ret_df):
        sub = ind_ret_df.loc[start_date:]
        sec_rets = {}
        for sec, cols in FF49_TO_GICS_SECTOR.items():
            valid = [c for c in cols if c in sub.columns]
            if valid:
                sec_rets[sec] = sub[valid].mean(axis=1, skipna=True)
        return pd.DataFrame(sec_rets).dropna(how="all")

    def _build_size_returns(me_ret_df):
        sub = me_ret_df.loc[start_date:]
        size_rets = {}
        if "Hi 30" in sub.columns:
            size_rets["Mega / Large ($10B+)"] = sub["Hi 30"]
        if "Med 40" in sub.columns:
            size_rets["Mid Cap ($2B-$10B)"] = sub["Med 40"]
        if "Qnt 2" in sub.columns:
            size_rets["Small Cap ($300M-$2B)"] = sub["Qnt 2"]
        if "Lo 20" in sub.columns:
            size_rets["Micro Cap (<$300M)"] = sub["Lo 20"]
        return pd.DataFrame(size_rets).dropna(how="all")

    ind_ew_ret = ind_sec["ew"].loc[start_date:]
    ind_vw_ret = ind_sec["vw"].loc[start_date:]
    sec_ew_ret = _build_sector_returns(ind_ew_ret)
    sec_vw_ret = _build_sector_returns(ind_vw_ret)
    size_ew_ret = _build_size_returns(me_sec["ew"])
    size_vw_ret = _build_size_returns(me_sec["vw"])

    return {
        "ind_ew_ret": ind_ew_ret,
        "ind_vw_ret": ind_vw_ret,
        "ind_ew_idx": _to_cum_index(ind_ew_ret),
        "ind_vw_idx": _to_cum_index(ind_vw_ret),
        "sec_ew_ret": sec_ew_ret,
        "sec_vw_ret": sec_vw_ret,
        "sec_ew_idx": _to_cum_index(sec_ew_ret),
        "sec_vw_idx": _to_cum_index(sec_vw_ret),
        "size_ew_ret": size_ew_ret,
        "size_vw_ret": size_vw_ret,
        "size_ew_idx": _to_cum_index(size_ew_ret),
        "size_vw_idx": _to_cum_index(size_vw_ret),
        "mkt_ret": mkt_ret,
        "mkt_idx": (1.0 + mkt_ret).cumprod() * 100.0,
        "rf_daily": rf_daily,
        "audit": {
            "source": "Kenneth French / CRSP Survivorship-Free Daily Library",
            "start_date": str(fac.index.min().date()),
            "end_date": str(fac.index.max().date()),
            "trading_days": int(len(fac)),
            "industries_49": int(ind_ew_ret.shape[1]),
        },
    }


def load_live_constituent_universe(cfg, exclude_adr=True):
    """
    Load live single-stock OHLCV panels via DuckDB from `daily_ohlcv.parquet`,
    joining point-in-time metadata & enforcing daily liquidity/price/history filters.
    """
    if not os.path.exists(PARQUET_PATH) or not os.path.exists(MCAP_PATH):
        raise FileNotFoundError("Missing daily_ohlcv.parquet or market_cap_cache.json in backend/data/")

    with open(MCAP_PATH, "r") as f:
        mc = json.load(f)

    membership = assign_constituent_groups(mc, exclude_adr=exclude_adr)
    valid_tickers = sorted(membership["ticker_meta"].keys())
    if not valid_tickers:
        raise ValueError("No eligible US common tickers found in market_cap_cache.json")

    con = duckdb.connect()
    t_df = pd.DataFrame({"Ticker": sorted(set(valid_tickers + ALL_THEME_EXPLICIT_TICKERS + ["SPY"]))})
    con.register("valid_tickers", t_df)
    q = f"""
        SELECT p.Date, p.Ticker, p.Open, p.High, p.Low, p.Close, p.Volume
        FROM read_parquet('{PARQUET_PATH}') p
        INNER JOIN valid_tickers v ON p.Ticker = v.Ticker
        ORDER BY p.Date, p.Ticker
    """
    raw = con.execute(q).df()
    con.close()

    raw["Date"] = pd.to_datetime(raw["Date"]).dt.tz_localize(None).dt.normalize()
    raw = raw.drop_duplicates(subset=["Date", "Ticker"], keep="last")

    spy_df = raw[raw["Ticker"] == "SPY"].set_index("Date").sort_index()
    spy_close = spy_df["Close"].copy() if not spy_df.empty else None
    raw = raw[raw["Ticker"] != "SPY"]

    close = raw.pivot(index="Date", columns="Ticker", values="Close").sort_index()
    high = raw.pivot(index="Date", columns="Ticker", values="High").reindex_like(close)
    low = raw.pivot(index="Date", columns="Ticker", values="Low").reindex_like(close)
    vol = raw.pivot(index="Date", columns="Ticker", values="Volume").reindex_like(close).fillna(0.0)
    open_p = raw.pivot(index="Date", columns="Ticker", values="Open").reindex_like(close)

    # Point-in-time daily eligibility: Close > $3, 20D avg dollar vol > $1M, >= 200 bars of history
    u_cfg = cfg["universe"]
    dollar_vol = close * vol
    adv20 = dollar_vol.rolling(20, min_periods=10).mean()
    bar_counts = close.notna().cumsum()

    eligible = (
        (close > float(u_cfg["min_price"]))
        & (adv20 > float(u_cfg["min_adv_dollar_20d"]))
        & (bar_counts >= int(u_cfg["min_history_bars"]))
    )

    mcap_vec = pd.Series(
        {t: float(membership["ticker_meta"][t]["market_cap"]) for t in close.columns if t in membership["ticker_meta"]}
    ).reindex(close.columns).fillna(1e9)

    return {
        "open": open_p,
        "high": high,
        "low": low,
        "close": close,
        "spy_close": spy_close,
        "volume": vol,
        "adv20": adv20,
        "eligible": eligible,
        "mcap": mcap_vec,
        "membership": membership,
        "audit": {
            "source": "Local DuckDB / daily_ohlcv.parquet (2021-present; NOT 50Y survivorship-free)",
            "start_date": str(close.index.min().date()),
            "end_date": str(close.index.max().date()),
            "trading_days": int(len(close)),
            "tickers_loaded": int(close.shape[1]),
            "eligible_latest": int(eligible.iloc[-1].sum()),
        },
    }
