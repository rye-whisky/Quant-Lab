from __future__ import annotations

import sqlite3
import struct
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd

from quant_lab.data import normalize_prices


HEADER_SIZE = 48
INDEX_RECORD_SIZE = 516
CODE_BYTES = 24
DAY_RECORD_SIZE = 40
EMPTY_CHUNK = 0xFFFFFFFF
DEFAULT_DFCF_ROOT = Path(r"H:\dfcf\data")
DFCF_ROOT_ENV = "DFCF_DATA_ROOT"
MASTER_SIGNATURE_FILES = [
    "Stock_Former_Name_V2.dat",
    "Stock_JianPin.dat",
    "stock_alias.db",
    "Stock_Alias.dat",
    "Stock_DetailTypeV2.dat",
    "SHANGHAI/DayData_SH_V43.dat",
    "SHENZHEN/DayData_SZ_V43.dat",
]
REFERENCE_DATA_FILES = {
    "fullfinnew_hs_V11.dat": ("沪深基础/财务资料缓存", True),
    "fullfinnew_gss_V10.dat": ("扩展基础/财务资料缓存，不作为K线行情源", True),
    "HkStockMergeTempCodeMd5_servertmp.dat": ("港股合并代码或临时校验缓存", False),
    "ipoinfo.dat": ("新股/IPO信息缓存", True),
    "SanbanIPO.dat": ("新三板IPO或挂牌信息缓存", False),
}


class DfcfLocalDataError(RuntimeError):
    pass


@dataclass(frozen=True)
class DfcfMarketFile:
    market: str
    path: Path
    date_shift: int | None = None


