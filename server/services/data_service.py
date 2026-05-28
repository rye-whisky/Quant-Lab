"""Data service – MX Skills + AKShare with Parquet caching."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from functools import lru_cache
import re

import pandas as pd
import requests
from quant_lab.data import make_demo_prices, normalize_prices
from quant_lab.dfcf_local import DfcfDayDataReader, DfcfLocalDataError

_CACHE_DIR = Path("data/quant_lab/cache")
_CACHE_DIR.mkdir(parents=True, exist_ok=True)

DATA_SOURCE_AUTO = "auto"
DATA_SOURCE_LOCAL = "local_dfcf"
DATA_SOURCE_AKSHARE = "akshare"
DATA_SOURCE_DEMO = "demo"
DATA_SOURCE_TENCENT = "tencent"
VALID_DATA_SOURCES = {DATA_SOURCE_AUTO, DATA_SOURCE_LOCAL, DATA_SOURCE_AKSHARE, DATA_SOURCE_DEMO, DATA_SOURCE_TENCENT}
VALID_ASSET_TYPES = {"stock", "index", "future"}
DISPLAY_PRICE_SOURCE = DATA_SOURCE_TENCENT

A_SHARE_INDICES: list[dict[str, str]] = [
    {"code": "000300", "name": "沪深300"},
    {"code": "000905", "name": "中证500"},
    {"code": "000852", "name": "中证1000"},
    {"code": "000016", "name": "上证50"},
    {"code": "399006", "name": "创业板指"},
    {"code": "000688", "name": "科创50"},
    {"code": "000001", "name": "上证指数"},
    {"code": "399001", "name": "深证成指"},
]


def get_indices() -> list[dict[str, str]]:
    return A_SHARE_INDICES


def get_dfcf_reader() -> DfcfDayDataReader:
    return _get_dfcf_reader(os.environ.get("DFCF_DATA_ROOT", r"H:\dfcf\data"))


@lru_cache(maxsize=4)
def _get_dfcf_reader(root: str) -> DfcfDayDataReader:
    return DfcfDayDataReader(root)


def get_source_status() -> dict[str, Any]:
    try:
        return get_dfcf_reader().status()
    except Exception as exc:
        return {
            "source": DATA_SOURCE_LOCAL,
            "root": os.environ.get("DFCF_DATA_ROOT", r"H:\dfcf\data"),
            "available": False,
            "markets": [],
            "error": str(exc),
        }


def get_market_overview() -> dict[str, Any]:
    try:
        return get_dfcf_reader().overview()
    except Exception as exc:
        return {
            "root": os.environ.get("DFCF_DATA_ROOT", r"H:\dfcf\data"),
            "available": False,
            "files": [],
            "error": str(exc),
        }


def normalize_asset_type(value: str | None, mode: str | None = None) -> str:
    candidate = (value or mode or "stock").strip().lower()
    return candidate if candidate in VALID_ASSET_TYPES else "stock"


def load_market_prices(request_like: Any) -> tuple[pd.DataFrame, dict[str, Any]]:
    asset_type = normalize_asset_type(getattr(request_like, "asset_type", None), getattr(request_like, "mode", None))
    data_source = _normalize_data_source(getattr(request_like, "data_source", DATA_SOURCE_AUTO))
    start = getattr(request_like, "start_date", None)
    end = getattr(request_like, "end_date", None)
    if getattr(request_like, "use_demo_data", False) or data_source == DATA_SOURCE_DEMO:
        prices = make_demo_prices()
        prices["asset_type"] = asset_type
        return prices, describe_prices(prices, DATA_SOURCE_DEMO, list(prices["symbol"].unique()), start, end) | {"asset_type": asset_type, "attempts": ["demo"]}

    attempts: list[dict[str, Any]] = []
    try:
        if asset_type == "stock":
            symbols = list(getattr(request_like, "symbols", []) or [])
            prices = get_prices(symbols, start, end, data_source=data_source)
            attempts.append({"asset_type": "stock", "data_source": data_source, "row_count": int(len(prices))})
        elif asset_type == "index":
            index_code = getattr(request_like, "index", "") or (getattr(request_like, "symbols", []) or [""])[0]
            index_mode = getattr(request_like, "index_mode", "constituents") or "constituents"
            prices = get_index_market_prices(index_code, start, end, data_source=data_source, index_mode=index_mode)
            attempts.append({"asset_type": "index", "mode": index_mode, "code": index_code, "row_count": int(len(prices))})
        else:
            symbols = list(getattr(request_like, "symbols", []) or [])
            future = getattr(request_like, "future", "") or (symbols[0] if symbols else "")
            targets = symbols or ([future] if future else [])
            prices = get_future_prices(targets, start, end)
            attempts.append({"asset_type": "future", "symbols": targets, "row_count": int(len(prices))})
        if prices is not None and not prices.empty:
            prices = _finalize_market_prices(prices, asset_type)
            meta = describe_prices(prices, data_source, list(prices["symbol"].astype(str).unique()), start, end)
            meta.update({"asset_type": asset_type, "attempts": attempts, "fallback_used": False})
            return prices, meta
        if data_source == DATA_SOURCE_LOCAL:
            meta = {
                "data_source": data_source,
                "asset_type": asset_type,
                "requested_symbols": _request_symbols_for_meta(request_like),
                "start_date": start,
                "end_date": end,
                "row_count": 0,
                "symbol_count": 0,
                "attempts": attempts,
                "error": "本地数据未找到或暂不可解析",
            }
            return pd.DataFrame(), meta
    except Exception as exc:
        attempts.append({"error": str(exc), "data_source": data_source, "asset_type": asset_type})
        if data_source == DATA_SOURCE_LOCAL:
            return pd.DataFrame(), {
                "data_source": data_source,
                "asset_type": asset_type,
                "requested_symbols": _request_symbols_for_meta(request_like),
                "start_date": start,
                "end_date": end,
                "row_count": 0,
                "symbol_count": 0,
                "attempts": attempts,
                "error": str(exc),
            }
    if data_source == DATA_SOURCE_AUTO:
        fallback = _fallback_market_prices(request_like, asset_type, start, end)
        attempts.extend(fallback[1].get("attempts", []))
        if not fallback[0].empty:
            meta = fallback[1]
            meta["attempts"] = attempts
            meta["fallback_used"] = True
            return fallback
    return pd.DataFrame(), {
        "data_source": data_source,
        "asset_type": asset_type,
        "requested_symbols": _request_symbols_for_meta(request_like),
        "start_date": start,
        "end_date": end,
        "row_count": 0,
        "symbol_count": 0,
        "attempts": attempts,
        "error": "没有可用行情数据",
    }


def _fallback_market_prices(request_like: Any, asset_type: str, start: str | None, end: str | None) -> tuple[pd.DataFrame, dict[str, Any]]:
    attempts: list[dict[str, Any]] = []
    if asset_type == "stock":
        symbols = list(getattr(request_like, "symbols", []) or [])
        prices = get_prices(symbols, start, end, data_source=DATA_SOURCE_AKSHARE)
        attempts.append({"data_source": DATA_SOURCE_AKSHARE, "asset_type": asset_type, "row_count": int(len(prices))})
    elif asset_type == "index":
        index_code = getattr(request_like, "index", "")
        index_mode = getattr(request_like, "index_mode", "constituents") or "constituents"
        prices = get_index_market_prices(index_code, start, end, data_source=DATA_SOURCE_AKSHARE, index_mode=index_mode)
        attempts.append({"data_source": DATA_SOURCE_AKSHARE, "asset_type": asset_type, "row_count": int(len(prices))})
    else:
        prices = pd.DataFrame()
        attempts.append({"data_source": DATA_SOURCE_AKSHARE, "asset_type": asset_type, "row_count": 0, "error": "期货网络回退暂未启用"})
    if prices is not None and not prices.empty:
        prices = _finalize_market_prices(prices, asset_type)
        meta = describe_prices(prices, DATA_SOURCE_AKSHARE, list(prices["symbol"].astype(str).unique()), start, end)
        meta.update({"asset_type": asset_type, "attempts": attempts})
        return prices, meta
    return pd.DataFrame(), {"data_source": DATA_SOURCE_AKSHARE, "asset_type": asset_type, "attempts": attempts, "row_count": 0, "symbol_count": 0}


def _finalize_market_prices(prices: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    frame = prices.copy()
    frame["asset_type"] = asset_type
    if "amount" not in frame.columns:
        frame["amount"] = pd.to_numeric(frame.get("close"), errors="coerce") * pd.to_numeric(frame.get("volume"), errors="coerce")
    if "market" not in frame.columns:
        frame["market"] = asset_type.upper()
    frame = normalize_prices(frame)
    frame["asset_type"] = asset_type
    if "amount" not in frame.columns:
        frame["amount"] = pd.to_numeric(frame["close"], errors="coerce") * pd.to_numeric(frame["volume"], errors="coerce")
    return frame


def _request_symbols_for_meta(request_like: Any) -> list[str]:
    symbols = list(getattr(request_like, "symbols", []) or [])
    for attr in ["index", "future"]:
        value = getattr(request_like, attr, "")
        if value:
            symbols.append(value)
    return symbols


def search_stocks(query: str) -> list[dict[str, str]]:
    try:
        local_results = get_dfcf_reader().search_stocks(query)
        if local_results:
            return _enrich_stock_search_results(query, local_results)
    except Exception:
        pass
    results: list[dict[str, str]] = []
    try:
        import akshare as ak
        df = ak.stock_zh_a_spot_em()
        mask = df["名称"].str.contains(query, na=False) | df["代码"].str.contains(query, na=False)
        matched = df[mask].head(20)
        for _, row in matched.iterrows():
            results.append({
                "symbol": row["代码"],
                "name": row["名称"],
                "industry": str(row.get("行业", "")),
                "source": DATA_SOURCE_AKSHARE,
            })
    except Exception:
        pass
    return results


def _enrich_stock_search_results(query: str, rows: list[dict[str, str]]) -> list[dict[str, str]]:
    q = str(query or "").strip()
    if not q.isdigit():
        return rows
    target = q[-6:].zfill(6)
    enriched: list[dict[str, str]] = []
    for row in rows:
        item = dict(row)
        symbol = str(item.get("symbol") or "").zfill(6)
        name = str(item.get("name") or "")
        if symbol == target and (not name or name == symbol):
            market = item.get("market") or ("SH" if symbol.startswith("6") else "SZ")
            quote = _fetch_tencent_quote(symbol, market)
            if quote.get("name"):
                item["name"] = str(quote["name"])
                pinyin = item.get("pinyin") or ""
                item["display_name"] = f"{item['name']} {symbol} · {market}" + (f" · {pinyin}" if pinyin else "")
        item.setdefault("asset_type", "stock")
        enriched.append(item)
    return enriched


def search_instruments(query: str, asset_type: str = "all") -> list[dict[str, str]]:
    kind = (asset_type or "all").lower()
    results: list[dict[str, str]] = []
    if kind in {"all", "stock"}:
        results.extend([{**row, "asset_type": "stock"} for row in search_stocks(query)])
    if kind in {"all", "index"}:
        q = str(query or "").upper()
        for item in A_SHARE_INDICES:
            if not q or q in item["code"] or q in item["name"].upper():
                results.append({
                    "symbol": item["code"],
                    "name": item["name"],
                    "market": "INDEX",
                    "asset_type": "index",
                    "display_name": f"{item['name']} {item['code']} · 指数",
                    "source": "built_in",
                })
    if kind in {"all", "future"}:
        results.extend(search_futures(query))
    return results[:30]


def get_instruments_status() -> dict[str, Any]:
    stock_status = get_source_status()
    futures = discover_futures()
    return {
        "root": os.environ.get("DFCF_DATA_ROOT", r"H:\dfcf\data"),
        "stock": {"available": bool(stock_status.get("available")), "count": sum(int(item.get("code_count", 0)) for item in stock_status.get("markets", []) if item.get("market") in {"SH", "SZ"})},
        "index": {"available": True, "count": len(A_SHARE_INDICES)},
        "future": {"available": bool(futures), "count": len(futures), "parseable_count": sum(1 for item in futures if item.get("parseable"))},
    }


def warm_stock_master() -> dict[str, Any]:
    try:
        master = get_dfcf_reader().read_stock_master()
        return {
            "available": not master.empty,
            "stock_count": int(len(master)),
            "source": DATA_SOURCE_LOCAL,
        }
    except Exception as exc:
        return {"available": False, "stock_count": 0, "source": DATA_SOURCE_LOCAL, "error": str(exc)}


def get_stock_profile(symbol: str, start: str | None = None, end: str | None = None, data_source: str = DATA_SOURCE_AUTO) -> dict[str, Any]:
    profile = get_dfcf_reader().get_stock_profile(symbol)
    prices = get_display_prices(profile["symbol"], start=start, end=end)
    effective_source = DATA_SOURCE_TENCENT if not prices.empty else data_source
    if prices.empty:
        prices = get_prices([profile["symbol"]], start=start, end=end, data_source=data_source)
        effective_source = data_source
    if prices.empty:
        return {**profile, "latest_trade_date": None, "latest_close": None, "pct_change": None, "volume": None, "data_source": data_source}
    one = prices[prices["symbol"] == profile["symbol"]].sort_values("date")
    latest = one.iloc[-1]
    previous_close = float(one.iloc[-2]["close"]) if len(one) > 1 else None
    latest_close = float(latest["close"])
    pct_change = latest_close / previous_close - 1 if previous_close else None
    amplitude = (float(latest["high"]) - float(latest["low"])) / previous_close if previous_close else None
    return {
        **profile,
        "latest_trade_date": pd.Timestamp(latest["date"]).date().isoformat(),
        "latest_close": latest_close,
        "pct_change": pct_change,
        "volume": int(latest["volume"]),
        "amplitude": amplitude,
        "data_source": effective_source,
    }


def get_stock_quote(symbol: str, start: str | None = None, end: str | None = None, data_source: str = DATA_SOURCE_AUTO) -> dict[str, Any]:
    profile = get_dfcf_reader().get_stock_profile(symbol)
    clean_symbol = profile["symbol"]
    market = (profile.get("market") or ("SH" if clean_symbol.startswith("6") else "SZ")).upper()
    prices = get_display_prices(clean_symbol, start=start, end=end)
    effective_source = DATA_SOURCE_TENCENT if not prices.empty else data_source
    if prices.empty:
        prices = get_prices([clean_symbol], start=start, end=end, data_source=data_source)
        effective_source = data_source

    quote = _fetch_tencent_quote(clean_symbol, market) if effective_source in {DATA_SOURCE_TENCENT, DATA_SOURCE_AUTO} else {}
    one = prices[prices["symbol"] == clean_symbol].sort_values("date") if not prices.empty else pd.DataFrame()
    latest = one.iloc[-1] if not one.empty else None
    previous = one.iloc[-2] if len(one) > 1 else None

    price = _first_number(quote.get("price"), latest.get("close") if latest is not None else None)
    previous_close = _first_number(quote.get("previous_close"), previous.get("close") if previous is not None else None)
    open_price = _first_number(quote.get("open"), latest.get("open") if latest is not None else None)
    high = _first_number(quote.get("high"), latest.get("high") if latest is not None else None)
    low = _first_number(quote.get("low"), latest.get("low") if latest is not None else None)
    volume = _first_number(quote.get("volume"), latest.get("volume") if latest is not None else None)
    amount = _first_number(quote.get("amount"), latest.get("amount") if latest is not None and "amount" in latest else None)
    if amount is None and price is not None and volume is not None:
        amount = price * volume

    change = price - previous_close if price is not None and previous_close else None
    pct_change = change / previous_close if change is not None and previous_close else None
    amplitude = (high - low) / previous_close if high is not None and low is not None and previous_close else None
    limit_rate = 0.2 if clean_symbol.startswith(("30", "68")) else 0.1
    limit_up = _first_number(quote.get("limit_up"), previous_close * (1 + limit_rate) if previous_close else None)
    limit_down = _first_number(quote.get("limit_down"), previous_close * (1 - limit_rate) if previous_close else None)
    market_cap = _first_number(quote.get("market_cap"))
    float_market_cap = _first_number(quote.get("float_market_cap"))
    total_shares = market_cap / price if market_cap is not None and price else None
    float_shares = float_market_cap / price if float_market_cap is not None and price else None
    latest_trade_date = None
    if latest is not None:
        latest_trade_date = pd.Timestamp(latest["date"]).date().isoformat()
    elif quote.get("trade_date"):
        latest_trade_date = str(quote["trade_date"])

    tone = _tone(change)
    summary = [
        _metric("今开", _format_price(open_price), _tone(open_price - previous_close if open_price is not None and previous_close else None)),
        _metric("最高价", _format_price(high), _tone(high - previous_close if high is not None and previous_close else None)),
        _metric("最低价", _format_price(low), _tone(low - previous_close if low is not None and previous_close else None)),
        _metric("昨收", _format_price(previous_close)),
        _metric("成交量", _format_volume(volume)),
        _metric("成交额", _format_amount(amount)),
        _metric("换手率", _format_percent(quote.get("turnover_rate"), signed=False)),
        _metric("总市值", _format_amount(market_cap)),
        _metric("流通市值", _format_amount(float_market_cap)),
    ]
    trading_metrics = [
        _metric("最新", _format_price(price), tone),
        _metric("涨跌", _format_change(change), tone),
        _metric("涨幅", _format_percent(pct_change), tone),
        _metric("振幅", _format_percent(amplitude, signed=False)),
        _metric("量比", _format_plain(quote.get("volume_ratio"))),
        _metric("换手率", _format_percent(quote.get("turnover_rate"), signed=False)),
        _metric("成交量", _format_volume(volume)),
        _metric("成交额", _format_amount(amount)),
        _metric("涨停", _format_price(limit_up), "up"),
        _metric("跌停", _format_price(limit_down), "down"),
    ]
    valuation_metrics = [
        _metric("市盈率(动)", _format_plain(quote.get("pe_dynamic"))),
        _metric("市盈率(TTM)", _format_plain(quote.get("pe_ttm"))),
        _metric("市净率", _format_plain(quote.get("pb"))),
        _metric("市销率", "-"),
        _metric("股息率", _format_percent(quote.get("dividend_yield"), signed=False)),
        _metric("总市值", _format_amount(market_cap)),
        _metric("流通市值", _format_amount(float_market_cap)),
        _metric("总股本", _format_shares(total_shares), derived=total_shares is not None),
        _metric("流通股本", _format_shares(float_shares), derived=float_shares is not None),
    ]
    display_name_base = quote.get("name") or profile.get("name") or clean_symbol
    display_name = f"{display_name_base} {clean_symbol} · {market}"
    if profile.get("pinyin"):
        display_name = f"{display_name} · {profile['pinyin']}"
    display_source_name = "腾讯展示行情" if quote or effective_source == DATA_SOURCE_TENCENT else effective_source
    basic_metrics = [
        _metric("股票名称", display_name_base),
        _metric("股票代码", clean_symbol),
        _metric("市场", market),
        _metric("数据来源", display_source_name),
        _metric("最新交易日", latest_trade_date or "-"),
        _metric("上市日期", "-"),
        _metric("行业", profile.get("industry") or "-"),
        _metric("交易状态", "日线数据"),
    ]
    detail = trading_metrics + valuation_metrics + basic_metrics
    overview = [
        {"group": "交易概况", "items": trading_metrics},
        {"group": "估值与市值", "items": valuation_metrics},
        {"group": "基础资料", "items": basic_metrics},
    ]
    return {
        **profile,
        "name": display_name_base,
        "market": market,
        "display_name": display_name,
        "price": price,
        "change": change,
        "pct_change": pct_change,
        "latest_trade_date": latest_trade_date,
        "source": DATA_SOURCE_TENCENT if quote or effective_source == DATA_SOURCE_TENCENT else effective_source,
        "data_source": DATA_SOURCE_TENCENT if quote or effective_source == DATA_SOURCE_TENCENT else effective_source,
        "summary": summary,
        "detail": detail,
        "overview": overview,
    }


def get_prices(
    symbols: list[str],
    start: str | None = None,
    end: str | None = None,
    data_source: str = DATA_SOURCE_AUTO,
) -> pd.DataFrame:
    if not symbols:
        return pd.DataFrame()
    source = _normalize_data_source(data_source)
    if source == DATA_SOURCE_DEMO:
        return make_demo_prices()
    if source in {DATA_SOURCE_AUTO, DATA_SOURCE_LOCAL}:
        local = _fetch_local_prices(symbols, start, end)
        if local is not None and not local.empty:
            return local
        if source == DATA_SOURCE_LOCAL:
            return pd.DataFrame()
    all_frames: list[pd.DataFrame] = []
    for sym in symbols:
        cached = _load_cache(sym, start, end)
        if cached is not None:
            all_frames.append(cached)
            continue
        df = _fetch_prices(sym, start, end)
        if df is not None and not df.empty:
            _save_cache(sym, df, start, end)
            all_frames.append(df)
    if not all_frames:
        return pd.DataFrame()
    combined = pd.concat(all_frames, ignore_index=True)
    try:
        return normalize_prices(combined)
    except Exception:
        return combined


def get_price_payload(
    symbols: list[str],
    start: str | None = None,
    end: str | None = None,
    data_source: str = DATA_SOURCE_AUTO,
    include_indicators: bool = False,
    period: str = "day",
    adjust: str = "qfq",
) -> dict[str, Any]:
    effective_source = data_source
    prices = pd.DataFrame()
    normalized_period = _normalize_period(period)
    normalized_adjust = _normalize_adjust(adjust)
    if len(symbols) == 1 and data_source in {DATA_SOURCE_AUTO, DATA_SOURCE_TENCENT}:
        try:
            prices = get_display_prices(symbols[0], start, end, period=normalized_period, adjust=normalized_adjust)
        except TypeError as exc:
            if "unexpected keyword argument 'period'" not in str(exc):
                raise
            prices = get_display_prices(symbols[0], start, end)
        if not prices.empty:
            effective_source = DATA_SOURCE_TENCENT
    if prices.empty and data_source == DATA_SOURCE_TENCENT:
        effective_source = DATA_SOURCE_TENCENT
    elif prices.empty:
        prices = get_prices(symbols, start, end, data_source)
        if normalized_period in {"week", "month"} and not prices.empty:
            prices = _resample_ohlcv(prices, normalized_period)
    payload = {
        "prices": prices,
        "indicators": pd.DataFrame(),
        "meta": describe_prices(prices, effective_source, symbols, start, end) | {"period": normalized_period, "adjust": normalized_adjust},
    }
    if include_indicators and len(symbols) == 1 and not prices.empty and normalized_period in {"day", "week", "month"}:
        one = prices[prices["symbol"] == str(symbols[0]).zfill(6)].copy()
        payload["indicators"] = compute_price_indicators(one)
    return payload


def get_display_prices(
    symbol: str,
    start: str | None = None,
    end: str | None = None,
    period: str = "day",
    asset_type: str = "stock",
    adjust: str = "qfq",
) -> pd.DataFrame:
    clean_symbol = str(symbol).strip().zfill(6)
    if asset_type == "index":
        symbol = clean_symbol
        market = "SH" if symbol.startswith("0") else "SZ"
    else:
        profile = get_dfcf_reader().get_stock_profile(symbol)
        symbol = profile["symbol"]
        market = profile.get("market") or ("SH" if symbol.startswith("6") else "SZ")
    normalized_period = _normalize_period(period)
    normalized_adjust = _normalize_adjust(adjust)
    if normalized_period == "intraday":
        frame = _fetch_tencent_intraday(symbol, market)
    elif normalized_period == "five_day":
        frame = _fetch_tencent_five_day(symbol, market)
    elif normalized_adjust != "none":
        frame = _fetch_tencent_fq_kline(symbol, market, normalized_period, normalized_adjust, limit=2000)
    else:
        frame = _fetch_tencent_kline(symbol, market, normalized_period, limit=2000)
    if frame is None or frame.empty:
        return pd.DataFrame()
    dates = pd.to_datetime(frame["date"])
    if start:
        frame = frame[dates >= pd.Timestamp(start)]
        dates = pd.to_datetime(frame["date"])
    if end:
        end_ts = pd.Timestamp(end)
        if normalized_period in {"intraday", "five_day"}:
            end_ts = end_ts + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        frame = frame[dates <= end_ts]
    if normalized_period in {"intraday", "five_day"}:
        return _normalize_display_rows(frame)
    return normalize_prices(frame)


def _fetch_tencent_daily(symbol: str, market: str, limit: int = 900) -> pd.DataFrame | None:
    return _fetch_tencent_kline(symbol, market, "day", limit)


def _fetch_tencent_kline(symbol: str, market: str, period: str = "day", limit: int = 900) -> pd.DataFrame | None:
    prefix = "sh" if market.upper() == "SH" else "sz"
    secid = f"{prefix}{str(symbol).zfill(6)}"
    url = "https://web.ifzq.gtimg.cn/appstock/app/kline/kline"
    period_key = _normalize_period(period)
    params = {"param": f"{secid},{period_key},,,{limit}"}
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=12)
        resp.raise_for_status()
        payload = resp.json()
        rows = (payload.get("data") or {}).get(secid, {}).get(period_key) or []
        return _tencent_rows_to_frame(rows, symbol, market)
    except Exception:
        return None


def _fetch_tencent_fq_kline(
    symbol: str,
    market: str,
    period: str = "day",
    adjust: str = "qfq",
    limit: int = 2000,
) -> pd.DataFrame | None:
    prefix = "sh" if market.upper() == "SH" else "sz"
    secid = f"{prefix}{str(symbol).zfill(6)}"
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    period_key = _normalize_period(period)
    adjust_key = "hfq" if _normalize_adjust(adjust) == "hfq" else "qfq"
    data_key = f"{adjust_key}{period_key}"
    params = {"param": f"{secid},{period_key},,,{limit},{adjust_key}"}
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=12)
        resp.raise_for_status()
        payload = resp.json()
        rows = (payload.get("data") or {}).get(secid, {}).get(data_key) or []
        return _tencent_rows_to_frame(rows, symbol, market)
    except Exception:
        return None


def _tencent_rows_to_frame(rows: list, symbol: str, market: str) -> pd.DataFrame:
    out = []
    for row in rows:
        if len(row) < 6:
            continue
        close = float(row[2])
        volume = int(float(row[5]) * 100)
        out.append(
            {
                "date": row[0],
                "symbol": str(symbol).zfill(6),
                "market": market.upper(),
                "open": float(row[1]),
                "close": close,
                "high": float(row[3]),
                "low": float(row[4]),
                "volume": volume,
                "amount": float(row[6]) if len(row) > 6 and _is_number(row[6]) else close * volume,
                "tradable": True,
                "is_st": False,
                "limit_up": False,
                "limit_down": False,
                "industry": "UNKNOWN",
            }
        )
    return pd.DataFrame(out)


def _fetch_tencent_intraday(symbol: str, market: str) -> pd.DataFrame | None:
    prefix = "sh" if market.upper() == "SH" else "sz"
    secid = f"{prefix}{str(symbol).zfill(6)}"
    url = "https://web.ifzq.gtimg.cn/appstock/app/minute/query"
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}
    try:
        resp = requests.get(url, params={"code": secid}, headers=headers, timeout=12)
        resp.raise_for_status()
        payload = resp.json()
        rows = (((payload.get("data") or {}).get(secid) or {}).get("data") or {}).get("data") or []
        trade_date = pd.Timestamp.today().strftime("%Y-%m-%d")
        return _minute_rows_to_frame(rows, symbol, market, trade_date)
    except Exception:
        return None


def _fetch_tencent_five_day(symbol: str, market: str) -> pd.DataFrame | None:
    prefix = "sh" if market.upper() == "SH" else "sz"
    secid = f"{prefix}{str(symbol).zfill(6)}"
    url = "https://web.ifzq.gtimg.cn/appstock/app/day/query"
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}
    try:
        resp = requests.get(url, params={"code": secid}, headers=headers, timeout=12)
        resp.raise_for_status()
        payload = resp.json()
        days = ((payload.get("data") or {}).get(secid) or {}).get("data") or []
        frames = []
        for day in days[-5:]:
            date_text = str(day.get("date", ""))
            if len(date_text) == 8:
                trade_date = f"{date_text[:4]}-{date_text[4:6]}-{date_text[6:8]}"
            else:
                trade_date = pd.Timestamp.today().strftime("%Y-%m-%d")
            frame = _minute_rows_to_frame(day.get("data") or [], symbol, market, trade_date)
            if frame is not None and not frame.empty:
                frames.append(frame)
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    except Exception:
        return None


def _minute_rows_to_frame(rows: list[str], symbol: str, market: str, trade_date: str) -> pd.DataFrame:
    out: list[dict[str, Any]] = []
    prev_price: float | None = None
    prev_volume = 0.0
    prev_amount = 0.0
    for item in rows:
        parts = str(item).split()
        if len(parts) < 4:
            continue
        time_text, price_text, volume_text, amount_text = parts[:4]
        price = _parse_float(price_text)
        volume = _parse_float(volume_text)
        amount = _parse_float(amount_text)
        if price is None or volume is None:
            continue
        minute_volume = max(volume - prev_volume, 0.0) if prev_volume else volume
        minute_amount = max((amount or 0.0) - prev_amount, 0.0) if prev_amount else (amount or 0.0)
        open_price = prev_price if prev_price is not None else price
        out.append({
            "date": f"{trade_date} {time_text[:2]}:{time_text[2:4]}",
            "symbol": str(symbol).zfill(6),
            "market": market.upper(),
            "open": float(open_price),
            "high": float(max(open_price, price)),
            "low": float(min(open_price, price)),
            "close": float(price),
            "volume": int(minute_volume * 100),
            "amount": float(minute_amount),
            "tradable": True,
            "is_st": False,
            "limit_up": False,
            "limit_down": False,
            "industry": "UNKNOWN",
        })
        prev_price = price
        prev_volume = volume
        prev_amount = amount or 0.0
    return pd.DataFrame(out)


def _normalize_period(period: str | None) -> str:
    value = str(period or "day").strip().lower()
    aliases = {
        "1d": "day",
        "daily": "day",
        "日k": "day",
        "week": "week",
        "weekly": "week",
        "周k": "week",
        "month": "month",
        "monthly": "month",
        "月k": "month",
        "intraday": "intraday",
        "minute": "intraday",
        "分时": "intraday",
        "five_day": "five_day",
        "five": "five_day",
        "5day": "five_day",
        "五日": "five_day",
    }
    return aliases.get(value, value if value in {"day", "week", "month", "intraday", "five_day"} else "day")


def _normalize_adjust(adjust: str | None) -> str:
    value = str(adjust or "qfq").strip().lower()
    aliases = {
        "front": "qfq",
        "forward": "qfq",
        "pre": "qfq",
        "前复权": "qfq",
        "qfq": "qfq",
        "back": "hfq",
        "backward": "hfq",
        "post": "hfq",
        "后复权": "hfq",
        "hfq": "hfq",
        "none": "none",
        "raw": "none",
        "bfq": "none",
        "不复权": "none",
        "不复权": "none",
        "": "qfq",
    }
    return aliases.get(value, value if value in {"qfq", "hfq", "none"} else "qfq")


def _normalize_display_rows(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy()
    data["date"] = pd.to_datetime(data["date"])
    data["symbol"] = data["symbol"].astype(str)
    for col in ["open", "high", "low", "close", "volume"]:
        data[col] = pd.to_numeric(data[col], errors="coerce")
    data = data.dropna(subset=["date", "symbol", "close"])
    defaults = {
        "as_of_date": data["date"],
        "tradable": True,
        "is_st": False,
        "limit_up": False,
        "limit_down": False,
        "industry": "UNKNOWN",
        "market_cap": pd.NA,
    }
    for col, value in defaults.items():
        if col not in data.columns:
            data[col] = value
    return data.sort_values(["date", "symbol"]).reset_index(drop=True)


def _resample_ohlcv(prices: pd.DataFrame, period: str) -> pd.DataFrame:
    if prices.empty:
        return prices
    frames: list[pd.DataFrame] = []
    rule = "W-FRI" if period == "week" else "M"
    for symbol, group in prices.copy().groupby("symbol"):
        data = group.sort_values("date").copy()
        data["date"] = pd.to_datetime(data["date"])
        data = data.set_index("date")
        agg = data.resample(rule).agg({
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }).dropna(subset=["close"])
        agg["symbol"] = symbol
        agg["market"] = data["market"].iloc[-1] if "market" in data.columns and not data.empty else ""
        agg["amount"] = agg["close"] * agg["volume"]
        frames.append(agg.reset_index())
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def compute_price_indicators(prices: pd.DataFrame) -> pd.DataFrame:
    if prices.empty:
        return pd.DataFrame()
    data = prices.sort_values("date").copy()
    close = pd.to_numeric(data["close"], errors="coerce")
    high = pd.to_numeric(data["high"], errors="coerce")
    low = pd.to_numeric(data["low"], errors="coerce")
    volume = pd.to_numeric(data["volume"], errors="coerce")
    for window in [5, 10, 20, 60]:
        data[f"ma{window}"] = close.rolling(window, min_periods=1).mean()
    data["vol_ma5"] = volume.rolling(5, min_periods=1).mean()
    data["vol_ma10"] = volume.rolling(10, min_periods=1).mean()
    ema12 = close.ewm(span=12, adjust=False, min_periods=1).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=1).mean()
    data["dif"] = ema12 - ema26
    data["dea"] = data["dif"].ewm(span=9, adjust=False, min_periods=1).mean()
    data["macd_hist"] = (data["dif"] - data["dea"]) * 2
    low9 = low.rolling(9, min_periods=1).min()
    high9 = high.rolling(9, min_periods=1).max()
    rsv = ((close - low9) / (high9 - low9).replace(0, pd.NA) * 100).fillna(50)
    data["kdj_k"] = rsv.ewm(alpha=1 / 3, adjust=False).mean()
    data["kdj_d"] = data["kdj_k"].ewm(alpha=1 / 3, adjust=False).mean()
    data["kdj_j"] = 3 * data["kdj_k"] - 2 * data["kdj_d"]
    data["rsi6"] = _rsi(close, 6)
    data["rsi14"] = _rsi(close, 14)
    data["boll_mid"] = close.rolling(20, min_periods=1).mean()
    boll_std = close.rolling(20, min_periods=2).std().fillna(0)
    data["boll_upper"] = data["boll_mid"] + 2 * boll_std
    data["boll_lower"] = data["boll_mid"] - 2 * boll_std
    cols = [
        "date", "symbol", "ma5", "ma10", "ma20", "ma60", "vol_ma5", "vol_ma10",
        "dif", "dea", "macd_hist", "kdj_k", "kdj_d", "kdj_j", "rsi6", "rsi14",
        "boll_mid", "boll_upper", "boll_lower",
    ]
    return data[cols]


def _rsi(close: pd.Series, window: int) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(window, min_periods=1).mean()
    loss = (-delta.clip(upper=0)).rolling(window, min_periods=1).mean()
    rs = gain / loss.replace(0, pd.NA)
    rsi = 100 - 100 / (1 + rs)
    return rsi.fillna(50)


def _fetch_tencent_quote(symbol: str, market: str) -> dict[str, Any]:
    prefix = "sh" if market.upper() == "SH" else "sz"
    secid = f"{prefix}{str(symbol).zfill(6)}"
    url = f"https://qt.gtimg.cn/q={secid}"
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}
    try:
        resp = requests.get(url, headers=headers, timeout=8)
        resp.raise_for_status()
        text = resp.content.decode("gbk", errors="ignore")
        if '="' not in text:
            return {}
        body = text.split('="', 1)[1].rsplit('";', 1)[0]
        fields = body.split("~")
        if len(fields) < 45:
            return {}
        return {
            "name": fields[1],
            "symbol": fields[2],
            "price": _parse_float(fields[3]),
            "previous_close": _parse_float(fields[4]),
            "open": _parse_float(fields[5]),
            "volume": _parse_float(fields[6]) * 100 if _parse_float(fields[6]) is not None else None,
            "current_volume": _parse_float(fields[7]) * 100 if _parse_float(fields[7]) is not None else None,
            "high": _parse_float(fields[33]),
            "low": _parse_float(fields[34]),
            "amount": _parse_float(fields[37]) * 10000 if _parse_float(fields[37]) is not None else None,
            "turnover_rate": _parse_float(fields[38]) / 100 if _parse_float(fields[38]) is not None else None,
            "pe_dynamic": _parse_float(fields[39]),
            "pb": _parse_float(fields[46]) if len(fields) > 46 else None,
            "pe_ttm": _parse_float(fields[52]) if len(fields) > 52 else None,
            "dividend_yield": (_parse_float(fields[53]) / 100 if len(fields) > 53 and _parse_float(fields[53]) is not None else None),
            "volume_ratio": _parse_float(fields[49]) if len(fields) > 49 else None,
            "market_cap": _parse_float(fields[45]) * 100000000 if len(fields) > 45 and _parse_float(fields[45]) is not None else None,
            "float_market_cap": _parse_float(fields[44]) * 100000000 if len(fields) > 44 and _parse_float(fields[44]) is not None else None,
            "limit_up": _parse_float(fields[47]) if len(fields) > 47 else None,
            "limit_down": _parse_float(fields[48]) if len(fields) > 48 else None,
            "trade_date": _parse_trade_date(fields[30] if len(fields) > 30 else ""),
        }
    except Exception:
        return {}


def _metric(label: str, value: str, tone: str = "neutral", derived: bool = False) -> dict[str, Any]:
    item: dict[str, Any] = {"label": label, "value": value if value not in {"", "None", "nan"} else "-", "tone": tone}
    if derived:
        item["derived"] = True
    return item


def _tone(value: float | int | None) -> str:
    if value is None:
        return "neutral"
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return "neutral"


def _format_plain(value: Any, digits: int = 2) -> str:
    number = _parse_float(value)
    if number is None:
        return "-"
    return f"{number:.{digits}f}"


def _format_price(value: Any) -> str:
    number = _parse_float(value)
    if number is None:
        return "-"
    return f"{number:.2f}"


def _format_change(value: Any) -> str:
    number = _parse_float(value)
    if number is None:
        return "-"
    return f"{number:+.2f}"


def _format_percent(value: Any, signed: bool = True) -> str:
    number = _parse_float(value)
    if number is None:
        return "-"
    prefix = "+" if signed and number > 0 else ""
    return f"{prefix}{number * 100:.2f}%"


def _format_amount(value: Any) -> str:
    number = _parse_float(value)
    if number is None:
        return "-"
    abs_value = abs(number)
    if abs_value >= 100000000:
        return f"{number / 100000000:.2f}亿"
    if abs_value >= 10000:
        return f"{number / 10000:.2f}万"
    return f"{number:.2f}元"


def _format_volume(value: Any) -> str:
    number = _parse_float(value)
    if number is None:
        return "-"
    hands = number / 100
    abs_hands = abs(hands)
    if abs_hands >= 100000000:
        return f"{hands / 100000000:.2f}亿手"
    if abs_hands >= 10000:
        return f"{hands / 10000:.2f}万手"
    return f"{hands:.0f}手"


def _format_shares(value: Any) -> str:
    number = _parse_float(value)
    if number is None:
        return "-"
    abs_value = abs(number)
    if abs_value >= 100000000:
        return f"{number / 100000000:.2f}亿股"
    if abs_value >= 10000:
        return f"{number / 10000:.2f}万股"
    return f"{number:.0f}股"


def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    text = str(value).strip()
    if not text or text in {"-", "--", "None", "nan"}:
        return None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _first_number(*values: Any) -> float | None:
    for value in values:
        number = _parse_float(value)
        if number is not None:
            return number
    return None


def _is_number(value: Any) -> bool:
    return _parse_float(value) is not None


def _parse_trade_date(value: str) -> str | None:
    text = str(value or "").strip()
    if len(text) >= 8 and text[:8].isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    return None


def get_index_constituents(index_code: str) -> list[dict[str, str]]:
    try:
        import akshare as ak
        df = ak.index_stock_cons_csindex(symbol=index_code)
        results = []
        for _, row in df.head(50).iterrows():
            results.append({
                "symbol": str(row.get("成分券代码", "")),
                "name": str(row.get("成分券名称", "")),
            })
        return results
    except Exception:
        return []


def get_local_index_constituents(index_code: str) -> list[dict[str, str]]:
    path = Path(os.environ.get("DFCF_DATA_ROOT", r"H:\dfcf\data")) / "fwd_index_component.dat"
    if not path.exists():
        return []
    try:
        text = path.read_bytes().decode("gb18030", errors="ignore")
    except Exception:
        return []
    target = str(index_code).strip()
    symbols = sorted(set(re.findall(r"\b[036]\d{5}\b", text)))
    if target in {"000300", "000905", "000852", "000016"} and symbols:
        return [{"symbol": symbol, "name": symbol, "source": "local_dfcf"} for symbol in symbols[:500]]
    return []


def get_index_market_prices(
    index_code: str,
    start: str | None = None,
    end: str | None = None,
    data_source: str = DATA_SOURCE_AUTO,
    index_mode: str = "constituents",
    period: str = "day",
    adjust: str = "qfq",
) -> pd.DataFrame:
    normalized_period = _normalize_period(period)
    if index_mode == "index":
        display = get_display_prices(index_code, start, end, period=normalized_period, asset_type="index", adjust=adjust)
        if display is not None and not display.empty:
            display["asset_type"] = "index"
            return display
        local = _read_gss_kline_symbol(index_code, asset_type="index")
        if local is not None and not local.empty:
            local = _filter_dates(local, start, end)
            if normalized_period in {"week", "month"}:
                local = _resample_ohlcv(local, normalized_period)
            return local
        return pd.DataFrame()
    constituents = get_local_index_constituents(index_code)
    if not constituents:
        constituents = get_index_constituents(index_code)
    symbols = [item["symbol"] for item in constituents]
    if not symbols:
        return pd.DataFrame()
    return get_prices(symbols[:200], start, end, data_source=data_source)


def get_prices_for_index(
    index_code: str,
    start: str | None = None,
    end: str | None = None,
    data_source: str = DATA_SOURCE_AUTO,
) -> pd.DataFrame:
    constituents = get_index_constituents(index_code)
    symbols = [c["symbol"] for c in constituents]
    if not symbols:
        return make_demo_prices()
    return get_prices(symbols[:30], start, end, data_source=data_source)


def discover_futures() -> list[dict[str, Any]]:
    root = Path(os.environ.get("DFCF_DATA_ROOT", r"H:\dfcf\data"))
    candidates: list[Path] = []
    for rel in ["STOCK/GssKlineFile_v5", "STOCK/GssTrendFile_v3"]:
        folder = root / rel
        if folder.exists():
            candidates.extend(folder.glob("*.dat"))
    instruments: list[dict[str, Any]] = []
    for path in candidates:
        name = path.stem
        parts = name.split("_")
        symbol = parts[-1].upper()
        if not symbol or symbol.isdigit():
            continue
        is_future_like = symbol in {"IFM0", "IHM0", "ICM0", "IMM0"} or bool(re.match(r"^[A-Z]{1,3}\d{3,4}$", symbol))
        if not is_future_like:
            continue
        preview = _read_gss_kline_path(path, symbol=symbol, asset_type="future", validate_only=True)
        instruments.append({
            "symbol": symbol,
            "name": symbol,
            "market": parts[0] if parts else "FUTURE",
            "asset_type": "future",
            "display_name": f"{symbol} · 期货",
            "source": str(path),
            "parseable": preview is not None and not preview.empty,
            "file_size": path.stat().st_size,
        })
    dedup: dict[str, dict[str, Any]] = {}
    for item in instruments:
        existing = dedup.get(item["symbol"])
        if existing is None or (item["parseable"] and not existing.get("parseable")):
            dedup[item["symbol"]] = item
    return sorted(dedup.values(), key=lambda item: (not item.get("parseable"), item["symbol"]))[:200]


def search_futures(query: str = "") -> list[dict[str, str]]:
    q = str(query or "").strip().upper()
    rows = discover_futures()
    if q:
        rows = [row for row in rows if q in row["symbol"].upper() or q in row.get("display_name", "").upper()]
    return [
        {
            "symbol": str(row["symbol"]),
            "name": str(row.get("name") or row["symbol"]),
            "market": str(row.get("market") or "FUTURE"),
            "asset_type": "future",
            "display_name": f"{row['symbol']} · 期货",
            "source": str(row.get("source", "")),
        }
        for row in rows[:30]
    ]


def get_future_prices(symbols: list[str] | str, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    targets = [symbols] if isinstance(symbols, str) else list(symbols or [])
    if not targets:
        return pd.DataFrame()
    discovered = {item["symbol"].upper(): item for item in discover_futures()}
    frames: list[pd.DataFrame] = []
    for target in targets:
        symbol = str(target).strip().upper()
        item = discovered.get(symbol)
        if not item:
            continue
        frame = _read_gss_kline_path(Path(item["source"]), symbol=symbol, asset_type="future")
        if frame is not None and not frame.empty:
            frames.append(_filter_dates(frame, start, end))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _read_gss_kline_symbol(symbol: str, asset_type: str) -> pd.DataFrame | None:
    root = Path(os.environ.get("DFCF_DATA_ROOT", r"H:\dfcf\data"))
    for folder in [root / "STOCK" / "GssKlineFile_v5", root / "STOCK" / "GssTrendFile_v3"]:
        if not folder.exists():
            continue
        for path in folder.glob(f"*{symbol}*.dat"):
            frame = _read_gss_kline_path(path, symbol=str(symbol).upper(), asset_type=asset_type)
            if frame is not None and not frame.empty:
                return frame
    return None


def _read_gss_kline_path(path: Path, symbol: str, asset_type: str, validate_only: bool = False) -> pd.DataFrame | None:
    try:
        raw = path.read_bytes()
    except Exception:
        return None
    best: pd.DataFrame | None = None
    for record_size in [112, 104, 96, 80, 64, 56, 48, 40, 32]:
        for offset in range(0, min(128, len(raw)), 4):
            rows = _parse_binary_ohlcv(raw, offset, record_size, symbol, asset_type)
            if len(rows) >= 10:
                frame = pd.DataFrame(rows).drop_duplicates(["date", "symbol"]).sort_values("date")
                if frame["close"].nunique() >= 3:
                    best = frame
                    break
        if best is not None:
            break
    if best is None:
        return None
    if validate_only:
        return best.head(20)
    return best


def _parse_binary_ohlcv(raw: bytes, offset: int, record_size: int, symbol: str, asset_type: str) -> list[dict[str, Any]]:
    import struct
    rows: list[dict[str, Any]] = []
    max_records = (len(raw) - offset) // record_size
    for idx in range(max_records):
        start = offset + idx * record_size
        chunk = raw[start:start + record_size]
        if len(chunk) < 32:
            continue
        ints = []
        for pos in range(0, min(len(chunk) - 4, 64), 4):
            try:
                ints.append((pos, struct.unpack_from("<I", chunk, pos)[0]))
            except Exception:
                continue
        date_candidates = [(pos, val) for pos, val in ints if 19900101 <= val <= 20351231 and _valid_yyyymmdd(val)]
        if not date_candidates:
            continue
        date_pos, date_int = date_candidates[0]
        numeric: list[float] = []
        for pos, val in ints:
            if pos == date_pos:
                continue
            if 100 <= val <= 1000000000:
                numeric.append(float(val))
        prices = [value / 1000 for value in numeric if 0.01 <= value / 1000 <= 200000]
        if len(prices) < 4:
            prices = [value / 100 for value in numeric if 0.01 <= value / 100 <= 200000]
        if len(prices) < 4:
            continue
        open_, high, low, close = _coerce_ohlc(prices[:4])
        volume = next((value for value in numeric[4:] if value >= 0), 0.0)
        rows.append({
            "date": pd.Timestamp(str(date_int)),
            "symbol": symbol,
            "market": "FUTURE" if asset_type == "future" else "INDEX",
            "asset_type": asset_type,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": int(volume),
            "amount": close * int(volume),
            "tradable": True,
            "is_st": False,
            "limit_up": False,
            "limit_down": False,
            "industry": "FUTURE" if asset_type == "future" else "INDEX",
        })
    return rows


def _coerce_ohlc(values: list[float]) -> tuple[float, float, float, float]:
    open_, close, high, low = values[0], values[1], values[2], values[3]
    highest = max(open_, close, high, low)
    lowest = min(open_, close, high, low)
    if high < max(open_, close) or low > min(open_, close):
        high, low = highest, lowest
    return float(open_), float(high), float(low), float(close)


def _valid_yyyymmdd(value: int) -> bool:
    try:
        pd.Timestamp(str(value))
        return True
    except Exception:
        return False


def _filter_dates(frame: pd.DataFrame, start: str | None, end: str | None) -> pd.DataFrame:
    data = frame.copy()
    if data.empty:
        return data
    data["date"] = pd.to_datetime(data["date"])
    if start:
        data = data[data["date"] >= pd.Timestamp(start)]
    if end:
        data = data[data["date"] <= pd.Timestamp(end)]
    return data.reset_index(drop=True)


def describe_prices(
    prices: pd.DataFrame,
    data_source: str,
    symbols: list[str],
    start: str | None,
    end: str | None,
) -> dict[str, Any]:
    if prices.empty:
        return {
            "data_source": data_source,
            "requested_symbols": symbols,
            "start_date": start,
            "end_date": end,
            "row_count": 0,
            "symbol_count": 0,
        }
    dates = pd.to_datetime(prices["date"])
    return {
        "data_source": data_source,
        "requested_symbols": symbols,
        "start_date": start,
        "end_date": end,
        "row_count": int(len(prices)),
        "symbol_count": int(prices["symbol"].nunique()),
        "price_start": dates.min().date().isoformat(),
        "price_end": dates.max().date().isoformat(),
        "dfcf_root": get_source_status().get("root"),
    }


def _fetch_prices(symbol: str, start: str | None, end: str | None) -> pd.DataFrame | None:
    try:
        import akshare as ak
        start_date = (start or "20240101").replace("-", "")
        end_date = (end or "20251231").replace("-", "")
        df = ak.stock_zh_a_hist(
            symbol=symbol, period="daily",
            start_date=start_date, end_date=end_date, adjust="qfq",
        )
        if df is None or df.empty:
            return None
        rename_map = {
            "日期": "date", "开盘": "open", "收盘": "close",
            "最高": "high", "最低": "low", "成交量": "volume",
            "股票代码": "symbol",
        }
        df = df.rename(columns=rename_map)
        if "symbol" not in df.columns:
            df["symbol"] = symbol
        for col in ["date", "open", "high", "low", "close", "volume"]:
            if col not in df.columns:
                return None
        return df[["date", "symbol", "open", "high", "low", "close", "volume"]]
    except Exception:
        return None


def _fetch_local_prices(symbols: list[str], start: str | None, end: str | None) -> pd.DataFrame | None:
    try:
        return get_dfcf_reader().read_prices(symbols=symbols, start=start, end=end)
    except (DfcfLocalDataError, OSError, ValueError):
        return None
    except Exception:
        return None


def _normalize_data_source(data_source: str | None) -> str:
    source = (data_source or DATA_SOURCE_AUTO).strip().lower()
    return source if source in VALID_DATA_SOURCES else DATA_SOURCE_AUTO


def _cache_path(symbol: str, start: str | None, end: str | None) -> Path:
    key = f"{symbol}_{start or 'na'}_{end or 'na'}"
    return _CACHE_DIR / f"price_{key}.parquet"


def _load_cache(symbol: str, start: str | None, end: str | None) -> pd.DataFrame | None:
    path = _cache_path(symbol, start, end)
    if not path.exists():
        return None
    try:
        df = pd.read_parquet(path)
        if df.empty:
            return None
        return df
    except Exception:
        return None


def _save_cache(symbol: str, df: pd.DataFrame, start: str | None, end: str | None) -> None:
    try:
        path = _cache_path(symbol, start, end)
        df.to_parquet(path, index=False)
    except Exception:
        pass
