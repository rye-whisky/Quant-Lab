import pandas as pd

from server.schemas.api import FactorAnalysisRequest
from server.services import factor_analysis_service


def test_factor_analysis_uses_market_loader(monkeypatch):
    prices = pd.DataFrame(
        [
            {"date": f"2024-01-{day:02d}", "symbol": symbol, "open": 10 + day, "high": 11 + day, "low": 9 + day, "close": 10 + day, "volume": 1000 + day}
            for day in range(1, 30)
            for symbol in ["600000", "000001", "300750", "601318", "000002", "000003"]
        ]
    )
    seen = {}

    def fake_loader(req):
        seen["mode"] = req.mode
        seen["data_source"] = req.data_source
        seen["symbols"] = req.symbols
        return prices, {"data_source": req.data_source, "asset_type": req.mode, "row_count": len(prices), "symbol_count": 6}

    monkeypatch.setattr(factor_analysis_service.data_service, "load_market_prices", fake_loader)

    req = FactorAnalysisRequest(
        factor_ids=["momentum"],
        mode="stock",
        data_source="local_dfcf",
        symbols=["600000", "000001"],
    )
    results = factor_analysis_service.compute_factor_ic_analysis(req, max_forward_days=5)

    assert seen == {"mode": "stock", "data_source": "local_dfcf", "symbols": ["600000", "000001"]}
    assert results
    assert results[0]["data_source"]["data_source"] == "local_dfcf"
