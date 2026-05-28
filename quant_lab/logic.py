from __future__ import annotations

import operator as py_operator
from typing import Any

import numpy as np
import pandas as pd


SCALAR_OPERATORS = {
    "gt": py_operator.gt,
    "gte": py_operator.ge,
    "lt": py_operator.lt,
    "lte": py_operator.le,
    "eq": py_operator.eq,
}

FACTOR_OPERATORS = {
    "factor_gt": py_operator.gt,
    "factor_gte": py_operator.ge,
    "factor_lt": py_operator.lt,
    "factor_lte": py_operator.le,
}


def evaluate_logic_tree(factors: pd.DataFrame, date: pd.Timestamp | str, logic_tree: dict[str, Any] | None) -> pd.Series:
    """Evaluate a strategy logic tree for one cross-section date.

    Returns a boolean Series indexed like the date snapshot. Missing factors and
    NaN values evaluate to False, which keeps accidental inclusion out of the
    portfolio.
    """

    all_factors = factors.copy()
    all_factors["date"] = pd.to_datetime(all_factors["date"])
    all_factors["symbol"] = all_factors["symbol"].astype(str)
    current_date = pd.Timestamp(date)
    snapshot = all_factors[all_factors["date"] == current_date].copy()
    if snapshot.empty:
        return pd.Series(False, index=snapshot.index, dtype=bool)
    if not logic_tree:
        return pd.Series(True, index=snapshot.index, dtype=bool)
    previous = _previous_snapshot(all_factors, current_date)
    return _evaluate_node(snapshot, previous, logic_tree).reindex(snapshot.index).fillna(False).astype(bool)


def describe_logic_tree(logic_tree: dict[str, Any] | None) -> str:
    if not logic_tree:
        return "No logic filter"
    node_type = logic_tree.get("type", "group")
    if node_type == "condition":
        return _describe_condition(logic_tree)
    op = str(logic_tree.get("operator", node_type)).lower()
    children = logic_tree.get("children") or []
    if op == "not":
        return "NOT (" + (describe_logic_tree(children[0]) if children else "") + ")"
    joiner = " AND " if op == "and" else " OR "
    return "(" + joiner.join(describe_logic_tree(child) for child in children) + ")"


def validate_logic_tree(logic_tree: dict[str, Any] | None) -> None:
    if not logic_tree:
        return
    node_type = logic_tree.get("type", "group")
    if node_type == "condition":
        if not logic_tree.get("factor"):
            raise ValueError("Condition node requires 'factor'")
        if not logic_tree.get("operator"):
            raise ValueError("Condition node requires 'operator'")
        return
    op = str(logic_tree.get("operator", node_type)).lower()
    if op not in {"and", "or", "not"}:
        raise ValueError(f"Unsupported logic operator: {op}")
    children = logic_tree.get("children")
    if not isinstance(children, list) or not children:
        raise ValueError("Logic group requires non-empty children")
    if op == "not" and len(children) != 1:
        raise ValueError("NOT group requires exactly one child")
    for child in children:
        validate_logic_tree(child)


def _evaluate_node(snapshot: pd.DataFrame, previous: pd.DataFrame, node: dict[str, Any]) -> pd.Series:
    node_type = str(node.get("type", "group")).lower()
    if node_type == "condition":
        return _evaluate_condition(snapshot, previous, node)
    op = str(node.get("operator", node_type)).lower()
    children = node.get("children") or []
    if not children:
        return pd.Series(True, index=snapshot.index, dtype=bool)
    child_masks = [_evaluate_node(snapshot, previous, child) for child in children]
    if op == "and":
        mask = child_masks[0]
        for child in child_masks[1:]:
            mask = mask & child
        return mask.fillna(False)
    if op == "or":
        mask = child_masks[0]
        for child in child_masks[1:]:
            mask = mask | child
        return mask.fillna(False)
    if op == "not":
        return (~child_masks[0]).fillna(False)
    raise ValueError(f"Unsupported logic operator: {op}")


