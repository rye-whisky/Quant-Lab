# -*- coding: utf-8 -*-
"""Backtest service - runs backtests via quant_lab engine."""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from dataclasses import replace

import pandas as pd

from quant_lab.backtest import BacktestEngine, run_train_test, run_single_stock
from quant_lab.walkforward import run_walkforward as _wf_run
from quant_lab.data import normalize_prices
from quant_lab.factors import compute_builtin_factors
from quant_lab.models import BacktestConfig, StrategySpec, RiskLimits
from quant_lab.storage import QuantStore
from server.schemas.api import (
    BacktestRequest, BacktestResponse, BacktestMetricsInfo,
    EquityPoint, HoldingRecord, OrderRecord, BacktestSummary,
    CompareRequest, WalkforwardRequest,
)
from server.services.strategy_service import get_saved_strategy
from server.services import data_service

_STORE = QuantStore()
_RESULTS_DIR = Path("data/quant_lab/artifacts/api_results")
_RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def run_backtest(req: BacktestRequest) -> BacktestResponse:
    prices, data_meta = _load_prices_with_meta(req)
    if prices.empty:
        raise ValueError(data_meta.get("error") or "没有可用行情数据")
    factors = compute_builtin_factors(prices)
    strategy = _resolve_strategy(req)
    config = _make_config(req)
    engine = BacktestEngine(config)
    result = engine.run(prices, factors, strategy)

    run_id = f"bt_{uuid.uuid4().hex[:12]}"
    run_ts = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    payload = result.to_dict()
    payload["run_id"] = run_id
    payload["run_date"] = run_ts
    payload["mode"] = req.mode
    payload["data_source"] = data_meta
    _RESULTS_DIR.joinpath(f"{run_id}.json").write_text(
        json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8"
    )
    _STORE.audit("api_backtest", {"run_id": run_id, "strategy_id": strategy.strategy_id})

    return _result_to_response(result, run_id=run_id, diagnostics_extra={"data_source": data_meta})


