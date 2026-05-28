from quant_lab.composer import compose_strategy, generate_strategy_specs
from quant_lab.strategy_registry import get_strategy_template, list_strategy_templates


def test_strategy_templates_are_documented():
    templates = list_strategy_templates()
    assert len(templates) >= 20
    for template in templates:
        assert template.description
        assert template.logic
        assert template.risk_profile
        assert template.best_market
        assert template.failure_modes


def test_multi_ma_reversion_generates_explainable_specs():
    template = get_strategy_template("multi_ma_reversion")
    specs = generate_strategy_specs(families=[template.template_id], max_strategies=10)
    assert specs
    assert specs[0].template_id == "multi_ma_reversion"
    assert specs[0].description
    assert specs[0].failure_modes
    assert any("sma_reversion" in factor for factor in specs[0].factors)


def test_max_strategy_limit_is_respected():
    specs = generate_strategy_specs(max_strategies=25)
    assert len(specs) == 25


def test_custom_composition_accepts_registered_factors():
    spec = compose_strategy({"momentum_60": 0.5, "volatility_20": 0.5}, "my strategy")
    assert spec.template_id == "custom"
    assert spec.factors["momentum_60"] == 0.5

