import pandas as pd

from server.schemas.api import BacktestRequest
from server.services import backtest_service, data_service


def test_backtest_response_records_requested_data_source(monkeypatch):
    dates = pd.bdate_range("2024-01-01", periods=80)
    rows = []
    for symbol in ["600000", "000001", "000002"]:
        for idx, day in enumerate(dates):
            price = 10 + idx * 0.01
            rows.append(
                {
                    "date": day,
                    "symbol": symbol,
                    "open": price,
                    "high": price + 0.1,
                    "low": price - 0.1,
                    "close": price,
                    "volume": 1000 + idx,
                }
            )
    prices = pd.DataFrame(rows)

    def fake_get_prices(symbols, start=None, end=None, data_source="auto"):
        assert data_source == "local_dfcf"
        return prices[prices["symbol"].isin(symbols)].copy()

    monkeypatch.setattr(data_service, "get_prices", fake_get_prices)
    monkeypatch.setattr(data_service, "get_source_status", lambda: {"root": r"H:\dfcf\data"})

    result = backtest_service.run_backtest(
        BacktestRequest(
            symbols=["600000", "000001", "000002"],
            data_source="local_dfcf",
            factor_weights={"liquidity": 1.0},
            top_n=2,
        )
    )

    assert result.run_id.startswith("bt_")
    assert result.diagnostics["data_source"]["data_source"] == "local_dfcf"
    assert result.diagnostics["data_source"]["symbol_count"] == 3
