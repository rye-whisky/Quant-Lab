from __future__ import annotations

import numpy as np
import pandas as pd

from quant_lab.data import normalize_prices, validate_no_future_data
from quant_lab.factor_registry import factor_ids
from quant_lab.technical_factors import TECHNICAL_FACTOR_COLUMNS, compute_technical_factors


FACTOR_COLUMNS = [
    "value",
    "quality",
    "growth",
    "momentum",
    "low_vol",
    "liquidity",
    "money_flow",
    "event_sentiment",
]

ALL_FACTOR_COLUMNS = sorted(set(FACTOR_COLUMNS + TECHNICAL_FACTOR_COLUMNS))


def winsorize_by_date(frame: pd.DataFrame, columns: list[str], lower: float = 0.01, upper: float = 0.99) -> pd.DataFrame:
    data = frame.copy()
    for col in columns:
        if col not in data.columns:
            continue
        quantiles = data.groupby("date")[col].quantile([lower, upper]).unstack()
        lo = data["date"].map(quantiles[lower])
        hi = data["date"].map(quantiles[upper])
        data[col] = data[col].clip(lo, hi)
    return data


def industry_size_neutralize(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    data = frame.copy()
    if "industry" not in data.columns:
        data["industry"] = "UNKNOWN"
    if "market_cap" not in data.columns:
        data["market_cap"] = np.nan
    data["log_market_cap"] = np.log(pd.to_numeric(data["market_cap"], errors="coerce")).replace([np.inf, -np.inf], np.nan)
    active_columns = [col for col in columns if col in data.columns]
    if not active_columns:
        return data.drop(columns=["log_market_cap"])
    industry_mean = data.groupby(["date", "industry"])[active_columns].transform("mean")
    data[active_columns] = data[active_columns] - industry_mean
    valid_size = data["log_market_cap"].notna()
    if valid_size.groupby(data["date"]).transform("sum").ge(3).any():
        size_center = data["log_market_cap"] - data.groupby("date")["log_market_cap"].transform("mean")
        denom = (size_center.pow(2)).groupby(data["date"]).transform("sum").replace(0, np.nan)
        for col in active_columns:
            y = pd.to_numeric(data[col], errors="coerce")
            beta = (size_center * y).groupby(data["date"]).transform("sum") / denom
            data[col] = y - beta.fillna(0.0) * size_center.fillna(0.0)
    return data.drop(columns=["log_market_cap"])


def _size_beta(group: pd.DataFrame, col: str) -> float:
    x = group["log_market_cap"]
    y = group[col]
    valid = x.notna() & y.notna()
    if valid.sum() < 3 or x[valid].var() == 0:
        return 0.0
    return float(np.cov(x[valid], y[valid])[0, 1] / x[valid].var())


def rank_factors(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    data = frame.copy()
    for col in columns:
        if col not in data.columns:
            data[col] = np.nan
        ranked = data.groupby("date")[col].rank(pct=True)
        data[col] = ranked.fillna(0.5)
    return data


def compute_builtin_factors(
    prices: pd.DataFrame,
    fundamentals: pd.DataFrame | None = None,
    flows: pd.DataFrame | None = None,
    events: pd.DataFrame | None = None,
) -> pd.DataFrame:
    prices = normalize_prices(prices)
    technical = compute_technical_factors(prices)
    px = prices.sort_values(["symbol", "date"]).copy()
    grouped = px.groupby("symbol", group_keys=False)
    px["return_1d"] = grouped["close"].pct_change()
    px["momentum"] = grouped["close"].pct_change(60)
    px["low_vol"] = -grouped["return_1d"].rolling(20, min_periods=10).std().reset_index(level=0, drop=True)
    px["liquidity"] = np.log1p(px["close"] * px["volume"])
    px["value"] = -np.log(px["close"].clip(lower=0.01))
    px["quality"] = 0.0
    px["growth"] = 0.0
    px["money_flow"] = grouped["return_1d"].rolling(5, min_periods=3).mean().reset_index(level=0, drop=True)
    px["event_sentiment"] = 0.0

    data = technical.merge(
        px[["date", "symbol", "return_1d", "momentum", "low_vol", "liquidity", "value", "quality", "growth", "money_flow", "event_sentiment"]],
        on=["date", "symbol"],
        how="left",
        suffixes=("", "_legacy"),
    )
    for col in FACTOR_COLUMNS:
        legacy = f"{col}_legacy"
        if legacy in data.columns:
            data[col] = data[col].combine_first(data[legacy]) if col in data.columns else data[legacy]
            data = data.drop(columns=[legacy])
    data = _merge_optional(data, fundamentals, ["date", "symbol"])
    data = _merge_optional(data, flows, ["date", "symbol"])
    data = _merge_optional(data, events, ["date", "symbol"])
    data = _coalesce_factor_aliases(data)
    validate_no_future_data(data)
    columns = [col for col in ALL_FACTOR_COLUMNS if col in data.columns]
    data = winsorize_by_date(data, columns)
    data = industry_size_neutralize(data, columns)
    data = rank_factors(data, columns)
    for col in ALL_FACTOR_COLUMNS:
        if col not in data.columns:
            data[col] = 0.5
    cols = ["date", "as_of_date", "symbol", "industry", "market_cap", "tradable", "is_st", "limit_up", "limit_down"] + ALL_FACTOR_COLUMNS
    return data[cols].sort_values(["date", "symbol"]).reset_index(drop=True)


def _merge_optional(base: pd.DataFrame, extra: pd.DataFrame | None, keys: list[str]) -> pd.DataFrame:
    if extra is None or extra.empty:
        return base
    data = extra.copy()
    data["date"] = pd.to_datetime(data["date"])
    data["symbol"] = data["symbol"].astype(str)
    if "as_of_date" in data.columns:
        data["as_of_date"] = pd.to_datetime(data["as_of_date"])
        validate_no_future_data(data)
    return base.merge(data, on=keys, how="left", suffixes=("", "_extra"))


def _coalesce_factor_aliases(data: pd.DataFrame) -> pd.DataFrame:
    aliases = {
        "value": ["pe_ttm", "pb", "dividend_yield"],
        "quality": ["roe", "gross_margin", "profit_margin"],
        "growth": ["revenue_growth", "profit_growth"],
        "money_flow": ["main_net_inflow", "northbound_inflow"],
        "event_sentiment": ["sentiment", "event_score", "news_score"],
    }
    out = data.copy()
    for target, candidates in aliases.items():
        values = []
        for name in candidates:
            if name in out.columns:
                series = pd.to_numeric(out[name], errors="coerce")
                if name in {"pe_ttm", "pb"}:
                    series = -series
                values.append(series)
        if values:
            out[target] = pd.concat(values, axis=1).mean(axis=1).combine_first(out[target])
    return out


def composite_score(factors: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    total_abs = sum(abs(v) for v in weights.values()) or 1.0
    score = pd.Series(0.0, index=factors.index)
    for name, weight in weights.items():
        if name not in factors.columns:
            continue
        score = score + factors[name].fillna(0.5) * (weight / total_abs)
    return score
