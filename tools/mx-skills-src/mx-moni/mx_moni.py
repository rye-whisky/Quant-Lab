#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mx_moni.py - MX mock portfolio management skill."""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import requests

MX_APIKEY = os.environ.get("MX_APIKEY", "")
MX_API_URL = os.environ.get("MX_API_URL", "https://mkapi2.dfcfs.com/finskillshub")


def default_output_dir() -> Path:
    env_dir = os.getenv("MX_OUTPUT_DIR")
    if env_dir:
        return Path(env_dir).expanduser()
    if os.getenv("OPENCLAW_HOME") or (Path.home() / ".openclaw").exists():
        return Path.home() / ".openclaw" / "workspace" / "mx_data" / "output"
    if os.getenv("CLAUDE_CODE") or (Path.home() / ".claude").exists():
        return Path.home() / ".claude" / "workspace" / "mx_data" / "output"
    return Path.cwd() / "output" / "mx_data"


OUTPUT_DIR = default_output_dir()
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def api_request(endpoint: str, payload: dict) -> dict | None:
    url = f"{MX_API_URL}{endpoint}"
    try:
        response = requests.post(
            url,
            headers={
                "apikey": MX_APIKEY,
                "Content-Type": "application/json; charset=UTF-8",
            },
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        print(f"[ERROR] API request failed: {exc}")
        return None


def parse_intent(query_text: str) -> str | None:
    q = query_text.lower()
    if any(k in q for k in ["持仓", "positions"]):
        return "positions"
    if any(k in q for k in ["资金", "balance"]):
        return "balance"
    if any(k in q for k in ["委托", "orders", "成交"]):
        return "orders"
    if any(k in q for k in ["撤单", "cancel"]):
        return "cancel"
    if any(k in q for k in ["买入", "buy"]):
        return "buy"
    if any(k in q for k in ["卖出", "sell", "清仓"]):
        return "sell"
    if any(k in q for k in ["发帖", "总结", "post"]):
        return "new_post"
    return None


def extract_trade_info(query_text: str) -> dict:
    code_matches = re.findall(r"([0369]\d{5})", query_text)
    stock_code = code_matches[0] if code_matches else None

    qty_matches = re.findall(r"(\d+)\s*(股|手)?", query_text)
    quantity = None
    if qty_matches:
        quantity = int(qty_matches[-1][0])
        if qty_matches[-1][1] == "手":
            quantity *= 100

    price_matches = re.findall(r"(\d+\.?\d*)", query_text)
    price = None
    if price_matches:
        for p in reversed(price_matches):
            if len(p.split(".")[0]) != 6:
                price = float(p)
                break

    use_market = any(k in query_text.lower() for k in ["市价", "market"])
    order_id_matches = re.findall(r"(\d{16,})", query_text)
    order_id = order_id_matches[0] if order_id_matches else None
    is_cancel_all = any(k in query_text for k in ["一键", "所有", "全部"])

    return {
        "stock_code": stock_code,
        "quantity": quantity,
        "price": price,
        "use_market": use_market,
        "order_id": order_id,
        "is_cancel_all": is_cancel_all,
    }


def save_result(query_text: str, result: dict) -> tuple[Path, Path]:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_query = re.sub(r"[^\w\u4e00-\u9fa5]+", "_", query_text)[:30] or "query"
    json_path = OUTPUT_DIR / f"mx_moni_{safe_query}_{ts}.json"
    txt_path = OUTPUT_DIR / f"mx_moni_{safe_query}_{ts}.txt"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    txt_path.write_text(format_result(result), encoding="utf-8")
    return json_path, txt_path


def format_result(result: dict) -> str:
    code = result.get("code")
    message = result.get("message", "")
    return f"code={code}\nmessage={message}\n\n{json.dumps(result.get('data'), ensure_ascii=False, indent=2)}"


def main() -> None:
    parser = argparse.ArgumentParser(description="mx-moni mock portfolio skill")
    parser.add_argument("query", nargs="*", help="Natural language instruction")
    args = parser.parse_args()

    if not MX_APIKEY:
        print("[ERROR] MX_APIKEY is not configured")
        sys.exit(1)

    query_text = " ".join(args.query).strip()
    if not query_text:
        print("Usage: python mx_moni.py \"我的持仓\" | \"买入 600519 1700 100\"")
        sys.exit(1)

    intent = parse_intent(query_text)
    if not intent:
        print("[ERROR] Unsupported intent")
        sys.exit(1)

    result = None
    if intent == "positions":
        result = api_request("/api/claw/mockTrading/positions", {"moneyUnit": 1})
    elif intent == "balance":
        result = api_request("/api/claw/mockTrading/balance", {"moneyUnit": 1})
    elif intent == "orders":
        result = api_request("/api/claw/mockTrading/orders", {"fltOrderDrt": 0, "fltOrderStatus": 0})
    elif intent == "new_post":
        print("请输入发帖内容:", end=" ", flush=True)
        text = sys.stdin.readline().strip()
        if not text:
            print("[ERROR] Empty post content")
            sys.exit(1)
        result = api_request("/api/claw/mockTrading/newPost", {"text": text})
    elif intent in ["buy", "sell"]:
        info = extract_trade_info(query_text)
        if not info["stock_code"] or not info["quantity"]:
            print("[ERROR] Missing stock code or quantity")
            sys.exit(1)
        payload = {
            "type": intent,
            "stockCode": info["stock_code"],
            "quantity": info["quantity"],
            "useMarketPrice": info["use_market"],
        }
        if not info["use_market"] and info["price"] is not None:
            decimal = 2 if info["stock_code"][0] in ["6", "9"] else 3
            payload["price"] = int(round(info["price"] * (10**decimal)))
        result = api_request("/api/claw/mockTrading/trade", payload)
    elif intent == "cancel":
        info = extract_trade_info(query_text)
        if info["is_cancel_all"] or not info["order_id"]:
            payload = {"type": "all"}
        else:
            payload = {"type": "order", "orderId": info["order_id"], "stockCode": info["stock_code"]}
        result = api_request("/api/claw/mockTrading/cancel", payload)

    if result is None:
        print("[ERROR] Request failed")
        sys.exit(1)

    print(format_result(result))
    json_path, txt_path = save_result(query_text, result)
    print(f"\nSaved:\n  JSON: {json_path}\n  TXT : {txt_path}")


if __name__ == "__main__":
    main()
