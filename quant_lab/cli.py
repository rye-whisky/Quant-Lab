from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from quant_lab.backtest import BacktestEngine
from quant_lab.composer import compose_strategy
from quant_lab.data import load_prices, make_demo_prices
from quant_lab.discovery import discover
from quant_lab.dfcf_local import DfcfDayDataReader
from quant_lab.factor_registry import get_factor_definition, list_factor_definitions
from quant_lab.factors import compute_builtin_factors
from quant_lab.models import BacktestConfig, StrategySpec
from quant_lab.reporting import build_daily_report
from quant_lab.simulation import generate_simulation_orders, record_simulation_plan
from quant_lab.strategy_registry import get_strategy_template, list_strategy_templates
from quant_lab.storage import QuantStore


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="quant_lab", description="A-share quant research and simulation toolkit.")
    parser.add_argument("--store", dest="global_store", default="data/quant_lab", help="Research store directory.")
    sub = parser.add_subparsers(dest="command", required=True)

    discover_cmd = sub.add_parser("discover", help="Generate and backtest multi-factor wheel strategies.")
    discover_cmd.add_argument("--store", dest="command_store", default=None, help="Research store directory.")
    discover_cmd.add_argument("--prices", help="CSV or Parquet price file. Uses demo data if omitted.")
    discover_cmd.add_argument("--max-strategies", type=int, default=200)
    discover_cmd.add_argument("--families", help="Comma-separated strategy families or template ids.")

    backtest_cmd = sub.add_parser("backtest", help="Run one stored strategy.")
    backtest_cmd.add_argument("--store", dest="command_store", default=None, help="Research store directory.")
    backtest_cmd.add_argument("--strategy", required=True)
    backtest_cmd.add_argument("--prices", help="CSV or Parquet price file. Uses cached prices or demo data if omitted.")

    replay_cmd = sub.add_parser("full-replay", help="Run the full strategy discovery replay.")
    replay_cmd.add_argument("--store", dest="command_store", default=None, help="Research store directory.")
    replay_cmd.add_argument("--prices", help="CSV or Parquet price file. Uses demo data if omitted.")
    replay_cmd.add_argument("--max-strategies", type=int, default=300)
    replay_cmd.add_argument("--families", help="Comma-separated strategy families or template ids.")

    report_cmd = sub.add_parser("report", help="Generate a markdown research report.")
    report_cmd.add_argument("--store", dest="command_store", default=None, help="Research store directory.")
    report_cmd.add_argument("--date", required=False)
    report_cmd.add_argument("--kind", choices=["daily", "strategy-book"], default="daily")

    simulate_cmd = sub.add_parser("simulate", help="Create simulation-only rebalance orders for a stored strategy.")
    simulate_cmd.add_argument("--store", dest="command_store", default=None, help="Research store directory.")
    simulate_cmd.add_argument("--strategy", required=True)
    simulate_cmd.add_argument("--total-assets", type=float, default=1_000_000.0)
    simulate_cmd.add_argument("--prices", help="CSV or Parquet price file. Uses cached prices or demo data if omitted.")

    factors_cmd = sub.add_parser("factors", help="Inspect or compute the factor library.")
    factor_sub = factors_cmd.add_subparsers(dest="factor_command", required=True)
    factor_list = factor_sub.add_parser("list", help="List registered factors.")
    factor_list.add_argument("--category")
    factor_show = factor_sub.add_parser("show", help="Show one factor definition.")
    factor_show.add_argument("factor_id")
    factor_compute = factor_sub.add_parser("compute", help="Compute factors and write them to the research store.")
    factor_compute.add_argument("--store", dest="command_store", default=None, help="Research store directory.")
    factor_compute.add_argument("--prices", help="CSV or Parquet price file. Uses demo data if omitted.")

    strategies_cmd = sub.add_parser("strategies", help="Inspect strategy templates.")
    strategy_sub = strategies_cmd.add_subparsers(dest="strategy_command", required=True)
    strategy_list = strategy_sub.add_parser("list", help="List strategy templates.")
    strategy_list.add_argument("--family")
    strategy_show = strategy_sub.add_parser("show", help="Show one strategy template.")
    strategy_show.add_argument("template_id")

    compose_cmd = sub.add_parser("compose", help="Compose a custom strategy from factors.")
    compose_cmd.add_argument("--store", dest="command_store", default=None, help="Research store directory.")
    compose_cmd.add_argument("--factors", required=True, help="Comma-separated factor ids, optionally id:weight.")
    compose_cmd.add_argument("--name", required=True)
    compose_cmd.add_argument("--family", default="custom")
    compose_cmd.add_argument("--top-n", type=int, default=30)
    compose_cmd.add_argument("--rebalance", choices=["daily", "weekly", "monthly"], default="monthly")

    dfcf_cmd = sub.add_parser("dfcf", help="Inspect or import Eastmoney desktop local data cache.")
    dfcf_sub = dfcf_cmd.add_subparsers(dest="dfcf_command", required=True)
    dfcf_inspect = dfcf_sub.add_parser("inspect", help="Inspect local Eastmoney DayData files.")
    dfcf_inspect.add_argument("--root", default=r"H:\dfcf\data", help="Eastmoney data directory.")
    dfcf_import = dfcf_sub.add_parser("import-prices", help="Import local Eastmoney daily OHLCV into the research store.")
    dfcf_import.add_argument("--root", default=r"H:\dfcf\data", help="Eastmoney data directory.")
    dfcf_import.add_argument("--store", dest="command_store", default=None, help="Research store directory.")
    dfcf_import.add_argument("--symbols", help="Comma-separated six-digit symbols. Omit for all SH/SZ symbols.")
    dfcf_import.add_argument("--markets", default="SH,SZ", help="Comma-separated markets, e.g. SH,SZ.")
    dfcf_import.add_argument("--start")
    dfcf_import.add_argument("--end")
    dfcf_import.add_argument("--output", help="Optional CSV or Parquet output path in addition to store prices table.")

    args = parser.parse_args(argv)
    store = QuantStore(getattr(args, "command_store", None) or args.global_store)

    if args.command in {"discover", "full-replay"}:
        prices, factors = _prepare_prices_and_factors(args.prices, store)
        store.write_table("prices", prices, append=False)
        store.write_table("factors", factors, append=False)
        results = discover(prices, factors, store, BacktestConfig(), max_strategies=args.max_strategies, families=_split_csv(args.families))
        best = results[0]
        print(f"Completed {len(results)} strategy backtests. Best={best.strategy.strategy_id} score={best.metrics.get('discovery_score', 0):.4f}")
        return

    if args.command == "backtest":
        prices = _load_or_demo(args.prices, store)
        factors = store.read_table("factors")
        if factors.empty:
            factors = _add_forward_return(prices, compute_builtin_factors(prices))
        strategy = _load_strategy(store, args.strategy)
        result = BacktestEngine().run(prices, factors, strategy)
        store.write_json(f"backtests/{strategy.strategy_id}.json", result.to_dict())
        store.audit("backtest_completed", {"strategy_id": strategy.strategy_id, "metrics": result.metrics})
        print(f"Backtest completed for {strategy.strategy_id}: {result.metrics}")
        return

    if args.command == "report":
        path = build_daily_report(store, args.date, kind=args.kind)
        print(f"Report written: {path}")
        return

    if args.command == "simulate":
        prices = _load_or_demo(args.prices, store)
        strategy = _load_strategy(store, args.strategy)
        backtest = store.read_json(f"backtests/{strategy.strategy_id}.json")
        holdings = pd.DataFrame(backtest.get("holdings", []))
        if holdings.empty:
            raise SystemExit("No holdings found for strategy. Run backtest first.")
        last_date = holdings["date"].max()
        targets = holdings[holdings["date"] == last_date][["symbol", "target_weight"]]
        latest_date = prices["date"].max()
        latest_prices = prices[prices["date"] == latest_date][["symbol", "close"]]
        orders = generate_simulation_orders(latest_prices, targets, args.total_assets)
        record_simulation_plan(store, strategy, orders)
        print(f"Simulation plan created for {strategy.strategy_id}: {len(orders)} orders. No real-money orders were sent.")
        return

    if args.command == "factors":
        if args.factor_command == "list":
            rows = list_factor_definitions(args.category)
            for item in rows:
                print(f"{item.factor_id}\t{item.category}\t{item.name}\t{item.description}")
            print(f"Total factors: {len(rows)}")
            return
        if args.factor_command == "show":
            print(get_factor_definition(args.factor_id).to_dict())
            return
        if args.factor_command == "compute":
            prices, factors = _prepare_prices_and_factors(args.prices, store)
            store.write_table("prices", prices, append=False)
            store.write_table("factors", factors, append=False)
            print(f"Computed factors: {len([c for c in factors.columns if c not in {'date','as_of_date','symbol','industry','market_cap','tradable','is_st','limit_up','limit_down','forward_return'}])}")
            return

    if args.command == "strategies":
        if args.strategy_command == "list":
            rows = list_strategy_templates(args.family)
            for item in rows:
                print(f"{item.template_id}\t{item.family}\t{item.name}\t{item.description}")
            print(f"Total templates: {len(rows)}")
            return
        if args.strategy_command == "show":
            print(get_strategy_template(args.template_id).to_dict())
            return

    if args.command == "compose":
        strategy = compose_strategy(_parse_factor_weights(args.factors), args.name, args.family, args.top_n, args.rebalance)
        registry = store.read_json("strategies.json") or {"strategies": [], "research_only": True}
        existing = [item for item in registry.get("strategies", []) if item.get("strategy_id") != strategy.strategy_id]
        registry["strategies"] = [strategy.to_dict()] + existing
        store.write_json("strategies.json", registry)
        store.audit("strategy_composed", {"strategy_id": strategy.strategy_id, "factors": strategy.factors})
        print(f"Composed strategy {strategy.strategy_id}: {strategy.name}")
        return

    if args.command == "dfcf":
        reader = DfcfDayDataReader(args.root)
        if args.dfcf_command == "inspect":
            rows = reader.inspect()
            for row in rows:
                print(
                    f"{row['market']}\tcode_count={row['code_count']}\t"
                    f"chunk_size={row['chunk_size']}\tdate_shift={row['date_shift']}\t"
                    f"size_mb={row['file_size'] / 1024 / 1024:.2f}\t{row['path']}"
                )
            if not rows:
                print(f"No DayData V43 files found under {args.root}")
            return
        if args.dfcf_command == "import-prices":
            prices = reader.read_prices(
                symbols=_split_csv(args.symbols),
                markets=_split_csv(args.markets) or ["SH", "SZ"],
                start=args.start,
                end=args.end,
            )
            store.write_table("prices", prices, append=False, dedupe_keys=["date", "symbol"])
            if args.output:
                output = Path(args.output)
                output.parent.mkdir(parents=True, exist_ok=True)
                if output.suffix.lower() == ".parquet":
                    prices.to_parquet(output, index=False)
                else:
                    prices.to_csv(output, index=False)
            store.audit("dfcf_prices_imported", {"root": args.root, "rows": len(prices), "symbols": int(prices["symbol"].nunique()) if not prices.empty else 0})
            print(f"Imported {len(prices)} rows for {prices['symbol'].nunique() if not prices.empty else 0} symbols from {args.root}")
            return


