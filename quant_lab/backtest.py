from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pandas as pd

from quant_lab.data import normalize_prices, validate_no_future_data
from quant_lab.factors import composite_score
from quant_lab.logic import evaluate_logic_tree
from quant_lab.models import BacktestConfig, BacktestResult, StrategySpec


class BacktestEngine:
    def __init__(self, config: BacktestConfig | None = None) -> None:
        self.config = config or BacktestConfig()

    def run(self, prices: pd.DataFrame, factors: pd.DataFrame, strategy: StrategySpec, is_oos: bool = False) -> BacktestResult:
        prices = normalize_prices(prices)
        factors = factors.copy()
        factors["date"] = pd.to_datetime(factors["date"])
        factors["as_of_date"] = pd.to_datetime(factors.get("as_of_date", factors["date"]))
        factors["symbol"] = factors["symbol"].astype(str)
        validate_no_future_data(factors)
        strategy = replace(strategy, rebalance=strategy.rebalance or self.config.rebalance)

        returns = _daily_returns(prices)
        trading_dates = list(returns.index)
        rebalance_dates = _rebalance_dates(trading_dates, strategy.rebalance)
        target_weights = pd.DataFrame(np.nan, index=returns.index, columns=returns.columns)
        holdings_records: list[dict] = []

        for date in rebalance_dates:
            snapshot = self._eligible_snapshot(factors, date, strategy)
            if snapshot.empty:
                continue
            selected = self._select(snapshot, strategy)
            if selected.empty:
                continue
            target_weights.loc[date] = 0.0
            if strategy.exit_logic_tree:
                exit_mask = evaluate_logic_tree(factors, date, strategy.exit_logic_tree)
                exit_symbols = set(factors.loc[exit_mask.index[exit_mask], "symbol"].astype(str))
                selected = selected[~selected["symbol"].astype(str).isin(exit_symbols)]
                if selected.empty:
                    continue
            weights = self._weights(selected, strategy)
            target_weights.loc[date, weights.index] = weights.values
            for symbol, weight in weights.items():
                holdings_records.append({"date": date.date().isoformat(), "symbol": symbol, "target_weight": float(weight)})

        target_weights = target_weights.ffill().fillna(0.0)
        effective_weights = target_weights.shift(1).fillna(0.0)
        portfolio_return = (effective_weights * returns).sum(axis=1)
        costs, order_records = self._transaction_costs(effective_weights)
        net_return = portfolio_return - costs
        equity = (1.0 + net_return).cumprod() * self.config.initial_cash
        metrics = _metrics(net_return, equity, target_weights, factors, strategy)
        curve = [
            {
                "date": idx.date().isoformat(),
                "equity": float(value),
                "net_return": float(net_return.loc[idx]),
                "cost": float(costs.loc[idx]),
            }
            for idx, value in equity.items()
        ]
        diagnostics = {
            "rebalance_dates": [d.date().isoformat() for d in rebalance_dates],
            "disclaimer": "Signals are lagged one trading day to reduce look-ahead risk.",
        }
        # Benchmark curve
        benchmark_curve = self._compute_benchmark(prices, trading_dates)
        diagnostics["benchmark_curve"] = benchmark_curve

        return BacktestResult(strategy, self.config, metrics, curve, holdings_records, order_records, diagnostics, benchmark_curve, is_oos)

    def _eligible_snapshot(self, factors: pd.DataFrame, date: pd.Timestamp, strategy: StrategySpec) -> pd.DataFrame:
        snap = factors[factors["date"] == date].copy()
        limits = strategy.risk_limits
        if limits.require_tradable and "tradable" in snap.columns:
            snap = snap[snap["tradable"].fillna(False).astype(bool)]
        if limits.exclude_st and "is_st" in snap.columns:
            snap = snap[~snap["is_st"].fillna(False).astype(bool)]
        if limits.avoid_limit_locked:
            for col in ["limit_up", "limit_down"]:
                if col in snap.columns:
                    snap = snap[~snap[col].fillna(False).astype(bool)]
        for col, rule in strategy.filters.items():
            if col not in snap.columns:
                continue
            if isinstance(rule, dict):
                if "min" in rule:
                    snap = snap[snap[col] >= rule["min"]]
                if "max" in rule:
                    snap = snap[snap[col] <= rule["max"]]
                if "in" in rule:
                    snap = snap[snap[col].isin(rule["in"])]
        if strategy.logic_tree:
            logic_mask = evaluate_logic_tree(factors, date, strategy.logic_tree)
            allowed_symbols = set(factors.loc[logic_mask.index[logic_mask], "symbol"].astype(str))
            snap = snap[snap["symbol"].astype(str).isin(allowed_symbols)]
        snap["score"] = composite_score(snap, strategy.factors)
        return snap.sort_values("score", ascending=False)

    def _select(self, snapshot: pd.DataFrame, strategy: StrategySpec) -> pd.DataFrame:
        top_n = min(strategy.top_n, strategy.risk_limits.max_names)
        selected = snapshot.head(top_n)
        if len(selected) < strategy.risk_limits.min_names:
            return pd.DataFrame()
        return selected

    def _weights(self, selected: pd.DataFrame, strategy: StrategySpec) -> pd.Series:
        selected = selected.set_index("symbol")
        if strategy.weighting == "equal":
            weights = pd.Series(1.0 / len(selected), index=selected.index)
        else:
            raw = selected["score"].clip(lower=0.0)
            if raw.sum() <= 0:
                weights = pd.Series(1.0 / len(selected), index=selected.index)
            else:
                weights = raw / raw.sum()
        cap = strategy.risk_limits.max_single_weight
        weights = weights.clip(upper=cap)
        return weights / weights.sum()

    def _transaction_costs(self, effective_weights: pd.DataFrame) -> tuple[pd.Series, list[dict]]:
        diff = effective_weights.diff().fillna(effective_weights)
        buy = diff.clip(lower=0.0)
        sell = (-diff.clip(upper=0.0))
        turnover = buy.sum(axis=1) + sell.sum(axis=1)
        costs = turnover * (self.config.commission_rate + self.config.slippage_rate) + sell.sum(axis=1) * self.config.stamp_tax_rate
        orders: list[dict] = []
        for date, row in diff.iterrows():
            for symbol, delta in row[row.abs() > 1e-12].items():
                orders.append(
                    {
                        "date": date.date().isoformat(),
                        "symbol": symbol,
                        "side": "buy" if delta > 0 else "sell",
                        "target_weight_delta": float(delta),
                        "research_only": True,
                    }
                )
        return costs, orders


    def _compute_benchmark(self, prices: pd.DataFrame, trading_dates: list) -> list[dict[str, Any]]:
        """Compute equal-weight benchmark curve from all symbols."""
        try:
            close_pivot = prices.pivot(index="date", columns="symbol", values="close").sort_index()
            bm_returns = close_pivot.pct_change().fillna(0.0).mean(axis=1)
            bm_equity = (1.0 + bm_returns).cumprod() * self.config.initial_cash
            return [
                {"date": idx.date().isoformat(), "equity": float(val), "return": float(bm_returns.loc[idx])}
                for idx, val in bm_equity.items()
            ]
        except Exception:
            return []


