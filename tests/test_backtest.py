import pandas as pd

from quant_lab.backtest import BacktestEngine
from quant_lab.data import make_demo_prices
from quant_lab.factors import compute_builtin_factors
from quant_lab.models import BacktestConfig, RiskLimits, StrategySpec


def test_backtest_runs_with_costs_and_signal_lag():
    prices = make_demo_prices(symbol_count=10, periods=120, seed=3)
    factors = compute_builtin_factors(prices)
    strategy = StrategySpec(
        strategy_id="test",
        name="test",
        factors={"momentum_60": 0.5, "volatility_20": 0.5},
        top_n=5,
        risk_limits=RiskLimits(max_names=5, min_names=3, max_single_weight=0.4),
    )
    result = BacktestEngine(BacktestConfig(initial_cash=100_000)).run(prices, factors, strategy)
    assert result.equity_curve
    assert result.orders
    assert result.metrics["annual_volatility"] >= 0
    assert result.diagnostics["disclaimer"].startswith("Signals are lagged")


def test_st_and_limit_locked_names_are_excluded():
    prices = make_demo_prices(symbol_count=6, periods=45, seed=4)
    factors = compute_builtin_factors(prices)
    first_date = factors["date"].min()
    factors.loc[(factors["date"] == first_date) & (factors["symbol"] == "000001"), "is_st"] = True
    factors.loc[(factors["date"] == first_date) & (factors["symbol"] == "000002"), "limit_up"] = True
    strategy = StrategySpec(
        strategy_id="filters",
        name="filters",
        factors={"momentum_20": 1.0},
        top_n=3,
        risk_limits=RiskLimits(max_names=3, min_names=2, max_single_weight=0.5),
    )
    result = BacktestEngine().run(prices, factors, strategy)
    first_holdings = [row["symbol"] for row in result.holdings if row["date"] == first_date.date().isoformat()]
    assert "000001" not in first_holdings
    assert "000002" not in first_holdings


def test_monthly_rebalance_uses_first_trading_day():
    dates = pd.bdate_range("2024-01-01", periods=45)
    prices = []
    for symbol in ["000001", "000002", "000003"]:
        for idx, day in enumerate(dates):
            prices.append(
                {
                    "date": day,
                    "symbol": symbol,
                    "open": 10 + idx,
                    "high": 10 + idx,
                    "low": 10 + idx,
                    "close": 10 + idx,
                    "volume": 1000,
                }
            )
    price_frame = pd.DataFrame(prices)
    factors = compute_builtin_factors(price_frame)
    strategy = StrategySpec(
        strategy_id="rebalance",
        name="rebalance",
        factors={"liquidity": 1.0},
        top_n=3,
        risk_limits=RiskLimits(max_names=3, min_names=2, max_single_weight=0.5),
    )
    result = BacktestEngine().run(price_frame, factors, strategy)
    assert result.diagnostics["rebalance_dates"][0] == "2024-01-01"
    assert "2024-02-01" in result.diagnostics["rebalance_dates"]


def test_unselected_old_holdings_are_sold_on_rebalance():
    dates = pd.bdate_range("2024-01-01", periods=30)
    rows = []
    for symbol in ["000001", "000002", "000003"]:
        for idx, day in enumerate(dates):
            rows.append(
                {
                    "date": day,
                    "symbol": symbol,
                    "open": 10 + idx,
                    "high": 10 + idx,
                    "low": 10 + idx,
                    "close": 10 + idx,
                    "volume": 1000,
                }
            )
    prices = pd.DataFrame(rows)
    factors = compute_builtin_factors(prices)
    first = factors["date"].min()
    second = pd.Timestamp("2024-02-01")
    factors["custom"] = 0.0
    factors.loc[(factors["date"] == first) & (factors["symbol"] == "000001"), "custom"] = 1.0
    factors.loc[(factors["date"] == second) & (factors["symbol"] == "000002"), "custom"] = 1.0
    strategy = StrategySpec(
        strategy_id="sell-old",
        name="sell-old",
        factors={"custom": 1.0},
        top_n=1,
        risk_limits=RiskLimits(max_names=1, min_names=1, max_single_weight=1.0),
    )
    result = BacktestEngine().run(prices, factors, strategy)
    sells = [order for order in result.orders if order["side"] == "sell" and order["symbol"] == "000001"]
    assert sells


def test_logic_tree_filters_cross_section_holdings():
    prices = make_demo_prices(symbol_count=6, periods=80, seed=8)
    factors = compute_builtin_factors(prices)
    first = factors["date"].min()
    factors["gate"] = 0.0
    factors.loc[(factors["date"] == first) & (factors["symbol"].isin(["000001", "000002"])), "gate"] = 1.0
    strategy = StrategySpec(
        strategy_id="logic-filter",
        name="logic-filter",
        factors={"liquidity": 1.0},
        logic_tree={"type": "condition", "factor": "gate", "operator": "gt", "value": 0.5},
        top_n=3,
        risk_limits=RiskLimits(max_names=3, min_names=1, max_single_weight=0.5),
    )
    result = BacktestEngine().run(prices, factors, strategy)
    first_holdings = [row["symbol"] for row in result.holdings if row["date"] == first.date().isoformat()]
    assert first_holdings
    assert set(first_holdings).issubset({"000001", "000002"})


def test_exit_logic_removes_selected_holding_on_rebalance():
    dates = pd.bdate_range("2024-01-01", periods=45)
    rows = []
    for symbol in ["000001", "000002", "000003"]:
        for idx, day in enumerate(dates):
            rows.append({"date": day, "symbol": symbol, "open": 10 + idx, "high": 10 + idx, "low": 10 + idx, "close": 10 + idx, "volume": 1000})
    prices = pd.DataFrame(rows)
    factors = compute_builtin_factors(prices)
    second = pd.Timestamp("2024-02-01")
    factors["score_factor"] = 1.0
    factors["exit_flag"] = 0.0
    factors.loc[(factors["date"] == second) & (factors["symbol"] == "000001"), "exit_flag"] = 1.0
    strategy = StrategySpec(
        strategy_id="exit-logic",
        name="exit-logic",
        factors={"score_factor": 1.0},
        exit_logic_tree={"type": "condition", "factor": "exit_flag", "operator": "gt", "value": 0.5},
        top_n=3,
        risk_limits=RiskLimits(max_names=3, min_names=1, max_single_weight=0.5),
    )
    result = BacktestEngine().run(prices, factors, strategy)
    second_holdings = [row["symbol"] for row in result.holdings if row["date"] == second.date().isoformat()]
    assert "000001" not in second_holdings