def _evaluate_condition(snapshot: pd.DataFrame, previous: pd.DataFrame, condition: dict[str, Any]) -> pd.Series:
    factor = str(condition.get("factor", ""))
    op = str(condition.get("operator", "")).lower()
    if factor not in snapshot.columns:
        return pd.Series(False, index=snapshot.index, dtype=bool)
    series = pd.to_numeric(snapshot[factor], errors="coerce")

    if op == "is_finite":
        return pd.Series(np.isfinite(series), index=snapshot.index).fillna(False).astype(bool)
    if op in SCALAR_OPERATORS:
        return (SCALAR_OPERATORS[op](series, _number(condition.get("value")))).fillna(False) & series.notna()
    if op == "between":
        lo = _number(condition.get("value"))
        hi = _number(condition.get("value2"))
        return series.between(lo, hi, inclusive="both").fillna(False)
    if op == "not_between":
        lo = _number(condition.get("value"))
        hi = _number(condition.get("value2"))
        return (~series.between(lo, hi, inclusive="both")).fillna(False) & series.notna()
    if op == "top_pct":
        pct = max(min(_number(condition.get("value"), 0.2), 1.0), 0.0)
        threshold = series.quantile(1.0 - pct)
        return (series >= threshold).fillna(False) & series.notna()
    if op == "bottom_pct":
        pct = max(min(_number(condition.get("value"), 0.2), 1.0), 0.0)
        threshold = series.quantile(pct)
        return (series <= threshold).fillna(False) & series.notna()
    if op == "rank_top_n":
        n = max(int(_number(condition.get("value"), 1)), 1)
        return (series.rank(method="first", ascending=False) <= n).fillna(False) & series.notna()
    if op == "rank_bottom_n":
        n = max(int(_number(condition.get("value"), 1)), 1)
        return (series.rank(method="first", ascending=True) <= n).fillna(False) & series.notna()
    if op in FACTOR_OPERATORS:
        other = str(condition.get("other_factor") or condition.get("factor2") or "")
        if other not in snapshot.columns:
            return pd.Series(False, index=snapshot.index, dtype=bool)
        other_series = pd.to_numeric(snapshot[other], errors="coerce")
        return FACTOR_OPERATORS[op](series, other_series).fillna(False) & series.notna() & other_series.notna()
    if op in {"cross_above", "cross_below"}:
        return _evaluate_cross(snapshot, previous, factor, condition, op)
    raise ValueError(f"Unsupported condition operator: {op}")


def _evaluate_cross(snapshot: pd.DataFrame, previous: pd.DataFrame, factor: str, condition: dict[str, Any], op: str) -> pd.Series:
    current = pd.to_numeric(snapshot[factor], errors="coerce")
    previous_series = _previous_factor_series(snapshot, previous, factor)
    other_factor = condition.get("other_factor") or condition.get("factor2")
    if other_factor:
        other_factor = str(other_factor)
        if other_factor not in snapshot.columns:
            return pd.Series(False, index=snapshot.index, dtype=bool)
        current_other = pd.to_numeric(snapshot[other_factor], errors="coerce")
        previous_other = _previous_factor_series(snapshot, previous, other_factor)
    else:
        current_other = pd.Series(_number(condition.get("value"), 0.0), index=snapshot.index)
        previous_other = current_other
    valid = current.notna() & previous_series.notna() & current_other.notna() & previous_other.notna()
    if op == "cross_above":
        return (previous_series <= previous_other) & (current > current_other) & valid
    return (previous_series >= previous_other) & (current < current_other) & valid


def _previous_factor_series(snapshot: pd.DataFrame, previous: pd.DataFrame, factor: str) -> pd.Series:
    if previous.empty or factor not in previous.columns:
        return pd.Series(np.nan, index=snapshot.index)
    return pd.to_numeric(snapshot["symbol"].map(previous.set_index("symbol")[factor]), errors="coerce")


def _previous_snapshot(factors: pd.DataFrame, date: pd.Timestamp) -> pd.DataFrame:
    previous_dates = factors.loc[factors["date"] < date, "date"]
    if previous_dates.empty:
        return pd.DataFrame()
    previous_date = previous_dates.max()
    return factors[factors["date"] == previous_date].copy()


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _describe_condition(condition: dict[str, Any]) -> str:
    factor = condition.get("factor", "")
    op = condition.get("operator", "")
    value = condition.get("value", "")
    value2 = condition.get("value2", "")
    other = condition.get("other_factor") or condition.get("factor2") or ""
    if op in {"factor_gt", "factor_gte", "factor_lt", "factor_lte", "cross_above", "cross_below"}:
        return f"{factor} {op} {other or value}"
    if op in {"between", "not_between"}:
        return f"{factor} {op} [{value}, {value2}]"
    return f"{factor} {op} {value}".strip()
