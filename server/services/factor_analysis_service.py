# -*- coding: utf-8 -*-
"""Factor IC analysis, quantile testing, and decay analysis."""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_lab.factors import compute_builtin_factors
from server.schemas.api import FactorAnalysisRequest
from server.services import data_service


def compute_factor_ic_analysis(
    req_or_factor_ids: FactorAnalysisRequest | list[str],
    max_forward_days: int = 60,
) -> list[dict]:
    """Compute IC analysis for specified factors."""
    req = _as_request(req_or_factor_ids, max_forward_days=max_forward_days)
    prices, meta = data_service.load_market_prices(req)
    if prices.empty:
        return [{"error": meta.get("error") or "没有可用行情数据", "data_source": meta}]
    factors = compute_builtin_factors(prices)
    close_pivot = prices.pivot(index="date", columns="symbol", values="close").sort_index()

    results = []
    for fid in req.factor_ids:
        if fid not in factors.columns:
            continue
        ic_data = _compute_ic_series(factors, fid, 1, close_pivot)
        if len(ic_data) == 0:
            continue

        mean_ic = float(np.nanmean(ic_data))
        ic_std = float(np.nanstd(ic_data))
        ic_ir = mean_ic / ic_std if ic_std > 1e-9 else 0.0
        ic_pos = float((ic_data > 0).sum() / max(len(ic_data), 1))

        decay = []
        for fwd in [1, 5, 10, 20, 40, 60]:
            if fwd > max_forward_days:
                break
            fwd_ic = _compute_ic_series(factors, fid, fwd, close_pivot)
            if len(fwd_ic) > 0:
                decay.append({"forward_days": fwd, "ic": float(np.nanmean(fwd_ic))})

        ac = {}
        for lag in [1, 5, 20]:
            series = factors[fid].dropna()
            if len(series) > lag + 10:
                ac[f"lag_{lag}"] = float(series.autocorr(lag=lag) or 0.0)

        results.append({
            "factor_id": fid,
            "mean_ic": mean_ic,
            "ic_ir": ic_ir,
            "ic_positive_ratio": ic_pos,
            "decay": decay,
            "autocorrelation": ac,
            "data_source": meta,
        })
    return results


def compute_factor_quantile_test(
    req_or_factor_ids: FactorAnalysisRequest | list[str],
    n_quantiles: int = 5,
) -> list[dict]:
    """Run quantile test: split stocks by factor into N groups, compute returns."""
    req = _as_request(req_or_factor_ids)
    prices, meta = data_service.load_market_prices(req)
    if prices.empty:
        return [{"error": meta.get("error") or "没有可用行情数据", "data_source": meta}]
    factors = compute_builtin_factors(prices)

    close_pivot = prices.pivot(index="date", columns="symbol", values="close").sort_index()
    daily_ret = close_pivot.pct_change().fillna(0.0)

    results = []
    for fid in req.factor_ids:
        if fid not in factors.columns:
            continue
        quantile_rets: dict[str, list[float]] = {}
        for date, group in factors.groupby("date"):
            valid = group[[fid, "symbol"]].dropna(subset=[fid])
            if len(valid) < n_quantiles * 2:
                continue
            try:
                valid = valid.copy()
                valid["q"] = pd.qcut(valid[fid], n_quantiles, labels=False, duplicates="drop")
            except ValueError:
                continue
            for q in range(n_quantiles):
                q_symbols = valid[valid["q"] == q]["symbol"].values
                if date in daily_ret.index and len(q_symbols) > 0:
                    available = [s for s in q_symbols if s in daily_ret.columns]
                    if available:
                        ret = daily_ret.loc[date, available].mean()
                        key = f"Q{q+1}"
                        if key not in quantile_rets:
                            quantile_rets[key] = []
                        quantile_rets[key].append(float(ret))

        agg_rets = {k: float(np.nanmean(v)) for k, v in quantile_rets.items()}
        long_short = agg_rets.get(f"Q{n_quantiles}", 0) - agg_rets.get("Q1", 0)

        vals = [agg_rets.get(f"Q{i+1}", 0) for i in range(n_quantiles)]
        monotonic = all(vals[i] <= vals[i+1] for i in range(len(vals)-1)) or all(vals[i] >= vals[i+1] for i in range(len(vals)-1))

        results.append({
            "factor_id": fid,
            "quantile_returns": agg_rets,
            "long_short_spread": long_short,
            "monotonic": monotonic,
            "data_source": meta,
        })
    return results


def _as_request(value: FactorAnalysisRequest | list[str], max_forward_days: int | None = None) -> FactorAnalysisRequest:
    if isinstance(value, FactorAnalysisRequest):
        if max_forward_days is not None:
            value.max_forward_days = max_forward_days
        return value
    return FactorAnalysisRequest(factor_ids=value, data_source="demo", max_forward_days=max_forward_days or 60)


def _compute_ic_series(factors: pd.DataFrame, factor_id: str, forward_days: int, close_pivot: pd.DataFrame) -> np.ndarray:
    """Compute Rank IC for a single factor vs forward returns."""
    if factor_id not in factors.columns:
        return np.array([])

    fwd_ret = close_pivot.pct_change(forward_days).shift(-forward_days)
    fwd_long = fwd_ret.reset_index().melt(id_vars="date", var_name="symbol", value_name="forward_return")
    fwd_long["date"] = pd.to_datetime(fwd_long["date"])
    fwd_long["symbol"] = fwd_long["symbol"].astype(str)
    factors = factors.copy()
    factors["date"] = pd.to_datetime(factors["date"])
    factors["symbol"] = factors["symbol"].astype(str)
    factors = factors.merge(fwd_long, on=["date", "symbol"], how="left")

    ic_values = []
    for _, group in factors.groupby("date"):
        valid = group[[factor_id, "forward_return"]].dropna()
        if len(valid) < 5:
            continue
        ic_values.append(valid[factor_id].corr(valid["forward_return"], method="spearman"))
    return np.array(ic_values)
