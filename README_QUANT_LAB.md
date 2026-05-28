# Quant Lab

Research-only A-share multi-factor strategy discovery system.

This toolkit implements the first version of the plan:

- local `quant_lab` Python package
- Parquet research store with optional DuckDB querying
- registered factor engine with 70+ OHLCV technical factors plus value/quality/growth/momentum/low-vol/liquidity extension points
- registered strategy templates with explainable trend, mean-reversion, breakout, volatility, volume-price, gap, price-action, and hybrid families
- large-scale strategy discovery with a default 100-300 strategy search budget
- daily backtesting with monthly rebalancing by default
- transaction costs, stamp tax, slippage, ST/tradability/limit-lock filters, one-day signal lag
- markdown reports and simulation-only order plans
- thin adapters for local MX skills, reading `MX_APIKEY` only from the environment

## Quick Start

```powershell
python -m quant_lab discover
python -m quant_lab report
python -m quant_lab report --kind strategy-book
python -m quant_lab backtest --strategy <strategy_id>
python -m quant_lab simulate --strategy <strategy_id>
```

If `--prices` is omitted, the CLI uses deterministic demo data so the workflow can be tested without live credentials.

Expected price file columns:

```text
date,symbol,open,high,low,close,volume
```

Optional columns:

```text
as_of_date,tradable,is_st,limit_up,limit_down,industry,market_cap
```

## Live MX Skills

Set `MX_APIKEY` before using live MX data adapters:

```powershell
$env:MX_APIKEY="your_api_key"
```

The key is never written to code, reports, or the research store.

## Factor And Strategy Library

Inspect the registered factor library:

```powershell
python -m quant_lab factors list
python -m quant_lab factors show sma_distance_20
python -m quant_lab factors compute
```

Inspect strategy templates:

```powershell
python -m quant_lab strategies list
python -m quant_lab strategies show multi_ma_reversion
```

Run a bounded discovery over selected families:

```powershell
python -m quant_lab discover --families trend,mean_reversion,breakout --max-strategies 300
```

Compose a custom strategy from the factor library:

```powershell
python -m quant_lab compose --factors momentum_60,volatility_20,volume_price_confirm_20 --name my_strategy
python -m quant_lab backtest --strategy <composed_strategy_id>
```

## Disclaimer

All outputs are research and simulation only. They are not personalized investment advice, do not guarantee returns, and must not be used as automatic real-money trading instructions.