def list_results() -> list[BacktestSummary]:
    summaries: list[BacktestSummary] = []
    for path in sorted(_RESULTS_DIR.glob("*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            m = data.get("metrics", {})
            summaries.append(BacktestSummary(
                run_id=data.get("run_id", path.stem),
                strategy_id=data.get("strategy", {}).get("strategy_id", ""),
                strategy_name=data.get("strategy", {}).get("name", ""),
                run_date=data.get("run_date", ""),
                mode=data.get("mode", "stock"),
                annual_return=m.get("annual_return", 0.0),
                sharpe=m.get("sharpe", 0.0),
                max_drawdown=m.get("max_drawdown", 0.0),
                discovery_score=m.get("discovery_score", 0.0),
            ))
        except Exception:
            continue
    return summaries


def get_result(run_id: str) -> BacktestResponse | None:
    path = _RESULTS_DIR / f"{run_id}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    m = data.get("metrics", {})
    metrics = BacktestMetricsInfo(**m)
    equity_curve = [EquityPoint(**p) for p in data.get("equity_curve", [])]
    holdings = [HoldingRecord(**h) for h in data.get("holdings", [])]
    orders = [OrderRecord(**o) for o in data.get("orders", [])]
    return BacktestResponse(
        run_id=data.get("run_id", run_id),
        strategy_id=data.get("strategy", {}).get("strategy_id", ""),
        strategy_name=data.get("strategy", {}).get("name", ""),
        config=data.get("config", {}),
        metrics=metrics,
        equity_curve=equity_curve,
        holdings=holdings,
        orders=orders,
        diagnostics={**data.get("diagnostics", {}), "data_source": data.get("data_source", {})},
    )


def get_result_raw(run_id: str) -> dict | None:
    path = _RESULTS_DIR / f"{run_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def compare_strategies(req: CompareRequest) -> dict:
    """Run multiple strategies on the same data and return comparable results."""
    prices, data_meta = _load_prices_for_compare_with_meta(req)
    if prices.empty:
        return {"comparisons": [], "data_source": data_meta, "error": data_meta.get("error") or "没有可用行情数据"}
    factors = compute_builtin_factors(prices)
    results = []
    for item in req.strategies:
        strategy = _resolve_strategy_from_item(item, req)
        config = _make_config_from_req(req)
        engine = BacktestEngine(config)
        try:
            result = engine.run(prices, factors, strategy)
            results.append({
                "strategy_id": strategy.strategy_id,
                "strategy_name": strategy.name,
                "factors": strategy.factors,
                "metrics": result.metrics,
                "equity_curve": [
                    {"date": p["date"], "equity": p["equity"]}
                    for p in result.equity_curve
                ],
                "max_drawdown": result.metrics.get("max_drawdown", 0.0),
            })
        except Exception as e:
            results.append({
                "strategy_id": strategy.strategy_id,
                "strategy_name": strategy.name,
                "factors": strategy.factors,
                "error": str(e),
            })
    return {"comparisons": results, "data_source": data_meta}


def run_walkforward(req: WalkforwardRequest) -> dict:
    """Run walk-forward backtest."""
    prices, data_meta = _load_prices_for_wf_with_meta(req)
    if prices.empty:
        return {"error": data_meta.get("error") or "没有可用行情数据", "data_source": data_meta}
    factors = compute_builtin_factors(prices)
    strategy = _resolve_strategy_wf(req)
    config = _make_config_wf(req)
    engine = BacktestEngine(config)
    wf_result = _wf_run(
        engine, prices, factors, strategy,
        mode=req.wf_mode,
        train_window=req.train_window,
        test_window=req.test_window,
        step=req.step,
    )
    wf_result["data_source"] = data_meta
    return wf_result


# ---- Internal helpers ----

def _make_config(req: BacktestRequest) -> BacktestConfig:
    return BacktestConfig(
        initial_cash=req.initial_cash, rebalance=req.rebalance, weighting=req.weighting,
        commission_rate=req.commission_rate, stamp_tax_rate=req.stamp_tax_rate,
        slippage_rate=req.slippage_rate, backtest_mode=req.backtest_mode,
    )


def _make_config_from_req(req: CompareRequest) -> BacktestConfig:
    return BacktestConfig(
        initial_cash=req.initial_cash, rebalance=req.rebalance, weighting=req.weighting,
        commission_rate=req.commission_rate,
    )


def _make_config_wf(req: WalkforwardRequest) -> BacktestConfig:
    return BacktestConfig(
        initial_cash=req.initial_cash, rebalance=req.rebalance, weighting=req.weighting,
        commission_rate=req.commission_rate,
    )


def _result_to_response(result, run_id: str = "", diagnostics_extra: dict | None = None) -> BacktestResponse:
    metrics = BacktestMetricsInfo(**result.metrics)
    equity_curve = [EquityPoint(**p) for p in result.equity_curve]
    holdings = [HoldingRecord(**h) for h in result.holdings]
    orders = [OrderRecord(**o) for o in result.orders]
    benchmark_curve = [dict(date=p.get("date",""), equity=p.get("equity",0)) for p in (result.benchmark_curve or [])]
    return BacktestResponse(
        run_id=run_id,
        strategy_id=result.strategy.strategy_id, strategy_name=result.strategy.name,
        config=result.to_dict().get("config",{}), metrics=metrics,
        equity_curve=equity_curve, holdings=holdings, orders=orders,
        diagnostics={**result.diagnostics, "benchmark_curve": benchmark_curve, **(diagnostics_extra or {})},
        benchmark_curve=benchmark_curve, is_oos=result.is_oos,
    )


def _load_prices(req: BacktestRequest) -> pd.DataFrame:
    return _load_prices_with_meta(req)[0]


def _load_prices_with_meta(req: BacktestRequest) -> tuple[pd.DataFrame, dict]:
    return data_service.load_market_prices(req)


def _requested_symbols(req: BacktestRequest) -> list[str]:
    if req.mode == "future":
        return req.symbols or ([req.future] if req.future else [])
    if req.mode == "index" and req.index:
        try:
            if getattr(req, "index_mode", "constituents") == "index":
                return [req.index]
            return [item["symbol"] for item in data_service.get_local_index_constituents(req.index) or data_service.get_index_constituents(req.index)][:200]
        except Exception:
            return []
    return req.symbols if req.symbols else []


def _effective_data_source(req: BacktestRequest | CompareRequest | WalkforwardRequest) -> str:
    if getattr(req, "use_demo_data", False):
        return "demo"
    return getattr(req, "data_source", "auto")


def _load_prices_for_compare(req: CompareRequest) -> pd.DataFrame:
    return _load_prices_for_compare_with_meta(req)[0]


def _load_prices_for_compare_with_meta(req: CompareRequest) -> tuple[pd.DataFrame, dict]:
    return data_service.load_market_prices(req)


def _load_prices_for_wf(req: WalkforwardRequest) -> pd.DataFrame:
    return _load_prices_for_wf_with_meta(req)[0]


def _load_prices_for_wf_with_meta(req: WalkforwardRequest) -> tuple[pd.DataFrame, dict]:
    return data_service.load_market_prices(req)


def run_backtest_train_test(req: BacktestRequest) -> dict:
    """Run backtest with train/test split."""
    prices, data_meta = _load_prices_with_meta(req)
    if prices.empty:
        raise ValueError(data_meta.get("error") or "没有可用行情数据")
    factors = compute_builtin_factors(prices)
    strategy = _resolve_strategy(req)
    config = _make_config(req)
    engine = BacktestEngine(config)
    results = run_train_test(engine, prices, factors, strategy)
    train_resp = _result_to_response(results["train"], diagnostics_extra={"data_source": data_meta})
    test_resp = _result_to_response(results["test"], diagnostics_extra={"data_source": data_meta})
    return {"train": train_resp, "test": test_resp}


def run_backtest_single_stock(req: BacktestRequest) -> BacktestResponse:
    """Run single-stock backtest."""
    prices, data_meta = _load_prices_with_meta(req)
    if prices.empty:
        raise ValueError(data_meta.get("error") or "没有可用行情数据")
    factors = compute_builtin_factors(prices)
    strategy = _resolve_strategy(req)
    config = _make_config(req)
    engine = BacktestEngine(config)
    result = run_single_stock(engine, prices, factors, strategy, req.buy_threshold, req.sell_threshold)
    return _result_to_response(result, diagnostics_extra={"data_source": data_meta})


def _resolve_strategy(req: BacktestRequest) -> StrategySpec:
    if req.strategy_id:
        info = get_saved_strategy(req.strategy_id)
        if info:
            return StrategySpec(
                strategy_id=info.strategy_id,
                name=info.name,
                factors=info.factors,
                logic_tree=info.logic_tree,
                exit_logic_tree=info.exit_logic_tree,
                rebalance=info.rebalance,
                weighting=info.weighting,
                top_n=info.top_n,
            )
    if req.factor_weights:
        weights = req.factor_weights
        name = req.strategy_name or "Custom API strategy"
        total = sum(abs(v) for v in weights.values()) or 1.0
        normed = {k: v / total for k, v in weights.items()}
        return StrategySpec(
            strategy_id=f"api_{uuid.uuid4().hex[:8]}",
            name=name,
            factors=normed,
            logic_tree=req.logic_tree,
            exit_logic_tree=req.exit_logic_tree,
            rebalance=req.rebalance,
            weighting=req.weighting,
            top_n=req.top_n,
        )
    return StrategySpec(
        strategy_id="default_momentum",
        name="Default momentum",
        factors={"momentum_60": 0.5, "volatility_20": 0.3, "liquidity": 0.2},
        rebalance=req.rebalance,
        weighting=req.weighting,
        top_n=req.top_n,
    )


def _resolve_strategy_from_item(item, req: CompareRequest) -> StrategySpec:
    """Resolve strategy from a CompareStrategyItem."""
    if item.strategy_id:
        info = get_saved_strategy(item.strategy_id)
        if info:
            return StrategySpec(
                strategy_id=info.strategy_id,
                name=info.name,
                factors=info.factors,
                logic_tree=info.logic_tree,
                exit_logic_tree=info.exit_logic_tree,
                rebalance=info.rebalance or req.rebalance,
                weighting=info.weighting or req.weighting,
                top_n=info.top_n or req.top_n,
            )
    if item.factor_weights:
        weights = item.factor_weights
        name = item.strategy_name or "Compare strategy"
        total = sum(abs(v) for v in weights.values()) or 1.0
        normed = {k: v / total for k, v in weights.items()}
        return StrategySpec(
            strategy_id=f"cmp_{uuid.uuid4().hex[:8]}",
            name=name,
            factors=normed,
            logic_tree=item.logic_tree,
            exit_logic_tree=item.exit_logic_tree,
            rebalance=req.rebalance,
            weighting=req.weighting,
            top_n=req.top_n,
        )
    return StrategySpec(
        strategy_id="default_momentum",
        name="Default momentum",
        factors={"momentum_60": 0.5, "volatility_20": 0.3, "liquidity": 0.2},
        rebalance=req.rebalance,
        weighting=req.weighting,
        top_n=req.top_n,
    )


def _resolve_strategy_wf(req: WalkforwardRequest) -> StrategySpec:
    """Resolve strategy for walk-forward backtest."""
    if req.strategy_id:
        info = get_saved_strategy(req.strategy_id)
        if info:
            return StrategySpec(
                strategy_id=info.strategy_id,
                name=info.name,
                factors=info.factors,
                logic_tree=info.logic_tree,
                exit_logic_tree=info.exit_logic_tree,
                rebalance=info.rebalance,
                weighting=info.weighting,
                top_n=info.top_n,
            )
    if req.factor_weights:
        weights = req.factor_weights
        name = req.strategy_name or "Walkforward strategy"
        total = sum(abs(v) for v in weights.values()) or 1.0
        normed = {k: v / total for k, v in weights.items()}
        return StrategySpec(
            strategy_id=f"wf_{uuid.uuid4().hex[:8]}",
            name=name,
            factors=normed,
            logic_tree=req.logic_tree,
            exit_logic_tree=req.exit_logic_tree,
            rebalance=req.rebalance,
            weighting=req.weighting,
            top_n=req.top_n,
        )
    return StrategySpec(
        strategy_id="default_momentum",
        name="Default momentum",
        factors={"momentum_60": 0.5, "volatility_20": 0.3, "liquidity": 0.2},
        rebalance=req.rebalance,
        weighting=req.weighting,
        top_n=req.top_n,
    )