def run_train_test(engine: BacktestEngine, prices: pd.DataFrame, factors: pd.DataFrame, strategy: StrategySpec) -> dict[str, BacktestResult]:
    """Run backtest with train/test split."""
    dates = sorted(prices["date"].unique())
    split_idx = int(len(dates) * engine.config.train_ratio)
    train_prices = prices[prices["date"].isin(dates[:split_idx])]
    test_prices = prices[prices["date"].isin(dates[split_idx:])]
    train_factors = factors[factors["date"].isin(dates[:split_idx])]
    test_factors = factors[factors["date"].isin(dates[split_idx:])]
    train_result = engine.run(train_prices, train_factors, strategy, is_oos=False)
    test_result = engine.run(test_prices, test_factors, strategy, is_oos=True)
    return {"train": train_result, "test": test_result}



def run_single_stock(engine: BacktestEngine, prices: pd.DataFrame, factors: pd.DataFrame, strategy: StrategySpec, buy_threshold: float = 0.5, sell_threshold: float = -0.3) -> BacktestResult:
    """Run backtest for a single stock using factor score thresholds for buy/sell signals."""
    prices = normalize_prices(prices)
    factors = factors.copy()
    factors["date"] = pd.to_datetime(factors["date"])
    factors["as_of_date"] = pd.to_datetime(factors.get("as_of_date", factors["date"]))
    validate_no_future_data(factors)
    symbols = factors["symbol"].unique()
    if len(symbols) == 0:
        raise ValueError("No symbols in factor data")
    symbol = symbols[0]
    sym_factors = factors[factors["symbol"] == symbol].sort_values("date").reset_index(drop=True)
    from quant_lab.factors import composite_score
    scores = composite_score(sym_factors, strategy.factors)
    sym_factors = sym_factors.copy()
    sym_factors["score"] = scores
    close_map = prices[prices["symbol"] == symbol].set_index("date")["close"].sort_index()
    ret = close_map.pct_change().fillna(0.0)
    position = pd.Series(0.0, index=ret.index)
    holding = False
    for i in range(len(sym_factors)):
        date = sym_factors.iloc[i]["date"]
        score = sym_factors.iloc[i].get("score", float("nan"))
        if pd.isna(score):
            continue
        if not holding and score > buy_threshold:
            holding = True
        elif holding and score < sell_threshold:
            holding = False
        if date in position.index:
            position.loc[date] = 1.0 if holding else 0.0
    position = position.shift(1).fillna(0.0)
    net_ret = position * ret
    costs = position.diff().abs().fillna(0) * (engine.config.commission_rate + engine.config.slippage_rate)
    net_ret = net_ret - costs
    equity = (1.0 + net_ret).cumprod() * engine.config.initial_cash
    config = replace(strategy, rebalance=strategy.rebalance or engine.config.rebalance)
    curve = [{"date": idx.date().isoformat(), "equity": float(equity.loc[idx]), "net_return": float(net_ret.loc[idx]), "cost": float(costs.loc[idx])} for idx in equity.index]
    metrics_dict = _metrics(net_ret, equity, pd.DataFrame({"score": position}), factors, strategy)
    diagnostics = {"mode": "single_stock", "symbol": symbol, "buy_threshold": buy_threshold, "sell_threshold": sell_threshold}
    benchmark_curve = engine._compute_benchmark(prices, sorted(prices["date"].unique()))
    return BacktestResult(strategy, engine.config, metrics_dict, curve, [], [], diagnostics, benchmark_curve, False)