def _load_or_demo(path: str | None, store: QuantStore) -> pd.DataFrame:
    if path:
        return load_prices(path)
    cached = store.read_table("prices")
    if not cached.empty:
        return cached
    return make_demo_prices()


def _prepare_prices_and_factors(path: str | None, store: QuantStore) -> tuple[pd.DataFrame, pd.DataFrame]:
    prices = _load_or_demo(path, store)
    factors = _add_forward_return(prices, compute_builtin_factors(prices))
    return prices, factors


def _add_forward_return(prices: pd.DataFrame, factors: pd.DataFrame) -> pd.DataFrame:
    sorted_prices = prices.sort_values(["symbol", "date"])
    fwd = sorted_prices.groupby("symbol")["close"].transform(lambda series: series.pct_change().shift(-1))
    return factors.merge(
        sorted_prices[["date", "symbol"]].assign(forward_return=fwd),
        on=["date", "symbol"],
        how="left",
    )


def _split_csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_factor_weights(value: str) -> dict[str, float]:
    parts = _split_csv(value) or []
    parsed: dict[str, float] = {}
    for part in parts:
        if ":" in part:
            name, weight = part.split(":", 1)
            parsed[name.strip()] = float(weight)
        else:
            parsed[part.strip()] = 1.0
    total = sum(abs(weight) for weight in parsed.values()) or 1.0
    return {name: weight / total for name, weight in parsed.items()}


def _load_strategy(store: QuantStore, strategy_id: str) -> StrategySpec:
    registry = store.read_json("strategies.json")
    for item in registry.get("strategies", []):
        if item.get("strategy_id") == strategy_id:
            return StrategySpec.from_dict(item)
    raise SystemExit(f"Strategy not found: {strategy_id}. Run discover first.")
