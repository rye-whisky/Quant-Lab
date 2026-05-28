import pandas as pd

from server.services import data_service


def test_get_prices_auto_uses_local_first(monkeypatch):
    local = pd.DataFrame(
        [
            {"date": "2024-01-02", "symbol": "600000", "open": 1, "high": 2, "low": 1, "close": 2, "volume": 1000},
        ]
    )

    monkeypatch.setattr(data_service, "_fetch_local_prices", lambda symbols, start, end: local)
    monkeypatch.setattr(data_service, "_fetch_prices", lambda symbol, start, end: None)

    prices = data_service.get_prices(["600000"], data_source="auto")

    assert len(prices) == 1
    assert prices.iloc[0]["symbol"] == "600000"


def test_get_prices_demo_forces_demo_data(monkeypatch):
    monkeypatch.setattr(data_service, "_fetch_local_prices", lambda symbols, start, end: (_ for _ in ()).throw(AssertionError("local should not run")))

    prices = data_service.get_prices(["600000"], data_source="demo")

    assert not prices.empty
    assert prices["symbol"].nunique() > 1


def test_get_prices_local_only_returns_empty_when_local_missing(monkeypatch):
    monkeypatch.setattr(data_service, "_fetch_local_prices", lambda symbols, start, end: pd.DataFrame())
    monkeypatch.setattr(data_service, "_fetch_prices", lambda symbol, start, end: (_ for _ in ()).throw(AssertionError("akshare should not run")))

    prices = data_service.get_prices(["600000"], data_source="local_dfcf")

    assert prices.empty


def test_compute_price_indicators_has_expected_columns():
    dates = pd.bdate_range("2024-01-01", periods=40)
    prices = pd.DataFrame(
        {
            "date": dates,
            "symbol": ["600000"] * len(dates),
            "open": [10 + idx * 0.1 for idx in range(len(dates))],
            "high": [10.5 + idx * 0.1 for idx in range(len(dates))],
            "low": [9.8 + idx * 0.1 for idx in range(len(dates))],
            "close": [10.2 + idx * 0.1 for idx in range(len(dates))],
            "volume": [1000 + idx for idx in range(len(dates))],
        }
    )

    indicators = data_service.compute_price_indicators(prices)

    for column in ["ma5", "ma10", "ma20", "ma60", "vol_ma5", "dif", "dea", "macd_hist", "kdj_k", "kdj_d", "kdj_j", "rsi6", "rsi14", "boll_mid", "boll_upper", "boll_lower"]:
        assert column in indicators.columns
    assert len(indicators) == len(prices)
    assert not indicators[["ma5", "macd_hist", "rsi14", "boll_mid"]].tail(1).isna().any().any()


def test_display_payload_prefers_tencent_prices(monkeypatch):
    tencent = pd.DataFrame(
        [
            {"date": "2026-05-22", "symbol": "300750", "market": "SZ", "open": 414.7, "high": 416.5, "low": 410.0, "close": 411.16, "volume": 27788400},
        ]
    )
    local = pd.DataFrame(
        [
            {"date": "2026-05-22", "symbol": "300750", "market": "SZ", "open": 24.81, "high": 26.75, "low": 23.26, "close": 25.5, "volume": 21901918},
        ]
    )

    monkeypatch.setattr(data_service, "get_display_prices", lambda symbol, start=None, end=None: tencent)
    monkeypatch.setattr(data_service, "get_prices", lambda symbols, start=None, end=None, data_source="auto": local)

    payload = data_service.get_price_payload(["300750"], include_indicators=True)

    assert payload["meta"]["data_source"] == "tencent"
    assert float(payload["prices"].iloc[0]["close"]) == 411.16


def test_display_payload_tencent_only_does_not_fallback_to_local_when_display_missing(monkeypatch):
    local = pd.DataFrame(
        [
            {"date": "2026-05-22", "symbol": "300750", "market": "SZ", "open": 24.81, "high": 26.75, "low": 23.26, "close": 25.5, "volume": 21901918},
        ]
    )

    monkeypatch.setattr(data_service, "get_display_prices", lambda *args, **kwargs: pd.DataFrame())
    monkeypatch.setattr(data_service, "get_prices", lambda symbols, start=None, end=None, data_source="auto": local)

    payload = data_service.get_price_payload(["300750"], data_source="tencent", include_indicators=True)

    assert payload["prices"].empty
    assert payload["meta"]["data_source"] == "tencent"


