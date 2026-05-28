from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


REQUIRED_PRICE_COLUMNS = {"date", "symbol", "open", "high", "low", "close", "volume"}


def normalize_prices(frame: pd.DataFrame) -> pd.DataFrame:
    missing = REQUIRED_PRICE_COLUMNS - set(frame.columns)
    if missing:
        raise ValueError(f"Missing required price columns: {sorted(missing)}")
    prices = frame.copy()
    prices["date"] = pd.to_datetime(prices["date"])
    prices["symbol"] = prices["symbol"].astype(str)
    for col in ["open", "high", "low", "close", "volume"]:
        prices[col] = pd.to_numeric(prices[col], errors="coerce")
    prices = prices.dropna(subset=["date", "symbol", "close"])
    defaults = {
        "as_of_date": prices["date"],
        "tradable": True,
        "is_st": False,
        "limit_up": False,
        "limit_down": False,
        "industry": "UNKNOWN",
        "market_cap": np.nan,
    }
    for col, value in defaults.items():
        if col not in prices.columns:
            prices[col] = value
    prices["as_of_date"] = pd.to_datetime(prices["as_of_date"])
    return prices.sort_values(["date", "symbol"]).reset_index(drop=True)


def load_prices(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix.lower() == ".parquet":
        return normalize_prices(pd.read_parquet(path))
    if path.suffix.lower() in {".csv", ".txt"}:
        return normalize_prices(pd.read_csv(path))
    raise ValueError(f"Unsupported price file type: {path.suffix}")


def validate_no_future_data(factors: pd.DataFrame) -> None:
    if {"date", "as_of_date"}.issubset(factors.columns):
        bad = factors[pd.to_datetime(factors["as_of_date"]) > pd.to_datetime(factors["date"])]
        if not bad.empty:
            sample = bad[["date", "as_of_date", "symbol"]].head(3).to_dict("records")
            raise ValueError(f"Future data detected in factor frame: {sample}")


def make_demo_prices(symbol_count: int = 80, periods: int = 520, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=periods)
    industries = ["BANK", "TECH", "CONSUMER", "HEALTH", "INDUSTRIAL"]
    rows: list[dict[str, Any]] = []
    for idx in range(symbol_count):
        symbol = f"{idx + 1:06d}"
        drift = rng.normal(0.0002, 0.0004)
        vol = rng.uniform(0.012, 0.03)
        rets = rng.normal(drift, vol, size=len(dates))
        close = 20 * np.exp(np.cumsum(rets))
        high = close * (1 + rng.uniform(0.0, 0.02, size=len(dates)))
        low = close * (1 - rng.uniform(0.0, 0.02, size=len(dates)))
        open_ = close * (1 + rng.normal(0, 0.004, size=len(dates)))
        volume = rng.integers(300_000, 50_000_000, size=len(dates))
        industry = industries[idx % len(industries)]
        market_cap = float(rng.uniform(3e9, 2e11))
        for date, o, h, l, c, v in zip(dates, open_, high, low, close, volume):
            rows.append(
                {
                    "date": date,
                    "as_of_date": date,
                    "symbol": symbol,
                    "open": o,
                    "high": h,
                    "low": l,
                    "close": c,
                    "volume": v,
                    "tradable": True,
                    "is_st": False,
                    "limit_up": False,
                    "limit_down": False,
                    "industry": industry,
                    "market_cap": market_cap,
                }
            )
    return normalize_prices(pd.DataFrame(rows))


class MXSkillClient:
    """Thin adapter around local MX skill scripts.

    The API key is read from MX_APIKEY at call time and is never persisted.
    """

    def __init__(self, skills_root: str | Path = "tools/mx-skills-src") -> None:
        self.skills_root = Path(skills_root)

    def _load_module(self, skill: str, file_name: str):
        path = self.skills_root / skill / file_name
        if not path.exists():
            raise FileNotFoundError(f"MX skill script not found: {path}")
        spec = importlib.util.spec_from_file_location(f"quant_lab_{skill}", path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot import MX skill script: {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    def require_api_key(self) -> None:
        if not os.getenv("MX_APIKEY"):
            raise RuntimeError("MX_APIKEY is not set. Configure it before using live MX skills.")

    def select_stocks(self, query: str) -> pd.DataFrame:
        self.require_api_key()
        module = self._load_module("mx-xuangu", "mx_xuangu.py")
        result = module.MXSelectStock().search(query)
        rows, _, err = module.MXSelectStock.extract_data(result)
        if err:
            raise RuntimeError(err)
        return pd.DataFrame(rows)

    def query_data(self, query: str) -> dict:
        self.require_api_key()
        module = self._load_module("mx-data", "mx_data.py")
        return module.MXData().query(query)

    def search_news(self, query: str) -> dict:
        self.require_api_key()
        module = self._load_module("mx-search", "mx_search.py")
        return module.MXSearch().search(query)