def _daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    close = prices.pivot(index="date", columns="symbol", values="close").sort_index()
    return close.pct_change().fillna(0.0)


def _rebalance_dates(dates: list[pd.Timestamp], frequency: str) -> list[pd.Timestamp]:
    if not dates:
        return []
    idx = pd.DatetimeIndex(dates)
    if frequency == "daily":
        return list(idx)
    if frequency == "weekly":
        periods = idx.to_period("W")
    else:
        periods = idx.to_period("M")
    marker = pd.Series(idx, index=idx).groupby(periods).first()
    return list(pd.DatetimeIndex(marker.values))


def _metrics(
    net_return: pd.Series,
    equity: pd.Series,
    target_weights: pd.DataFrame,
    factors: pd.DataFrame,
    strategy: StrategySpec,
) -> dict[str, float]:
    if net_return.empty:
        return {}
    years = max(len(net_return) / 252.0, 1e-9)
    total_return = equity.iloc[-1] / equity.iloc[0] - 1.0 if equity.iloc[0] else 0.0
    annual_return = (1.0 + total_return) ** (1.0 / years) - 1.0
    vol = net_return.std(ddof=0) * math.sqrt(252)
    sharpe = annual_return / vol if vol else 0.0
    drawdown = equity / equity.cummax() - 1.0
    turnover = target_weights.diff().abs().sum(axis=1).mean()
    ic, rank_ic = _information_coefficients(factors, strategy)
    stability = _split_stability(net_return)
    capacity_penalty = min(1.0, float(turnover) / max(strategy.risk_limits.max_turnover, 1e-9))
    score = (
        annual_return
        - abs(drawdown.min()) * 0.7
        + sharpe * 0.1
        + stability * 0.1
        + rank_ic * 0.3
        - capacity_penalty * 0.1
    )
    # Extended metrics
    calmar_ratio = annual_return / abs(drawdown.min()) if abs(drawdown.min()) > 1e-9 else 0.0
    negative_returns = net_return[net_return < 0]
    downside_dev = negative_returns.std(ddof=0) * math.sqrt(252) if len(negative_returns) > 0 else vol
    sortino_ratio = annual_return / downside_dev if downside_dev else 0.0
    win_rate = float((net_return > 0).sum() / max(len(net_return), 1))
    avg_win = float(negative_returns.abs().mean()) if len(negative_returns) > 0 else 0.0
    avg_gain = float(net_return[net_return > 0].mean()) if (net_return > 0).any() else 0.0
    profit_loss_ratio = avg_gain / avg_win if avg_win > 1e-9 else 0.0
    dd_min_idx = drawdown.idxmin() if not drawdown.empty else None
    if dd_min_idx is not None:
        peak_before = equity[:dd_min_idx].idxmax() if dd_min_idx > equity.index[0] else equity.index[0]
        max_dd_duration = int((dd_min_idx - peak_before).days) if hasattr(dd_min_idx - peak_before, 'days') else 0
    else:
        max_dd_duration = 0

    return {
        "total_return": float(total_return),
        "annual_return": float(annual_return),
        "annual_volatility": float(vol),
        "sharpe": float(sharpe),
        "max_drawdown": float(drawdown.min()),
        "avg_turnover": float(turnover),
        "ic": float(ic),
        "rank_ic": float(rank_ic),
        "stability": float(stability),
        "capacity_penalty": float(capacity_penalty),
        "discovery_score": float(score),
        "calmar_ratio": float(calmar_ratio),
        "sortino_ratio": float(sortino_ratio),
        "win_rate": float(win_rate),
        "profit_loss_ratio": float(profit_loss_ratio),
        "max_drawdown_duration": int(max_dd_duration),
    }


def _information_coefficients(factors: pd.DataFrame, strategy: StrategySpec) -> tuple[float, float]:
    data = factors.copy()
    if "forward_return" not in data.columns:
        return 0.0, 0.0
    data["score"] = data[list(strategy.factors.keys())].mul(pd.Series(strategy.factors)).sum(axis=1)
    ic_values = []
    rank_values = []
    for _, group in data.groupby("date"):
        if group["score"].nunique() < 2 or group["forward_return"].nunique() < 2:
            continue
        ic_values.append(group["score"].corr(group["forward_return"]))
        rank_values.append(group["score"].corr(group["forward_return"], method="spearman"))
    return float(np.nanmean(ic_values)) if ic_values else 0.0, float(np.nanmean(rank_values)) if rank_values else 0.0


def _split_stability(net_return: pd.Series) -> float:
    if len(net_return) < 30:
        return 0.0
    splits = np.array_split(net_return.to_numpy(), 3)
    annual = []
    for split in splits:
        if len(split) == 0:
            continue
        total = np.prod(1 + split) - 1
        annual.append((1 + total) ** (252 / len(split)) - 1)
    if not annual:
        return 0.0
    return float(np.mean(annual) / (np.std(annual) + 1e-9))
