from __future__ import annotations

import hashlib
import json
from itertools import product
from typing import Any

from quant_lab.factor_registry import FACTOR_REGISTRY
from quant_lab.logic import validate_logic_tree
from quant_lab.models import RiskLimits, StrategySpec, StrategyTemplate
from quant_lab.strategy_registry import list_strategy_templates


BASE_FACTORS = {"value", "quality", "growth", "liquidity", "money_flow", "event_sentiment"}


def compose_strategy(
    factor_weights: dict[str, float],
    name: str,
    family: str = "custom",
    top_n: int = 30,
    rebalance: str = "monthly",
    logic_tree: dict[str, Any] | None = None,
    exit_logic_tree: dict[str, Any] | None = None,
) -> StrategySpec:
    unknown = [factor for factor in factor_weights if factor not in FACTOR_REGISTRY and factor not in BASE_FACTORS]
    if unknown:
        raise ValueError(f"Unknown factors: {unknown}")
    validate_logic_tree(logic_tree)
    validate_logic_tree(exit_logic_tree)
    strategy_id = _strategy_id(
        "custom",
        name,
        factor_weights,
        {
            "rebalance": rebalance,
            "top_n": top_n,
            "logic_tree": _stable_json(logic_tree),
            "exit_logic_tree": _stable_json(exit_logic_tree),
        },
    )
    return StrategySpec(
        strategy_id=strategy_id,
        name=name,
        factors=factor_weights,
        rebalance=rebalance,  # type: ignore[arg-type]
        top_n=top_n,
        risk_limits=RiskLimits(max_names=top_n, min_names=max(3, min(10, top_n // 3)), max_single_weight=min(0.15, 2 / max(top_n, 1))),
        logic_tree=logic_tree,
        exit_logic_tree=exit_logic_tree,
        thesis=f"Custom factor mix: {', '.join(factor_weights)}",
        family=family,
        template_id="custom",
        params={"rebalance": rebalance, "top_n": top_n},
        description="Custom factor strategy with optional logical filters.",
        logic="Filter candidates with logic_tree, then rank by weighted factor score.",
        risk_profile="Depends on selected factors and logical filters; validate out of sample.",
        best_market="Market regimes aligned with the selected factors and conditions.",
        failure_modes="Factor crowding, regime changes, overly strict filters, and overfitting.",
        source="manual_compose",
    )


def generate_strategy_specs(
    families: list[str] | None = None,
    max_strategies: int = 300,
) -> list[StrategySpec]:
    selected_families = set(families or [])
    templates = [
        template for template in list_strategy_templates()
        if not selected_families or template.family in selected_families or template.template_id in selected_families
    ]
    specs: list[StrategySpec] = []
    for template in templates:
        for params in _expand_params(template.default_params):
            factors = _render_factor_rules(template.factor_rules, params)
            if not factors:
                continue
            rebalance = params.get("rebalance", "monthly")
            spec = StrategySpec(
                strategy_id=_strategy_id(template.template_id, template.name, factors, params),
                name=_strategy_name(template, params),
                factors=factors,
                rebalance=rebalance,
                top_n=int(params.get("top_n", 30)),
                risk_limits=RiskLimits(max_names=int(params.get("top_n", 30)), min_names=5, max_single_weight=0.1),
                logic_tree=template.logic_tree,
                exit_logic_tree=template.exit_logic_tree,
                thesis=template.description,
                family=template.family,
                template_id=template.template_id,
                params=params,
                description=template.description,
                logic=template.logic,
                risk_profile=template.risk_profile,
                best_market=template.best_market,
                failure_modes=template.failure_modes,
                source="template_grid",
            )
            specs.append(spec)
            if len(specs) >= max_strategies:
                return specs
    return specs[:max_strategies]


def _expand_params(default_params: dict[str, Any]) -> list[dict[str, Any]]:
    if not default_params:
        return [{}]
    keys = list(default_params)
    values = [value if isinstance(value, list) else [value] for value in default_params.values()]
    expanded = [dict(zip(keys, combo)) for combo in product(*values)]
    filtered = []
    for params in expanded:
        fast = params.get("fast")
        slow = params.get("slow")
        window = params.get("window")
        long = params.get("long")
        short = params.get("short")
        if fast and slow and int(fast) >= int(slow):
            continue
        if fast and window and int(fast) >= int(window):
            continue
        if short and long and int(short) >= int(long):
            continue
        filtered.append(params)
    return filtered or [{}]


def _render_factor_rules(rules: dict[str, float], params: dict[str, Any]) -> dict[str, float]:
    rendered: dict[str, float] = {}
    aliases = {"liquidity": "liquidity"}
    for pattern, weight in rules.items():
        try:
            factor_id = pattern.format(**params)
        except KeyError:
            factor_id = pattern
        factor_id = aliases.get(factor_id, factor_id)
        if factor_id not in FACTOR_REGISTRY and factor_id not in BASE_FACTORS:
            continue
        rendered[factor_id] = weight
    total = sum(abs(v) for v in rendered.values()) or 1.0
    return {key: value / total for key, value in rendered.items()}


def _strategy_id(template_id: str, name: str, factors: dict[str, float], params: dict[str, Any]) -> str:
    basis = "|".join(
        [
            template_id,
            name,
            ",".join(f"{k}:{v:.4f}" for k, v in sorted(factors.items())),
            ",".join(f"{k}:{v}" for k, v in sorted(params.items())),
        ]
    )
    return f"st_{hashlib.sha1(basis.encode('utf-8')).hexdigest()[:12]}"


def _stable_json(value: dict[str, Any] | None) -> str:
    if value is None:
        return ""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _strategy_name(template: StrategyTemplate, params: dict[str, Any]) -> str:
    suffix = ", ".join(f"{key}={value}" for key, value in sorted(params.items()))
    return f"{template.name} ({suffix})" if suffix else template.name
