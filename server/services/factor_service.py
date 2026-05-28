"""Factor service – wraps quant_lab factor registry."""
from __future__ import annotations

from quant_lab.factor_registry import FACTOR_REGISTRY, list_factor_definitions, get_factor_definition
from server.schemas.api import FactorInfo, FactorCategory

CATEGORY_LABELS: dict[str, str] = {
    "momentum": "动量",
    "mean_reversion": "均值回归",
    "trend": "趋势",
    "volatility": "波动率",
    "volume": "成交量",
    "breakout": "突破",
    "oscillator": "振荡器",
    "trend_quality": "趋势质量",
    "fundamental": "基本面",
    "value": "价值",
    "quality": "质量",
    "growth": "成长",
    "low_vol": "低波",
    "liquidity": "流动性",
    "money_flow": "资金流",
    "event_sentiment": "事件情绪",
}


def get_all_factors() -> list[FactorInfo]:
    defs = list_factor_definitions()
    return [
        FactorInfo(
            factor_id=d.factor_id,
            name=d.name,
            category=d.category,
            description=d.description,
            formula=d.formula,
            inputs=d.inputs,
            window=d.window,
            direction=d.direction,
            risk_notes=d.risk_notes,
        )
        for d in defs
    ]


def get_factor(factor_id: str) -> FactorInfo | None:
    d = get_factor_definition(factor_id)
    if d is None:
        return None
    return FactorInfo(
        factor_id=d.factor_id,
        name=d.name,
        category=d.category,
        description=d.description,
        formula=d.formula,
        inputs=d.inputs,
        window=d.window,
        direction=d.direction,
        risk_notes=d.risk_notes,
    )


def get_categories() -> list[FactorCategory]:
    defs = list_factor_definitions()
    cat_counts: dict[str, int] = {}
    for d in defs:
        cat_counts[d.category] = cat_counts.get(d.category, 0) + 1
    result = []
    for key, count in cat_counts.items():
        result.append(FactorCategory(
            key=key,
            label=CATEGORY_LABELS.get(key, key),
            count=count,
        ))
    result.sort(key=lambda c: c.label)
    return result