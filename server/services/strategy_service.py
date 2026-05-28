"""Strategy service – wraps quant_lab strategy registry, composer, and storage."""
from __future__ import annotations

from quant_lab.strategy_registry import list_strategy_templates, get_strategy_template
from quant_lab.composer import compose_strategy
from quant_lab.storage import QuantStore
from server.schemas.api import StrategyTemplateInfo, StrategyInfo, ComposeRequest

_STORE = QuantStore()


def get_templates() -> list[StrategyTemplateInfo]:
    templates = list_strategy_templates()
    return [
        StrategyTemplateInfo(
            template_id=t.template_id,
            name=t.name,
            family=t.family,
            description=t.description,
            logic=t.logic,
            logic_tree=t.logic_tree,
            exit_logic_tree=t.exit_logic_tree,
            factor_rules=t.factor_rules,
            default_params=t.default_params,
            risk_profile=t.risk_profile,
            best_market=t.best_market,
            failure_modes=t.failure_modes,
        )
        for t in templates
    ]


def get_template(template_id: str) -> StrategyTemplateInfo | None:
    t = get_strategy_template(template_id)
    if t is None:
        return None
    return StrategyTemplateInfo(
        template_id=t.template_id,
        name=t.name,
        family=t.family,
        description=t.description,
        logic=t.logic,
        logic_tree=t.logic_tree,
        exit_logic_tree=t.exit_logic_tree,
        factor_rules=t.factor_rules,
        default_params=t.default_params,
        risk_profile=t.risk_profile,
        best_market=t.best_market,
        failure_modes=t.failure_modes,
    )


def compose_new_strategy(req: ComposeRequest) -> StrategyInfo:
    spec = compose_strategy(
        factor_weights=req.factor_weights,
        name=req.name,
        family=req.family,
        top_n=req.top_n,
        rebalance=req.rebalance,
        logic_tree=req.logic_tree,
        exit_logic_tree=req.exit_logic_tree,
    )
    _save_strategy(spec)
    return _spec_to_info(spec)


def get_saved_strategies() -> list[StrategyInfo]:
    registry = _STORE.read_json("strategies.json")
    strategies = registry.get("strategies", [])
    return [_dict_to_info(s) for s in strategies]


def get_saved_strategy(strategy_id: str) -> StrategyInfo | None:
    for info in get_saved_strategies():
        if info.strategy_id == strategy_id:
            return info
    return None


def _spec_to_info(spec) -> StrategyInfo:
    return StrategyInfo(
        strategy_id=spec.strategy_id,
        name=spec.name,
        factors=spec.factors,
        logic_tree=spec.logic_tree,
        exit_logic_tree=spec.exit_logic_tree,
        rebalance=spec.rebalance,
        weighting=spec.weighting,
        top_n=spec.top_n,
        family=spec.family,
        template_id=spec.template_id,
        description=spec.description,
        logic=spec.logic,
        risk_profile=spec.risk_profile,
        best_market=spec.best_market,
        failure_modes=spec.failure_modes,
        created_at=spec.created_at,
    )


def _dict_to_info(d: dict) -> StrategyInfo:
    return StrategyInfo(
        strategy_id=d.get("strategy_id", ""),
        name=d.get("name", ""),
        factors=d.get("factors", {}),
        logic_tree=d.get("logic_tree"),
        exit_logic_tree=d.get("exit_logic_tree"),
        rebalance=d.get("rebalance", "monthly"),
        weighting=d.get("weighting", "score"),
        top_n=d.get("top_n", 30),
        family=d.get("family", ""),
        template_id=d.get("template_id", ""),
        description=d.get("description", ""),
        logic=d.get("logic", ""),
        risk_profile=d.get("risk_profile", ""),
        best_market=d.get("best_market", ""),
        failure_modes=d.get("failure_modes", ""),
        created_at=d.get("created_at", ""),
    )


def _save_strategy(spec) -> None:
    registry = _STORE.read_json("strategies.json") or {"strategies": [], "research_only": True}
    existing = [item for item in registry.get("strategies", []) if item.get("strategy_id") != spec.strategy_id]
    registry["strategies"] = [spec.to_dict()] + existing
    registry["research_only"] = True
    _STORE.write_json("strategies.json", registry)
    _STORE.audit("strategy_composed", {"strategy_id": spec.strategy_id, "has_logic": bool(spec.logic_tree)})
