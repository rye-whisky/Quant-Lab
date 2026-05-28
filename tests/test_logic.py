import pandas as pd

from quant_lab.logic import evaluate_logic_tree


def _sample_factors() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"date": "2024-01-01", "symbol": "000001", "a": 0.2, "b": 0.8, "c": 1.0},
            {"date": "2024-01-01", "symbol": "000002", "a": 0.7, "b": 0.4, "c": 2.0},
            {"date": "2024-01-01", "symbol": "000003", "a": 0.9, "b": 0.9, "c": 3.0},
            {"date": "2024-01-02", "symbol": "000001", "a": 0.6, "b": 0.8, "c": 1.0},
            {"date": "2024-01-02", "symbol": "000002", "a": 0.5, "b": 0.4, "c": 2.0},
            {"date": "2024-01-02", "symbol": "000003", "a": 1.1, "b": 0.9, "c": 3.0},
        ]
    )


def test_and_or_not_logic():
    tree = {
        "type": "group",
        "operator": "and",
        "children": [
            {"type": "condition", "factor": "a", "operator": "gt", "value": 0.5},
            {
                "type": "group",
                "operator": "not",
                "children": [{"type": "condition", "factor": "b", "operator": "lt", "value": 0.5}],
            },
        ],
    }
    mask = evaluate_logic_tree(_sample_factors(), "2024-01-01", tree)
    assert list(_sample_factors().loc[mask.index[mask], "symbol"]) == ["000003"]


def test_between_top_pct_and_factor_compare():
    factors = _sample_factors()
    between = {"type": "condition", "factor": "a", "operator": "between", "value": 0.6, "value2": 0.8}
    assert list(factors.loc[evaluate_logic_tree(factors, "2024-01-01", between).index[evaluate_logic_tree(factors, "2024-01-01", between)], "symbol"]) == ["000002"]

    top = {"type": "condition", "factor": "a", "operator": "top_pct", "value": 0.34}
    assert list(factors.loc[evaluate_logic_tree(factors, "2024-01-01", top).index[evaluate_logic_tree(factors, "2024-01-01", top)], "symbol"]) == ["000003"]

    compare = {"type": "condition", "factor": "b", "operator": "factor_gt", "other_factor": "a"}
    assert list(factors.loc[evaluate_logic_tree(factors, "2024-01-01", compare).index[evaluate_logic_tree(factors, "2024-01-01", compare)], "symbol"]) == ["000001"]


def test_cross_above_and_nan_exclusion():
    factors = _sample_factors()
    cross = {"type": "condition", "factor": "a", "operator": "cross_above", "value": 0.5}
    mask = evaluate_logic_tree(factors, "2024-01-02", cross)
    assert list(factors.loc[mask.index[mask], "symbol"]) == ["000001"]

    missing = {"type": "condition", "factor": "missing", "operator": "gt", "value": 0}
    mask = evaluate_logic_tree(factors, "2024-01-02", missing)
    assert not mask.any()


def test_is_finite_excludes_nan():
    factors = _sample_factors()
    factors.loc[factors["symbol"] == "000002", "a"] = None
    finite = {"type": "condition", "factor": "a", "operator": "is_finite"}
    mask = evaluate_logic_tree(factors, "2024-01-01", finite)
    assert list(factors.loc[mask.index[mask], "symbol"]) == ["000001", "000003"]