def test_adjust_parameter_is_passed_to_display_loader(monkeypatch):
    calls = []
    qfq = pd.DataFrame(
        [
            {"date": "2026-05-22", "symbol": "601318", "market": "SH", "open": 53.0, "high": 54.0, "low": 52.0, "close": 52.47, "volume": 1000},
        ]
    )
    hfq = pd.DataFrame(
        [
            {"date": "2026-05-22", "symbol": "601318", "market": "SH", "open": 150.0, "high": 151.0, "low": 147.0, "close": 148.41, "volume": 1000},
        ]
    )

    def fake_display(symbol, start=None, end=None, period="day", adjust="qfq"):
        calls.append(adjust)
        return hfq if adjust == "hfq" else qfq

    monkeypatch.setattr(data_service, "get_display_prices", fake_display)
    monkeypatch.setattr(data_service, "get_prices", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("local/backfill should not run")))

    payload = data_service.get_price_payload(["601318"], data_source="tencent", adjust="hfq")

    assert calls == ["hfq"]
    assert payload["meta"]["adjust"] == "hfq"
    assert float(payload["prices"].iloc[0]["close"]) == 148.41


def test_stock_quote_derives_chinese_metrics_from_display_prices(monkeypatch):
    prices = pd.DataFrame(
        [
            {"date": "2026-05-21", "symbol": "600000", "market": "SH", "open": 8.80, "high": 8.95, "low": 8.76, "close": 8.90, "volume": 1000000, "amount": 8900000},
            {"date": "2026-05-22", "symbol": "600000", "market": "SH", "open": 8.93, "high": 8.98, "low": 8.91, "close": 8.96, "volume": 1234567, "amount": 11061720},
        ]
    )

    class FakeReader:
        def get_stock_profile(self, symbol):
            return {
                "symbol": str(symbol).zfill(6),
                "name": "浦发银行",
                "pinyin": "PFYH",
                "market": "SH",
                "display_name": "浦发银行 600000 · SH · PFYH",
                "source": "test",
            }

    monkeypatch.setattr(data_service, "get_dfcf_reader", lambda: FakeReader())
    monkeypatch.setattr(data_service, "get_display_prices", lambda symbol, start=None, end=None: prices)
    monkeypatch.setattr(data_service, "_fetch_tencent_quote", lambda symbol, market: {})

    quote = data_service.get_stock_quote("600000")
    labels = {item["label"]: item["value"] for item in quote["summary"] + quote["detail"]}

    assert quote["display_name"] == "浦发银行 600000 · SH · PFYH"
    for label in ["最新", "涨跌", "涨幅", "今开", "最高价", "最低价", "昨收", "成交量", "成交额", "振幅", "涨停", "跌停"]:
        assert label in labels
    assert labels["最新"] == "8.96"
    assert labels["涨幅"] == "+0.67%"
    assert labels["成交量"].endswith("手")


def test_chinese_number_format_helpers():
    assert data_service._format_amount(12345) == "1.23万"
    assert data_service._format_amount(123456789) == "1.23亿"
    assert data_service._format_percent(0.0345) == "+3.45%"
    assert data_service._format_percent(-0.021) == "-2.10%"


def test_load_market_prices_local_stock_does_not_fallback_demo(monkeypatch):
    class Req:
        mode = "stock"
        asset_type = None
        data_source = "local_dfcf"
        symbols = ["600000"]
        start_date = None
        end_date = None
        use_demo_data = False
        index = ""
        future = ""

    monkeypatch.setattr(data_service, "get_prices", lambda symbols, start, end, data_source="auto": pd.DataFrame())

    prices, meta = data_service.load_market_prices(Req())

    assert prices.empty
    assert meta["data_source"] == "local_dfcf"
    assert meta["row_count"] == 0
    assert "error" in meta


def test_load_market_prices_future_uses_future_loader(monkeypatch):
    class Req:
        mode = "future"
        asset_type = None
        data_source = "local_dfcf"
        symbols = ["IFM0"]
        future = "IFM0"
        start_date = None
        end_date = None
        use_demo_data = False
        index = ""

    frame = pd.DataFrame([
        {"date": "2024-01-02", "symbol": "IFM0", "market": "FUTURE", "open": 1, "high": 2, "low": 1, "close": 2, "volume": 100, "amount": 200},
    ])
    monkeypatch.setattr(data_service, "get_future_prices", lambda symbols, start=None, end=None: frame)

    prices, meta = data_service.load_market_prices(Req())

    assert not prices.empty
    assert prices.iloc[0]["asset_type"] == "future"
    assert meta["asset_type"] == "future"
