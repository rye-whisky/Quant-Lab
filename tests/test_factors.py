import pandas as pd

from quant_lab.data import make_demo_prices
from quant_lab.factor_registry import FACTOR_REGISTRY, get_factor_definition
from quant_lab.factors import ALL_FACTOR_COLUMNS, FACTOR_COLUMNS, compute_builtin_factors
from quant_lab.technical_factors import compute_technical_factors


def test_builtin_factors_are_ranked_and_complete():
    prices = make_demo_prices(symbol_count=8, periods=90, seed=1)
    factors = compute_builtin_factors(prices)
    assert set(FACTOR_COLUMNS).issubset(factors.columns)
    assert len(ALL_FACTOR_COLUMNS) >= 60
    assert not factors[ALL_FACTOR_COLUMNS].isna().any().any()
    assert factors[ALL_FACTOR_COLUMNS].min().min() >= 0
    assert factors[ALL_FACTOR_COLUMNS].max().max() <= 1


def test_future_as_of_date_is_rejected():
    prices = make_demo_prices(symbol_count=3, periods=30, seed=2)
    fundamentals = pd.DataFrame(
        {
            "date": [prices["date"].min()],
            "as_of_date": [prices["date"].max()],
            "symbol": ["000001"],
            "roe": [0.2],
        }
    )
    try:
        compute_builtin_factors(prices, fundamentals=fundamentals)
    except ValueError as exc:
        assert "Future data" in str(exc)
    else:
        raise AssertionError("future data should be rejected")


def test_factor_registry_has_explainable_definitions():
    assert len(FACTOR_REGISTRY) >= 60
    item = get_factor_definition("sma_distance_20")
    assert item.category == "trend"
    assert item.formula
    assert item.risk_notes


def test_technical_sma_and_momentum_formula_on_fixed_sample():
    dates = pd.bdate_range("2024-01-01", periods=25)
    prices = pd.DataFrame(
        {
            "date": dates,
            "symbol": "000001",
            "open": range(10, 35),
            "high": range(11, 36),
            "low": range(9, 34),
            "close": range(10, 35),
            "volume": 1000,
        }
    )
    factors = compute_technical_factors(prices)
    last = factors.iloc[-1]
    expected_momentum = 34 / 14 - 1
    expected_sma = 34 / (sum(range(15, 35)) / 20) - 1
    assert abs(last["momentum_20"] - expected_momentum) < 1e-9
    assert abs(last["sma_distance_20"] - expected_sma) < 1e-9
