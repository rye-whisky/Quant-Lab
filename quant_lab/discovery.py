from __future__ import annotations

import hashlib
from itertools import combinations

import pandas as pd

from quant_lab.backtest import BacktestEngine
from quant_lab.composer import generate_strategy_specs
from quant_lab.factors import FACTOR_COLUMNS
from quant_lab.models import BacktestConfig, BacktestResult, RiskLimits, StrategySpec
from quant_lab.storage import QuantStore


DEFAULT_THESES = {
    "value": "cheap valuation mean reversion",
    "quality": "high-quality firms compound more reliably",
    "growth": "earnings growth persistence",
    "momentum": "medium-term trend continuation",
    "low_vol": "lower volatility improves risk-adjusted return",
    "liquidity": "liquidity supports tradability and capacity",
    "money_flow": "capital flow confirms demand",
    "event_sentiment": "fresh information improves near-term odds",
}


def generate_factor_wheel(max_strategies: int = 24) -> list[StrategySpec]:
    specs: list[StrategySpec] = []
    seeds = [
        {"value": 0.35, "quality": 0.25, "momentum": 0.25, "low_vol": 0.15},
        {"momentum": 0.35, "money_flow": 0.25, "liquidity": 0.2, "event_sentiment": 0.2},
        {"quality": 0.35, "growth": 0.25, "value": 0.2, "low_vol": 0.2},
        {"value": 0.3, "growth": 0.25, "money_flow": 0.2, "momentum": 0.25},
    ]
    for weights in seeds:
        specs.append(_make_spec(weights))
    for combo in combinations(FACTOR_COLUMNS, 3):
        weights = {name: 1.0 / 3.0 for name in combo}
        specs.append(_make_spec(weights))
        if len(specs) >= max_strategies:
            break
    return specs[:max_strategies]


def discover(
    prices: pd.DataFrame,
    factors: pd.DataFrame,
    store: QuantStore,
    config: BacktestConfig | None = None,
    max_strategies: int = 24,
    families: list[str] | None = None,
) -> list[BacktestResult]:
    engine = BacktestEngine(config)
    results = []
    specs = generate_strategy_specs(families=families, max_strategies=max_strategies)
    if not specs:
        specs = generate_factor_wheel(max_strategies=max_strategies)
    for spec in specs:
        result = engine.run(prices, factors, spec)
        results.append(result)
        store.write_json(f"backtests/{spec.strategy_id}.json", result.to_dict())
        store.audit("backtest_completed", {"strategy_id": spec.strategy_id, "metrics": result.metrics})
    ranked = sorted(results, key=lambda item: item.metrics.get("discovery_score", -999), reverse=True)
    registry = {"strategies": [item.strategy.to_dict() for item in ranked], "research_only": True}
    store.write_json("strategies.json", registry)
    leaderboard = pd.DataFrame(
        [
            {
                "strategy_id": item.strategy.strategy_id,
                "name": item.strategy.name,
                "family": item.strategy.family,
                "template_id": item.strategy.template_id,
                "description": item.strategy.description,
                "logic": item.strategy.logic,
                "risk_profile": item.strategy.risk_profile,
                "best_market": item.strategy.best_market,
                "failure_modes": item.strategy.failure_modes,
                **item.metrics,
            }
            for item in ranked
        ]
    )
    store.write_table("strategy_leaderboard", leaderboard)
    return ranked


def _make_spec(weights: dict[str, float]) -> StrategySpec:
    basis = ",".join(f"{k}:{v:.3f}" for k, v in sorted(weights.items()))
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:10]
    names = " + ".join(weights)
    thesis = "; ".join(DEFAULT_THESES.get(name, name) for name in weights)
    return StrategySpec(
        strategy_id=f"mf_{digest}",
        name=f"Multi-factor wheel: {names}",
        factors=weights,
        top_n=30,
        risk_limits=RiskLimits(max_names=30, min_names=5, max_single_weight=0.1),
        thesis=thesis,
    )
