"""Data API routes."""
from __future__ import annotations

from fastapi import APIRouter, Query
import pandas as pd

from server.services import data_service

router = APIRouter(prefix="/data", tags=["data"])


@router.get("/indices")
def list_indices():
    return data_service.get_indices()


@router.get("/source/status")
def get_source_status():
    return data_service.get_source_status()


@router.get("/market/overview")
def get_market_overview():
    return data_service.get_market_overview()


@router.get("/instruments/status")
def get_instruments_status():
    return data_service.get_instruments_status()


@router.get("/instruments/search")
def search_instruments(q: str = "", asset_type: str = "all"):
    return data_service.search_instruments(q, asset_type=asset_type)


@router.get("/stocks/search")
def search_stocks(q: str = Query(..., min_length=1)):
    return data_service.search_stocks(q)


@router.get("/futures/search")
def search_futures(q: str = ""):
    return data_service.search_futures(q)


@router.get("/futures/{symbol}/prices")
def get_future_prices(
    symbol: str,
    start: str | None = None,
    end: str | None = None,
):
    prices = data_service.get_future_prices([symbol], start, end)
    if prices.empty:
        return {"data": [], "prices": [], "count": 0, "meta": {"asset_type": "future", "symbol": symbol, "error": "本地期货行情不可用或暂不可解析"}}
    return {"data": _records(prices), "prices": _records(prices), "count": len(prices), "meta": data_service.describe_prices(prices, "local_dfcf", [symbol], start, end) | {"asset_type": "future"}}


@router.get("/stocks/{symbol}/profile")
def get_stock_profile(
    symbol: str,
    start: str | None = None,
    end: str | None = None,
    data_source: str = "auto",
):
    return data_service.get_stock_profile(symbol, start, end, data_source=data_source)


@router.get("/stocks/{symbol}/quote")
def get_stock_quote(
    symbol: str,
    start: str | None = None,
    end: str | None = None,
    data_source: str = "auto",
):
    return data_service.get_stock_quote(symbol, start, end, data_source=data_source)


@router.get("/prices")
def get_prices(
    symbols: str = Query(..., description="Comma-separated symbol list"),
    start: str | None = None,
    end: str | None = None,
    data_source: str = "auto",
    include_indicators: bool = False,
    period: str = "day",
    adjust: str = "qfq",
):
    sym_list = [s.strip() for s in symbols.split(",") if s.strip()]
    payload = data_service.get_price_payload(sym_list, start, end, data_source=data_source, include_indicators=include_indicators, period=period, adjust=adjust)
    prices = payload["prices"]
    if prices.empty:
        return {"data": [], "prices": [], "indicators": [], "count": 0, "meta": payload["meta"]}
    indicators = payload["indicators"]
    return {
        "data": _records(prices),
        "prices": _records(prices),
        "indicators": _records(indicators) if not indicators.empty else [],
        "count": len(prices),
        "meta": payload["meta"],
    }


@router.get("/index/{index_code}/constituents")
def get_constituents(index_code: str):
    return data_service.get_index_constituents(index_code)


@router.get("/index/{index_code}/prices")
def get_index_prices(
    index_code: str,
    start: str | None = None,
    end: str | None = None,
    data_source: str = "auto",
    mode: str = "constituents",
    period: str = "day",
    adjust: str = "qfq",
):
    prices = data_service.get_index_market_prices(index_code, start, end, data_source=data_source, index_mode=mode, period=period, adjust=adjust)
    if prices.empty:
        return {"data": [], "prices": [], "count": 0, "meta": {"asset_type": "index", "index": index_code, "mode": mode, "period": period, "adjust": adjust, "error": "指数行情或成分数据不可用"}}
    return {"data": _records(prices), "prices": _records(prices), "count": len(prices), "meta": data_service.describe_prices(prices, data_source, [index_code], start, end) | {"asset_type": "index", "mode": mode, "period": period, "adjust": adjust}}


def _records(prices: pd.DataFrame) -> list[dict]:
    frame = prices.copy()
    for column in frame.columns:
        if pd.api.types.is_datetime64_any_dtype(frame[column]):
            has_time = (
                frame[column].dt.hour.ne(0)
                | frame[column].dt.minute.ne(0)
                | frame[column].dt.second.ne(0)
                | frame[column].dt.microsecond.ne(0)
            ).any()
            frame[column] = frame[column].dt.strftime("%Y-%m-%d %H:%M" if has_time else "%Y-%m-%d")
    frame = frame.astype(object).where(pd.notna(frame), None)
    return frame.to_dict(orient="records")
