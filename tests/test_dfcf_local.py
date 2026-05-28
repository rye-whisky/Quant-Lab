import struct
import sqlite3
from pathlib import Path

from quant_lab.dfcf_local import DfcfDayDataReader


def test_read_synthetic_dfcf_daydata(tmp_path: Path):
    root = tmp_path / "dfcf"
    market_dir = root / "SHANGHAI"
    market_dir.mkdir(parents=True)
    path = market_dir / "DayData_SH_V43.dat"

    header = struct.pack("<12I", 1, 3, 1, 2, 400, 20000, 0, 0, 0, 0, 0, 0)
    entry_values = [2, 0, 1] + [0xFFFFFFFF] * 120
    entry = b"600001".ljust(24, b"\0") + struct.pack("<123I", *entry_values)
    payload = bytearray(header + entry)
    data_start = 48 + 516
    chunk_offset = data_start + 20000 + 36
    payload.extend(b"\xff" * (chunk_offset - len(payload)))
    payload.extend(_record(20240102, 10.0, 10.5, 10.8, 9.8, 1000))
    payload.extend(_record(20240103, 10.5, 11.0, 11.2, 10.4, 1200))
    path.write_bytes(payload)

    prices = DfcfDayDataReader(root).read_prices(symbols=["600001"], markets=["SH"])

    assert list(prices["symbol"]) == ["600001", "600001"]
    assert list(prices["date"].dt.strftime("%Y-%m-%d")) == ["2024-01-02", "2024-01-03"]
    assert list(prices["close"]) == [10.5, 11.0]
    assert list(prices["volume"]) == [1000, 1200]


def test_dfcf_status_and_market_inference(tmp_path: Path):
    root = tmp_path / "dfcf"
    market_dir = root / "SHENZHEN"
    market_dir.mkdir(parents=True)
    path = market_dir / "DayData_SZ_V43.dat"
    header = struct.pack("<12I", 1, 3, 1, 2, 400, 20000, 0, 0, 0, 0, 0, 0)
    entry_values = [2, 0, 1] + [0xFFFFFFFF] * 120
    entry = b"000001".ljust(24, b"\0") + struct.pack("<123I", *entry_values)
    payload = bytearray(header + entry)
    chunk_offset = 48 + 516 + 20000 + 8
    payload.extend(b"\xff" * (chunk_offset - len(payload)))
    payload.extend(_record(20240102, 10.0, 10.5, 10.8, 9.8, 1000))
    path.write_bytes(payload)

    reader = DfcfDayDataReader(root)
    status = reader.status()
    prices = reader.read_prices(symbols=["000001"])

    assert status["available"] is True
    assert status["markets"][0]["market"] == "SZ"
    assert len(prices) == 1
    assert prices.iloc[0]["market"] == "SZ"
    assert reader.search_stocks("000001")[0]["symbol"] == "000001"


def test_read_aliases_decodes_gbk_bytes_and_searches(tmp_path: Path):
    root = tmp_path / "dfcf"
    root.mkdir()
    db = root / "stock_alias.db"
    con = sqlite3.connect(str(db))
    try:
        con.execute(
            "create table StockAlias (Market blob, Code blob, AliasName blob, AlialJP blob, UpdateDate blob, UpdateTime blob)"
        )
        con.execute(
            "insert into StockAlias values (?, ?, ?, ?, ?, ?)",
            (
                b"SH",
                b"600000",
                "浦发银行".encode("gbk"),
                b"PFYH",
                b"20260525",
                b"143000",
            ),
        )
        con.commit()
    finally:
        con.close()

    reader = DfcfDayDataReader(root)
    aliases = reader.read_aliases()
    results = reader.search_stocks("PF")

    assert aliases.iloc[0]["alias_name"] == "浦发银行"
    assert results[0]["symbol"] == "600000"
    assert results[0]["name"] == "浦发银行"


def test_read_prices_empty_for_missing_files(tmp_path: Path):
    prices = DfcfDayDataReader(tmp_path).read_prices(symbols=["600000"])
    assert prices.empty


def test_stock_master_parses_former_name_and_jianpin(tmp_path: Path):
    root = tmp_path / "dfcf"
    root.mkdir()
    (root / "Stock_Former_Name_V2.dat").write_bytes(
        (
            "1:600000-20060512,GPF,G浦发,1,1;19991110,PFYH,浦发银行,0,2;\r\n"
            "0:000001-20120802,PAYH,平安银行,0,3;\r\n"
        ).encode("gb18030")
    )
    (root / "Stock_JianPin.dat").write_bytes(
        "1,600000,PFYH,20190419,20231109,164230,69238,\n0,000001,PAYH,20190419,20231109,162932,68276,\n".encode("gb18030")
    )

    reader = DfcfDayDataReader(root)
    master = reader.read_stock_master()
    pf = reader.search_stocks("浦发")[0]
    py = reader.search_stocks("PFYH")[0]
    pa = reader.get_stock_profile("000001")

    assert master[master["symbol"] == "600000"].iloc[0]["name"] == "浦发银行"
    assert pf["symbol"] == "600000"
    assert pf["name"] == "浦发银行"
    assert py["name"] == "浦发银行"
    assert pa["name"] == "平安银行"
    assert pa["market"] == "SZ"


def _record(date: int, open_: float, close: float, high: float, low: float, volume: int) -> bytes:
    return struct.pack("<II4fI12x", date, 0, open_, close, high, low, volume)