class DfcfDayDataReader:
    """Reader for Eastmoney desktop DayData_*_V43.dat daily cache files.

    The desktop cache is a binary format, not a public CSV export. The fields
    used here are the stable V43 daily OHLCV layout observed in local cache
    files: date, open, close, high, low, volume. Prices appear to be adjusted
    cache values, so they are suitable for return/factor research after local
    validation, but they should not be treated as official exchange raw prices.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self._stock_master_cache: pd.DataFrame | None = None
        self._stock_master_signature: tuple[tuple[str, int | None, int | None], ...] | None = None

    @classmethod
    def from_env(cls) -> "DfcfDayDataReader":
        return cls(os.environ.get(DFCF_ROOT_ENV, str(DEFAULT_DFCF_ROOT)))

    def market_files(self) -> list[DfcfMarketFile]:
        candidates = [
            DfcfMarketFile("SH", self.root / "SHANGHAI" / "DayData_SH_V43.dat"),
            DfcfMarketFile("SZ", self.root / "SHENZHEN" / "DayData_SZ_V43.dat"),
            DfcfMarketFile("BK", self.root / "BANKUAI" / "DayData_BK_V43.dat"),
        ]
        return [item for item in candidates if item.path.exists()]

    def inspect(self) -> list[dict]:
        rows: list[dict] = []
        for market_file in self.market_files():
            meta = _read_header(market_file.path)
            rows.append(
                {
                    "market": market_file.market,
                    "path": str(market_file.path),
                    "file_size": market_file.path.stat().st_size,
                    "code_count": meta["code_count"],
                    "chunk_count": meta["chunk_count"],
                    "records_per_chunk_hint": meta["records_per_chunk_hint"],
                    "chunk_size": meta["chunk_size"],
                    "date_shift": self._infer_date_shift(market_file.path, meta),
                }
            )
        return rows

    def status(self) -> dict:
        self._ensure_stock_master_cache_fresh()
        files = self.inspect()
        latest_update = max((Path(item["path"]).stat().st_mtime for item in files), default=None)
        return {
            "source": "local_dfcf",
            "root": str(self.root),
            "available": any(item["market"] in {"SH", "SZ"} for item in files),
            "markets": files,
            "reference_files": self.reference_files_status(),
            "stock_master_signature": self._signature_as_dicts(self._stock_master_signature or self._current_master_signature()),
            "latest_file_update": pd.Timestamp.fromtimestamp(latest_update).isoformat() if latest_update else None,
        }

    def reference_files_status(self) -> list[dict]:
        rows: list[dict] = []
        for rel in [*MASTER_SIGNATURE_FILES, *REFERENCE_DATA_FILES.keys()]:
            path = self.root / rel
            stat = path.stat() if path.exists() else None
            description, used_for_profile = REFERENCE_DATA_FILES.get(rel, ("股票主数据/搜索缓存依赖文件", True))
            rows.append(
                {
                    "name": Path(rel).name,
                    "path": str(path),
                    "exists": stat is not None,
                    "file_size": stat.st_size if stat else None,
                    "last_modified": pd.Timestamp.fromtimestamp(stat.st_mtime).isoformat() if stat else None,
                    "description": description,
                    "used_for_search": rel in MASTER_SIGNATURE_FILES,
                    "used_for_profile": used_for_profile,
                }
            )
        return rows

    def read_prices(
        self,
        symbols: Iterable[str] | None = None,
        markets: Iterable[str] | None = None,
        start: str | pd.Timestamp | None = None,
        end: str | pd.Timestamp | None = None,
    ) -> pd.DataFrame:
        wanted_symbols = {_normalize_symbol(symbol) for symbol in symbols} if symbols else None
        wanted_markets = {market.upper() for market in markets} if markets else _infer_markets(wanted_symbols)
        frames: list[pd.DataFrame] = []
        for market_file in self.market_files():
            if market_file.market not in wanted_markets:
                continue
            frame = self._read_market_file(market_file, wanted_symbols)
            if not frame.empty:
                frames.append(frame)
        if not frames:
            return normalize_prices(pd.DataFrame(columns=["date", "symbol", "open", "high", "low", "close", "volume"]))
        prices = pd.concat(frames, ignore_index=True)
        prices["date"] = pd.to_datetime(prices["date"])
        if start:
            prices = prices[prices["date"] >= pd.Timestamp(start)]
        if end:
            prices = prices[prices["date"] <= pd.Timestamp(end)]
        return normalize_prices(prices)

    def read_aliases(self) -> pd.DataFrame:
        path = self.root / "stock_alias.db"
        if not path.exists():
            return pd.DataFrame(columns=["market", "symbol", "alias_name", "alias_jp", "update_date", "update_time"])
        con = sqlite3.connect(str(path))
        con.text_factory = bytes
        try:
            cur = con.execute(
                """
                select Market, Code, AliasName, AlialJP, UpdateDate, UpdateTime
                from StockAlias
                """
            )
            aliases = pd.DataFrame(
                [
                    {
                        "market": _decode_text(row[0]),
                        "symbol": _normalize_symbol(_decode_text(row[1])),
                        "alias_name": _decode_text(row[2]),
                        "alias_jp": _decode_text(row[3]).upper(),
                        "update_date": _decode_text(row[4]),
                        "update_time": _decode_text(row[5]),
                    }
                    for row in cur.fetchall()
                ]
            )
        finally:
            con.close()
        if aliases.empty:
            return pd.DataFrame(columns=["market", "symbol", "alias_name", "alias_jp", "update_date", "update_time"])
        aliases["symbol"] = aliases["symbol"].astype(str).str.zfill(6)
        aliases["market"] = aliases["market"].map(_normalize_market_text)
        return aliases

    def search_stocks(self, query: str, limit: int = 20) -> list[dict[str, str]]:
        q = str(query).strip().upper()
        if not q:
            return []
        master = self.read_stock_master()
        if not master.empty:
            mask = (
                master["symbol"].astype(str).str.contains(q, na=False)
                | master["name"].astype(str).str.upper().str.contains(q, na=False)
                | master["pinyin"].astype(str).str.upper().str.contains(q, na=False)
            )
            matched = master[mask].copy()
            if not matched.empty:
                matched["_score"] = matched.apply(lambda row: _search_score(row, q), axis=1)
                matched = matched.sort_values(["_score", "symbol"], ascending=[False, True]).head(limit)
                return [_stock_record(row) for row in matched.itertuples(index=False)]
        results = []
        seen: set[str] = set()
        for item in self.list_symbols():
            if len(results) >= limit:
                break
            if item["symbol"] in seen:
                continue
            if q in item["symbol"]:
                results.append(
                    {
                        "symbol": item["symbol"],
                        "name": item["symbol"],
                        "pinyin": "",
                        "industry": "",
                        "market": item["market"],
                        "display_name": f"{item['symbol']} · {item['market']}",
                        "source": "local_dfcf",
                    }
                )
        return results

    def read_stock_master(self) -> pd.DataFrame:
        self._ensure_stock_master_cache_fresh()
        if self._stock_master_cache is not None:
            return self._stock_master_cache.copy()
        signature = self._current_master_signature()
        frames = [
            self._read_former_name_master(),
            self._read_alias_master(),
        ]
        master = pd.concat([frame for frame in frames if not frame.empty], ignore_index=True) if any(not f.empty for f in frames) else pd.DataFrame()
        pinyin = self._read_jianpin_master()
        if not master.empty:
            master = _dedupe_stock_master(master)
        if not pinyin.empty:
            if master.empty:
                master = pinyin
            else:
                master = master.merge(
                    pinyin[["market", "symbol", "pinyin"]],
                    on=["market", "symbol"],
                    how="outer",
                    suffixes=("", "_jp"),
                )
                master["pinyin"] = master["pinyin"].replace("", pd.NA).combine_first(master["pinyin_jp"]).fillna("")
                master = master.drop(columns=["pinyin_jp"])
                master["name"] = master["name"].fillna("")
                master["source"] = master["source"].fillna("Stock_JianPin.dat")
                master["is_current_name"] = master["is_current_name"].fillna(False)
        symbols = pd.DataFrame(self.list_symbols())
        if not symbols.empty:
            if master.empty:
                master = symbols.assign(name="", pinyin="", source="DayData", is_current_name=False)
            else:
                master = master.merge(symbols.assign(in_daydata=True), on=["market", "symbol"], how="outer")
                master["name"] = master["name"].fillna("")
                master["pinyin"] = master["pinyin"].fillna("")
                master["source"] = master["source"].fillna("DayData")
                master["is_current_name"] = master["is_current_name"].fillna(False)
                master = master[master["in_daydata"].fillna(False) | master["name"].ne("")]
                master = master.drop(columns=["in_daydata"])
        if master.empty:
            master = pd.DataFrame(columns=["market", "symbol", "name", "pinyin", "source", "is_current_name"])
        master["symbol"] = master["symbol"].map(_normalize_symbol)
        master["market"] = master["market"].fillna(master["symbol"].map(lambda s: _infer_market(s) or "")).map(_normalize_market_text)
        master["name"] = master["name"].fillna("").astype(str)
        master["pinyin"] = master["pinyin"].fillna("").astype(str).str.upper()
        master["source"] = master["source"].fillna("local_dfcf")
        master["is_current_name"] = master["is_current_name"].fillna(False).astype(bool)
        master = _dedupe_stock_master(master)
        master["display_name"] = master.apply(
            lambda row: f"{row['name'] or row['symbol']} {row['symbol']} · {row['market']}" + (f" · {row['pinyin']}" if row["pinyin"] else ""),
            axis=1,
        )
        self._stock_master_cache = master.reset_index(drop=True)
        self._stock_master_signature = signature
        return self._stock_master_cache.copy()

    def get_stock_profile(self, symbol: str) -> dict[str, str]:
        target = _normalize_symbol(symbol)
        master = self.read_stock_master()
        if not master.empty:
            rows = master[master["symbol"] == target].copy()
            if not rows.empty:
                rows["_score"] = rows["market"].map(lambda market: 2 if market == (_infer_market(target) or "") else 1)
                row = rows.sort_values("_score", ascending=False).iloc[0]
                return _stock_record(row)
        market = _infer_market(target) or ""
        return {
            "symbol": target,
            "name": target,
            "pinyin": "",
            "industry": "",
            "market": market,
            "display_name": f"{target} · {market}" if market else target,
            "source": "DayData",
        }

    def _ensure_stock_master_cache_fresh(self) -> None:
        signature = self._current_master_signature()
        if self._stock_master_signature is not None and signature != self._stock_master_signature:
            self._stock_master_cache = None
        self._stock_master_signature = signature

    def _current_master_signature(self) -> tuple[tuple[str, int | None, int | None], ...]:
        rows: list[tuple[str, int | None, int | None]] = []
        for rel in MASTER_SIGNATURE_FILES:
            path = self.root / rel
            if not path.exists():
                rows.append((rel, None, None))
                continue
            stat = path.stat()
            rows.append((rel, int(stat.st_mtime_ns), int(stat.st_size)))
        return tuple(rows)

    @staticmethod
    def _signature_as_dicts(signature: tuple[tuple[str, int | None, int | None], ...]) -> list[dict]:
        return [{"file": file, "mtime_ns": mtime, "file_size": size} for file, mtime, size in signature]

    def _read_former_name_master(self) -> pd.DataFrame:
        path = self.root / "Stock_Former_Name_V2.dat"
        if not path.exists():
            return pd.DataFrame(columns=["market", "symbol", "name", "pinyin", "source", "is_current_name"])
        text = path.read_bytes().decode("gb18030", errors="ignore")
        rows: list[dict] = []
        pattern = re.compile(r"(?P<market>[01]):(?P<symbol>\d{6})-(?P<body>.*?)(?:\r?\n|$)")
        for match in pattern.finditer(text):
            parts = [item for item in match.group("body").split(";") if item.strip()]
            if not parts:
                continue
            latest = parts[-1].split(",")
            if len(latest) < 3:
                continue
            rows.append(
                {
                    "market": _normalize_market_text(match.group("market")),
                    "symbol": _normalize_symbol(match.group("symbol")),
                    "pinyin": latest[1].strip().upper(),
                    "name": latest[2].strip(),
                    "source": "Stock_Former_Name_V2.dat",
                    "is_current_name": latest[-2].strip() == "0" if len(latest) >= 5 else True,
                }
            )
        return pd.DataFrame(rows)

    def _read_jianpin_master(self) -> pd.DataFrame:
        path = self.root / "Stock_JianPin.dat"
        if not path.exists():
            return pd.DataFrame(columns=["market", "symbol", "name", "pinyin", "source", "is_current_name"])
        rows: list[dict] = []
        for line in path.read_bytes().decode("gb18030", errors="ignore").splitlines():
            parts = line.strip().split(",")
            if len(parts) < 3 or not parts[1].isdigit() or len(parts[1]) != 6:
                continue
            rows.append(
                {
                    "market": _normalize_market_text(parts[0]),
                    "symbol": _normalize_symbol(parts[1]),
                    "name": "",
                    "pinyin": parts[2].strip().upper(),
                    "source": "Stock_JianPin.dat",
                    "is_current_name": False,
                }
            )
        return _dedupe_stock_master(pd.DataFrame(rows)) if rows else pd.DataFrame(columns=["market", "symbol", "name", "pinyin", "source", "is_current_name"])

    def _read_alias_master(self) -> pd.DataFrame:
        aliases = self.read_aliases()
        if aliases.empty:
            return pd.DataFrame(columns=["market", "symbol", "name", "pinyin", "source", "is_current_name"])
        return aliases.rename(columns={"alias_name": "name", "alias_jp": "pinyin"}).assign(
            source="stock_alias.db",
            is_current_name=True,
        )[["market", "symbol", "name", "pinyin", "source", "is_current_name"]]

    def list_symbols(self) -> list[dict[str, str]]:
        rows: list[dict[str, str]] = []
        for market_file in self.market_files():
            meta = _read_header(market_file.path)
            with market_file.path.open("rb") as fh:
                fh.seek(HEADER_SIZE)
                for _ in range(meta["code_count"]):
                    entry = fh.read(INDEX_RECORD_SIZE)
                    symbol = _decode_symbol(entry[:CODE_BYTES])
                    if symbol:
                        rows.append({"market": market_file.market, "symbol": _normalize_symbol(symbol)})
        return rows

    def overview(self, sample_symbols: Iterable[str] | None = None) -> dict:
        files = self.inspect()
        symbols = list(sample_symbols or ["600000", "000001"])
        latest_dates: list[pd.Timestamp] = []
        row_count = 0
        symbol_count = 0
        try:
            prices = self.read_prices(symbols=symbols)
            if not prices.empty:
                row_count = len(prices)
                symbol_count = int(prices["symbol"].nunique())
                latest_dates = list(pd.to_datetime(prices["date"]).dropna())
        except Exception:
            latest_dates = []
        return {
            "root": str(self.root),
            "available": any(item["market"] in {"SH", "SZ"} for item in files),
            "market_count": len(files),
            "code_count": sum(int(item.get("code_count", 0)) for item in files if item.get("market") in {"SH", "SZ"}),
            "files": files,
            "sample_symbols": symbols,
            "sample_rows": row_count,
            "sample_symbol_count": symbol_count,
            "latest_trade_date": max(latest_dates).date().isoformat() if latest_dates else None,
        }

    def _read_market_file(self, market_file: DfcfMarketFile, wanted_symbols: set[str] | None) -> pd.DataFrame:
        meta = _read_header(market_file.path)
        date_shift = market_file.date_shift
        if date_shift is None:
            date_shift = self._infer_date_shift(market_file.path, meta)
        data_start = HEADER_SIZE + meta["code_count"] * INDEX_RECORD_SIZE
        rows: list[dict] = []
        entries: list[tuple[str, list[int]]] = []
        with market_file.path.open("rb") as fh:
            fh.seek(HEADER_SIZE)
            for _ in range(meta["code_count"]):
                entry = fh.read(INDEX_RECORD_SIZE)
                symbol = _decode_symbol(entry[:CODE_BYTES])
                if not symbol or (wanted_symbols is not None and symbol not in wanted_symbols):
                    continue
                entries.append((symbol, _entry_chunks(entry)))
            for symbol, chunks in entries:
                rows.extend(_read_symbol_rows(fh, data_start, meta["chunk_size"], date_shift, market_file.market, symbol, chunks))
        if not rows:
            return pd.DataFrame(columns=["date", "symbol", "open", "high", "low", "close", "volume"])
        frame = pd.DataFrame(rows)
        frame = (
            frame.sort_values(["symbol", "date", "_chunk_order", "_record_order"])
            .drop_duplicates(["symbol", "date"], keep="last")
            .drop(columns=["_chunk_order", "_record_order"])
            .reset_index(drop=True)
        )
        return frame

    def _infer_date_shift(self, path: Path, meta: dict) -> int:
        samples = _sample_chunks(path, meta, max_entries=20)
        if not samples:
            return 36 if "SH" in path.name.upper() else 8
        data_start = HEADER_SIZE + meta["code_count"] * INDEX_RECORD_SIZE
        best_shift = 0
        best_count = -1
        with path.open("rb") as fh:
            for shift in range(DAY_RECORD_SIZE):
                count = 0
                for chunk in samples[:30]:
                    offset = data_start + chunk * meta["chunk_size"] + shift
                    if offset < 0 or offset >= path.stat().st_size:
                        continue
                    fh.seek(offset)
                    for _ in range(meta["chunk_size"] // DAY_RECORD_SIZE):
                        record = fh.read(DAY_RECORD_SIZE)
                        if len(record) < 4:
                            break
                        if _valid_date_int(_u32(record, 0)):
                            count += 1
                if count > best_count:
                    best_count = count
                    best_shift = shift
        return best_shift


def _read_header(path: Path) -> dict:
    with path.open("rb") as fh:
        header = fh.read(HEADER_SIZE)
    if len(header) < HEADER_SIZE:
        raise DfcfLocalDataError(f"Invalid DayData file header: {path}")
    values = struct.unpack("<12I", header)
    return {
        "version": values[0],
        "code_count": values[2],
        "chunk_count": values[3],
        "records_per_chunk_hint": values[4],
        "chunk_size": values[5],
    }


def _decode_symbol(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode("ascii", errors="ignore").strip()


def _decode_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        raw = value.split(b"\0", 1)[0]
        for encoding in ("utf-8", "gb18030", "gbk"):
            try:
                return raw.decode(encoding).strip()
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace").strip()
    return str(value).strip()


def _normalize_symbol(symbol) -> str:
    text = str(symbol).strip()
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits[-6:].zfill(6) if digits else text.zfill(6)


def _infer_market(symbol: str) -> str | None:
    symbol = _normalize_symbol(symbol)
    if symbol.startswith("6"):
        return "SH"
    if symbol.startswith(("0", "3")):
        return "SZ"
    return None


def _infer_markets(symbols: set[str] | None) -> set[str]:
    if not symbols:
        return {"SH", "SZ"}
    markets = {_infer_market(symbol) for symbol in symbols}
    resolved = {market for market in markets if market}
    return resolved or {"SH", "SZ"}


def _normalize_market_text(value: str) -> str:
    text = str(value).strip().upper()
    if text in {"1", "SH", "SHANGHAI"}:
        return "SH"
    if text in {"0", "SZ", "SHENZHEN"}:
        return "SZ"
    return text


def _stock_record(row) -> dict[str, str]:
    symbol = _row_value(row, "symbol", "")
    name = _row_value(row, "name", "") or symbol
    market = _row_value(row, "market", "")
    pinyin = _row_value(row, "pinyin", "")
    display_name = _row_value(row, "display_name", "") or f"{name} {symbol} · {market}" + (f" · {pinyin}" if pinyin else "")
    return {
        "symbol": symbol,
        "name": name,
        "pinyin": pinyin,
        "industry": _row_value(row, "industry", ""),
        "market": market,
        "display_name": display_name,
        "source": _row_value(row, "source", "local_dfcf"),
    }


def _row_value(row, key: str, default=""):
    if isinstance(row, pd.Series):
        return row.get(key, default)
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


def _search_score(row, query: str) -> int:
    symbol = str(row["symbol"]).upper()
    name = str(row["name"]).upper()
    pinyin = str(row["pinyin"]).upper()
    market = str(row["market"]).upper()
    source = str(row.get("source", "")).upper()
    inferred_market = _infer_market(query) if query.isdigit() else None
    score = 0
    if symbol == query:
        score += 100
    elif symbol.startswith(query):
        score += 80
    elif query in symbol:
        score += 60
    if name == query:
        score += 90
    elif name.startswith(query):
        score += 70
    elif query in name:
        score += 55
    if pinyin == query:
        score += 85
    elif pinyin.startswith(query):
        score += 65
    elif query in pinyin:
        score += 50
    if market in {"SH", "SZ"}:
        score += 10
    if inferred_market and market == inferred_market:
        score += 35
    if "STOCK_FORMER_NAME" in source:
        score += 15
    if bool(row.get("is_current_name", False)):
        score += 5
    return score


def _dedupe_stock_master(master: pd.DataFrame) -> pd.DataFrame:
    if master.empty:
        return master
    data = master.copy()
    for column in ["market", "symbol", "name", "pinyin", "source"]:
        if column not in data.columns:
            data[column] = ""
    if "is_current_name" not in data.columns:
        data["is_current_name"] = False
    data["symbol"] = data["symbol"].map(_normalize_symbol)
    data["market"] = data["market"].map(_normalize_market_text)
    data["pinyin"] = data["pinyin"].fillna("").astype(str).str.upper()
    data["name"] = data["name"].fillna("").astype(str)
    data["_market_score"] = data.apply(
        lambda row: 2 if row["market"] == (_infer_market(row["symbol"]) or "") else (1 if row["market"] in {"SH", "SZ"} else 0),
        axis=1,
    )
    data["_name_score"] = data["name"].astype(str).str.len()
    data["_current_score"] = data["is_current_name"].astype(bool).astype(int)
    data = data.sort_values(
        ["symbol", "market", "_market_score", "_current_score", "_name_score"],
        ascending=[True, True, False, False, False],
    )
    data = data.drop_duplicates(["market", "symbol"], keep="first")
    return data.drop(columns=["_market_score", "_name_score", "_current_score"])


def _entry_chunks(entry: bytes) -> list[int]:
    values = struct.unpack("<" + "I" * ((INDEX_RECORD_SIZE - CODE_BYTES) // 4), entry[CODE_BYTES:])
    chunks: list[int] = []
    for value in values[2:]:
        if value == EMPTY_CHUNK or value == 0:
            continue
        chunks.append(value)
    return chunks


def _read_symbol_rows(
    fh,
    data_start: int,
    chunk_size: int,
    date_shift: int,
    market: str,
    symbol: str,
    chunks: list[int],
) -> list[dict]:
    rows: list[dict] = []
    records_per_chunk = chunk_size // DAY_RECORD_SIZE
    for chunk_order, chunk in enumerate(chunks):
        offset = data_start + chunk * chunk_size + date_shift
        try:
            fh.seek(offset)
        except OSError:
            continue
        for record_order in range(records_per_chunk):
            record = fh.read(DAY_RECORD_SIZE)
            if len(record) < DAY_RECORD_SIZE:
                break
            date_int = _u32(record, 0)
            if not _valid_date_int(date_int):
                continue
            open_, close, high, low = struct.unpack("<4f", record[8:24])
            volume = _u32(record, 24)
            if min(open_, close, high, low) <= 0:
                continue
            rows.append(
                {
                    "date": pd.Timestamp(str(date_int)),
                    "as_of_date": pd.Timestamp(str(date_int)),
                    "symbol": symbol,
                    "market": market,
                    "open": float(open_),
                    "high": float(high),
                    "low": float(low),
                    "close": float(close),
                    "volume": int(volume),
                    "tradable": volume > 0,
                    "is_st": False,
                    "limit_up": False,
                    "limit_down": False,
                    "industry": "UNKNOWN",
                    "_chunk_order": chunk_order,
                    "_record_order": record_order,
                }
            )
    return rows


def _sample_chunks(path: Path, meta: dict, max_entries: int) -> list[int]:
    chunks: list[int] = []
    with path.open("rb") as fh:
        fh.seek(HEADER_SIZE)
        for _ in range(min(max_entries, meta["code_count"])):
            entry = fh.read(INDEX_RECORD_SIZE)
            chunks.extend(_entry_chunks(entry)[:3])
    return chunks


def _u32(record: bytes, offset: int) -> int:
    return struct.unpack("<I", record[offset : offset + 4])[0]


def _valid_date_int(value: int) -> bool:
    if not 19900101 <= value <= 20301231:
        return False
    text = str(value)
    try:
        pd.Timestamp(text)
    except ValueError:
        return False
    return True
