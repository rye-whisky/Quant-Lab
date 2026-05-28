from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from quant_lab.models import DISCLAIMER
from quant_lab.strategy_registry import list_strategy_templates
from quant_lab.storage import QuantStore


def build_daily_report(store: QuantStore, report_date: str | None = None, top_n: int = 10, kind: str = "daily") -> Path:
    report_date = report_date or date.today().isoformat()
    if kind == "strategy-book":
        return build_strategy_book(store, report_date)
    leaderboard = store.read_table("strategy_leaderboard")
    lines = [
        f"# Quant Lab Daily Research Report - {report_date}",
        "",
        f"> {DISCLAIMER}",
        "",
        "## Top Strategies",
        "",
    ]
    if leaderboard.empty:
        lines.append("No strategy leaderboard found. Run `python -m quant_lab discover` first.")
    else:
        cols = ["strategy_id", "name", "annual_return", "max_drawdown", "sharpe", "rank_ic", "discovery_score"]
        available = [col for col in cols if col in leaderboard.columns]
        ranked = leaderboard.sort_values("discovery_score", ascending=False).head(top_n)
        lines.append(_markdown_table(ranked[available]))
        lines.extend(["", "## Strategy Details", ""])
        for row in ranked.head(min(5, top_n)).to_dict("records"):
            lines.extend(_strategy_detail_lines(row))
    lines.extend(
        [
            "",
            "## Risk Notes",
            "",
            "- Signals are research outputs and are not real-money trading instructions.",
            "- Backtests include configurable commission, stamp tax, slippage, tradability, ST, and limit-lock filters.",
            "- Review audit logs before using any simulation output.",
        ]
    )
    path = store.artifacts_dir / "reports" / f"daily_{report_date}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    store.audit("report_created", {"path": str(path), "report_date": report_date})
    return path


def build_strategy_book(store: QuantStore, report_date: str | None = None) -> Path:
    report_date = report_date or date.today().isoformat()
    registry = store.read_json("strategies.json")
    strategies = registry.get("strategies") or []
    lines = [
        f"# Quant Lab Strategy Book - {report_date}",
        "",
        f"> {DISCLAIMER}",
        "",
        "## Built-in Templates",
        "",
    ]
    for template in list_strategy_templates():
        lines.extend(
            [
                f"### {template.name}",
                "",
                f"- ID: `{template.template_id}`",
                f"- Family: `{template.family}`",
                f"- Description: {template.description}",
                f"- Logic: {template.logic}",
                f"- Risk: {template.risk_profile}",
                f"- Best Market: {template.best_market}",
                f"- Failure Modes: {template.failure_modes}",
                "",
            ]
        )
    if strategies:
        lines.extend(["## Generated Strategies", ""])
        for item in strategies[:50]:
            lines.extend(_strategy_detail_lines(item))
    path = store.artifacts_dir / "reports" / f"strategy_book_{report_date}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    store.audit("report_created", {"path": str(path), "report_date": report_date, "kind": "strategy-book"})
    return path


def _markdown_table(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "No rows."
    out = frame.copy()
    for col in out.select_dtypes(include="number").columns:
        out[col] = out[col].map(lambda value: f"{value:.4f}")
    headers = list(out.columns)
    rows = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for record in out.astype(str).to_dict("records"):
        rows.append("| " + " | ".join(record[h] for h in headers) + " |")
    return "\n".join(rows)


def _strategy_detail_lines(row: dict) -> list[str]:
    factors = row.get("factors", {})
    if isinstance(factors, dict):
        factor_text = ", ".join(f"`{name}`={weight:.2f}" if isinstance(weight, (int, float)) else f"`{name}`={weight}" for name, weight in factors.items())
    else:
        factor_text = ""
    lines = [
        f"### {row.get('name', row.get('strategy_id', 'strategy'))}",
        "",
        f"- ID: `{row.get('strategy_id', '')}`",
        f"- Family: `{row.get('family', '')}`; Template: `{row.get('template_id', '')}`",
    ]
    if factor_text:
        lines.append(f"- Factors: {factor_text}")
    for label, key in [
        ("Description", "description"),
        ("Logic", "logic"),
        ("Best Market", "best_market"),
        ("Risk", "risk_profile"),
        ("Failure Modes", "failure_modes"),
    ]:
        value = row.get(key)
        if value:
            lines.append(f"- {label}: {value}")
    if "annual_return" in row:
        lines.append(
            "- Metrics: "
            f"annual_return={float(row.get('annual_return', 0)):.4f}, "
            f"max_drawdown={float(row.get('max_drawdown', 0)):.4f}, "
            f"sharpe={float(row.get('sharpe', 0)):.4f}, "
            f"score={float(row.get('discovery_score', 0)):.4f}"
        )
    lines.append("")
    return lines
