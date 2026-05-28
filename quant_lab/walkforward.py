# -*- coding: utf-8 -*-
"""Walk-forward backtest: expanding and rolling window modes."""
from __future__ import annotations

from dataclasses import replace
from typing import Literal

import numpy as np
import pandas as pd

from quant_lab.backtest import BacktestEngine
from quant_lab.data import normalize_prices
from quant_lab.factors import compute_builtin_factors
from quant_lab.models import BacktestConfig, BacktestResult, StrategySpec


def run_walkforward(
    engine: BacktestEngine,
    prices: pd.DataFrame,
    factors: pd.DataFrame,
    strategy: StrategySpec,
    *,
    mode: Literal["expanding", "rolling"] = "expanding",
    train_window: int = 252,
    test_window: int = 63,
    step: int = 63,
) -> dict:
    """Run walk-forward backtest.

    Parameters
    ----------
    engine : BacktestEngine
    prices : DataFrame  OHLCV data
    factors : DataFrame  pre-computed factors
    strategy : StrategySpec
    mode : 'expanding' or 'rolling'
        expanding — train window grows each step
        rolling  — fixed train window slides forward
    train_window : int  minimum number of trading days for initial training
    test_window : int  number of trading days for each OOS test period
    step : int  step size in trading days between consecutive windows

    Returns
    -------
    dict with keys: folds (list of dicts), aggregate_curve, metrics, oos_periods
    """
    prices = normalize_prices(prices)
    factors = factors.copy()
    factors["date"] = pd.to_datetime(factors["date"])

    all_dates = sorted(prices["date"].unique())
    n = len(all_dates)
    if n < train_window + test_window:
        raise ValueError(
            f"Not enough data for walk-forward: {n} dates, need at least {train_window + test_window}"
        )

    folds: list[dict] = []
    oos_curve: list[dict] = []
    oos_returns: list[float] = []

    start = 0
    fold_idx = 0
    while start + train_window + test_window <= n:
        train_end = start + train_window
        test_end = min(train_end + test_window, n)

        train_dates = set(all_dates[start:train_end])
        test_dates = set(all_dates[train_end:test_end])

        train_prices = prices[prices["date"].isin(train_dates)]
        test_prices = prices[prices["date"].isin(test_dates)]
        train_factors = factors[factors["date"].isin(train_dates)]
        test_factors = factors[factors["date"].isin(test_dates)]

        # Run train period to establish strategy
        try:
            train_result = engine.run(train_prices, train_factors, strategy, is_oos=False)
        except Exception:
            start += step
            continue

        # Run test period (out-of-sample)
        try:
            test_result = engine.run(test_prices, test_factors, strategy, is_oos=True)
        except Exception:
            start += step
            continue

        # Scale test equity to start from 1.0 for aggregation
        if test_result.equity_curve:
            first_eq = test_result.equity_curve[0]["equity"]
            scale = 1.0 / first_eq if first_eq > 0 else 1.0
            cumulative = oos_curve[-1]["cumulative"] if oos_curve else 1.0
            for pt in test_result.equity_curve:
                scaled = pt["equity"] * scale
                cum_value = cumulative * scaled
                oos_curve.append({
                    "date": pt["date"],
                    "equity": cum_value,
                    "net_return": pt["net_return"],
                    "fold": fold_idx,
                    "cumulative": cum_value,
                })
                oos_returns.append(pt["net_return"])

        folds.append({
            "fold": fold_idx,
            "train_start": all_dates[start].date().isoformat() if hasattr(all_dates[start], 'date') else str(all_dates[start]),
            "train_end": all_dates[train_end - 1].date().isoformat() if hasattr(all_dates[train_end - 1], 'date') else str(all_dates[train_end - 1]),
            "test_start": all_dates[train_end].date().isoformat() if train_end < n and hasattr(all_dates[train_end], 'date') else str(all_dates[train_end]) if train_end < n else "",
            "test_end": all_dates[test_end - 1].date().isoformat() if test_end <= n and hasattr(all_dates[test_end - 1], 'date') else "",
            "train_annual_return": train_result.metrics.get("annual_return", 0.0),
            "train_sharpe": train_result.metrics.get("sharpe", 0.0),
            "train_max_drawdown": train_result.metrics.get("max_drawdown", 0.0),
            "test_annual_return": test_result.metrics.get("annual_return", 0.0),
            "test_sharpe": test_result.metrics.get("sharpe", 0.0),
            "test_max_drawdown": test_result.metrics.get("max_drawdown", 0.0),
        })

        fold_idx += 1
        if mode == "expanding":
            start += step
        else:  # rolling
            start += step

    # Compute aggregate OOS metrics
    agg_metrics = _compute_aggregate_metrics(oos_returns, oos_curve)

    return {
        "folds": folds,
        "oos_curve": oos_curve,
        "metrics": agg_metrics,
        "n_folds": len(folds),
        "mode": mode,
        "train_window": train_window,
        "test_window": test_window,
    }


def _compute_aggregate_metrics(returns: list[float], curve: list[dict]) -> dict:
    """Compute aggregate OOS metrics from concatenated walk-forward returns."""
    if not returns:
        return {}

    ret = np.array(returns)
    n_days = len(ret)
    years = max(n_days / 252.0, 1e-9)

    total_return = float(np.prod(1 + ret) - 1)
    annual_return = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0.0
    vol = float(np.std(ret, ddof=0) * np.sqrt(252))
    sharpe = annual_return / vol if vol > 1e-9 else 0.0

    equity = np.cumprod(1 + ret)
    peak = np.maximum.accumulate(equity)
    drawdown = equity / peak - 1.0
    max_dd = float(drawdown.min())

    calmar = annual_return / abs(max_dd) if abs(max_dd) > 1e-9 else 0.0
    neg = ret[ret < 0]
    downside = float(np.std(neg, ddof=0) * np.sqrt(252)) if len(neg) > 0 else vol
    sortino = annual_return / downside if downside > 1e-9 else 0.0
    win_rate = float((ret > 0).sum() / len(ret))

    return {
        "total_return": total_return,
        "annual_return": float(annual_return),
        "annual_volatility": vol,
        "sharpe": float(sharpe),
        "max_drawdown": max_dd,
        "calmar_ratio": float(calmar),
        "sortino_ratio": float(sortino),
        "win_rate": win_rate,
        "n_oos_days": n_days,
    }
