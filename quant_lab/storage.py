from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

import pandas as pd


class QuantStore:
    """Parquet-first research store with optional DuckDB querying."""

    def __init__(self, root: str | Path = "data/quant_lab") -> None:
        self.root = Path(root)
        self.tables_dir = self.root / "tables"
        self.artifacts_dir = self.root / "artifacts"
        self.audit_path = self.root / "audit.jsonl"
        self.tables_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    def table_path(self, name: str) -> Path:
        return self.tables_dir / f"{name}.parquet"

    def write_table(self, name: str, frame: pd.DataFrame, append: bool = False, dedupe_keys: Iterable[str] = ()) -> Path:
        path = self.table_path(name)
        data = frame.copy()
        if append and path.exists():
            existing = pd.read_parquet(path)
            data = pd.concat([existing, data], ignore_index=True)
        keys = list(dedupe_keys)
        if keys:
            data = data.drop_duplicates(subset=keys, keep="last")
        data.to_parquet(path, index=False)
        return path

    def read_table(self, name: str) -> pd.DataFrame:
        path = self.table_path(name)
        if not path.exists():
            return pd.DataFrame()
        return pd.read_parquet(path)

    def query(self, sql: str) -> pd.DataFrame:
        try:
            import duckdb  # type: ignore
        except ImportError as exc:
            raise RuntimeError("DuckDB is not installed. Install with: pip install .[duckdb]") from exc
        con = duckdb.connect()
        for path in self.tables_dir.glob("*.parquet"):
            con.execute(f"CREATE OR REPLACE VIEW {path.stem} AS SELECT * FROM read_parquet('{path.as_posix()}')")
        return con.execute(sql).df()

    def write_json(self, name: str, payload: dict) -> Path:
        path = self.artifacts_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def read_json(self, name: str) -> dict:
        path = self.artifacts_dir / name
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8-sig"))

    def audit(self, event_type: str, payload: dict) -> None:
        event = {
            "ts": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "event_type": event_type,
            "payload": payload,
        }
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
