#!/usr/bin/env python3
"""
濡欐兂鑷€夌鐞唖kill (mx_zixuan)
鏀寔鏌ヨ銆佹坊鍔犮€佸垹闄や笢鏂硅储瀵岃嚜閫夎偂
缁熶竴杈撳嚭鍒?/root/.openclaw/workspace/mx_data/output/
"""

import os
import sys
import csv
import json
import requests
import argparse
from pathlib import Path
from typing import Dict, List, Any

def default_output_dir() -> Path:
    """Cross-platform default output directory for OpenClaw/Claude/Codex."""
    env_dir = os.getenv("MX_OUTPUT_DIR")
    if env_dir:
        return Path(env_dir).expanduser()
    if os.getenv("OPENCLAW_HOME") or (Path.home() / ".openclaw").exists():
        return Path.home() / ".openclaw" / "workspace" / "mx_data" / "output"
    if os.getenv("CLAUDE_CODE") or (Path.home() / ".claude").exists():
        return Path.home() / ".claude" / "workspace" / "mx_data" / "output"
    return Path.cwd() / "output" / "mx_data"

# 鎺ュ彛閰嶇疆
QUERY_URL = "https://mkapi2.dfcfs.com/finskillshub/api/claw/self-select/get"
MANAGE_URL = "https://mkapi2.dfcfs.com/finskillshub/api/claw/self-select/manage"

def safe_filename(s: str, max_len: int = 80) -> str:
    """Convert query to safe filename - same as other mx_* skills"""
    s = s.replace(" ", "_").replace("/", "_").replace("\\", "_").replace(":", "_")
    s = s.replace("*", "_").replace("?", "_").replace('"', "_").replace("<", "_").replace(">", "_")
    s = s.replace("|", "_")[:max_len]
    return s or "query"

def get_apikey() -> str:
    """浠庣幆澧冨彉閲忚幏鍙朼pikey"""
    apikey = os.environ.get("MX_APIKEY", "")
    if not apikey:
        # 灏濊瘯浠?env鏂囦欢璇诲彇
        env_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
        if os.path.exists(env_file):
            try:
                with open(env_file, "r") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            key, value = line.split("=", 1)
                            if key.strip() == "MX_APIKEY":
                                apikey = value.strip()
                                break
            except Exception as e:
                print(f"鈿狅笍  璇诲彇.env鏂囦欢澶辫触: {e}", file=sys.stderr)
    
    if not apikey:
        print("MX_APIKEY not found. Please set environment variable MX_APIKEY.", file=sys.stderr)
        print("   export MX_APIKEY=your_apikey", file=sys.stderr)
        sys.exit(1)
    
    return apikey

def query_self_select(apikey: str) -> Dict:
    """鏌ヨ鑷€夎偂鍒楄〃"""
    headers = {
        "Content-Type": "application/json",
        "apikey": apikey
    }
    
    try:
        response = requests.post(QUERY_URL, headers=headers, json={}, timeout=30)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"鉂?鏌ヨ鑷€夎偂澶辫触: {e}", file=sys.stderr)
        sys.exit(1)

def manage_self_select(apikey: str, query: str) -> Dict:
    """娣诲姞鎴栧垹闄よ嚜閫夎偂"""
    headers = {
        "Content-Type": "application/json",
        "apikey": apikey
    }
    
    data = {
        "query": query
    }
    
    try:
        response = requests.post(MANAGE_URL, headers=headers, json=data, timeout=30)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"鉂?鎿嶄綔鑷€夎偂澶辫触: {e}", file=sys.stderr)
        sys.exit(1)

def format_query_result(result: Dict, output_dir: Path):
    """鏍煎紡鍖栨煡璇㈢粨鏋滆緭鍑?+ 淇濆瓨 CSV"""
    if result.get("status") != 0 and result.get("code") != 0:
        print(f"鉂?鏌ヨ澶辫触: {result.get('message', '鏈煡閿欒')}", file=sys.stderr)
        return
    
    data = result.get("data", {})
    all_results = data.get("allResults", {})
    result_data = all_results.get("result", {})
    columns = result_data.get("columns", [])
    data_list = result_data.get("dataList", [])
    
    if not data_list:
        print("鈩癸笍  鑷€夎偂鍒楄〃涓虹┖锛岃鍒颁笢鏂硅储瀵孉pp鏌ヨ")
        return
    
    # 鎻愬彇闇€瑕佹樉绀虹殑瀛楁
    display_fields = [
        ("SECURITY_CODE", "鑲＄エ浠ｇ爜", 8),
        ("SECURITY_SHORT_NAME", "鑲＄エ鍚嶇О", 8),
        ("NEWEST_PRICE", "鏈€鏂颁环(鍏?", 10),
        ("CHG", "娑ㄨ穼骞?%)", 10),
        ("PCHG", "娑ㄨ穼棰?鍏?", 10),
        ("010000_TURNOVER_RATE", "鎹㈡墜鐜?%)", 10),
        ("010000_LIANGBI", "閲忔瘮", 6)
    ]
    
    # 鎵撳嵃琛ㄥご
    print("馃搳 鎴戠殑鑷€夎偂鍒楄〃")
    print("=" * 100)
    header = " | ".join([f"{name:<{width}}" for _, name, width in display_fields])
    print(header)
    print("-" * 100)
    
    # 鎵撳嵃鏁版嵁琛?
    for stock in data_list:
        row = []
        for key, _, width in display_fields:
            value = stock.get(key, "-")
            # 澶勭悊娑ㄨ穼骞?
            if key == "CHG" and value != "-":
                try:
                    chg = float(value)
                    if chg > 0:
                        value = f"+{value}%"
                    elif chg < 0:
                        value = f"{value}%"
                    else:
                        value = f"{value}%"
                except:
                    pass
            row.append(f"{str(value):<{width}}")
        print(" | ".join(row))
    
    print("-" * 100)
    print(f"鍏?{len(data_list)} 鍙嚜閫夎偂")
    
    # 淇濆瓨鍒?CSV - same output convention as other mx_* skills
    safe_name = "鎴戠殑鑷€夎偂鍒楄〃"
    csv_path = output_dir / f"mx_zixuan_{safe_filename(safe_name)}.csv"
    
    # Build CSV header from all columns (Chinese names)
    fieldnames = []
    csv_rows = []
    column_name_map = {}
    for col in columns:
        title = col.get("title", col.get("key", "unknown"))
        key = col.get("key", "unknown")
        column_name_map[key] = title
        fieldnames.append(title)
    
    for stock in data_list:
        csv_row = {}
        for key, title in column_name_map.items():
            csv_row[title] = stock.get(key, "")
        csv_rows.append(csv_row)
    
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in csv_rows:
            writer.writerow(row)
    
    # Save raw JSON
    json_path = output_dir / f"mx_zixuan_{safe_filename(safe_name)}_raw.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f"\n鉁?CSV 宸蹭繚瀛? {csv_path}")
    print(f"馃搫 鍘熷JSON: {json_path}")

def format_manage_result(result: Dict, query: str):
    """Format manage result output."""    
    if result.get("status") != 0 and result.get("code") != 0:
        print(f"鉂?鎿嶄綔澶辫触: {result.get('message', '鏈煡閿欒')}", file=sys.stderr)
        return
    
    print(f"Operation succeeded: {result.get('message', 'done')}")

def main():
    parser = argparse.ArgumentParser(description="濡欐兂鑷€夌鐞嗗伐鍏?(mx_zixuan)")
    parser.add_argument("command", nargs="?", help="鍛戒护: query/add/delete 鎴栬嚜鐒惰瑷€鎸囦护")
    parser.add_argument("stock", nargs="?", help="鑲＄エ鍚嶇О鎴栦唬鐮侊紙鍙€夛級")
    parser.add_argument("--output-dir", dest="output_dir", help=f"Output directory, default: {default_output_dir()}")
    
    args = parser.parse_args()
    
    # Default output directory
    default_output = default_output_dir()
    output_dir = Path(args.output_dir) if args.output_dir else default_output
    output_dir.mkdir(parents=True, exist_ok=True)
    
    apikey = get_apikey()
    
    # 澶勭悊鍛戒护
    if not args.command:
        print("鈩癸笍  浣跨敤鏂瑰紡:", file=sys.stderr)
        print("  鏌ヨ鑷€夎偂: python scripts/mx_zixuan.py query", file=sys.stderr)
        print("  娣诲姞鑷€夎偂: python scripts/mx_zixuan.py add 璐靛窞鑼呭彴", file=sys.stderr)
        print("  鍒犻櫎鑷€夎偂: python scripts/mx_zixuan.py delete 璐靛窞鑼呭彴", file=sys.stderr)
        print("  Natural language: python scripts/mx_zixuan.py \"add 贵州茅台 to my watchlist\"", file=sys.stderr)
        print(f"\n  榛樿杈撳嚭鐩綍: {output_dir}", file=sys.stderr)
        sys.exit(1)
    
    command = args.command.lower()
    
    if command in ["query", "list", "鏌ヨ", "鍒楄〃"]:
        # 鏌ヨ鑷€夎偂
        result = query_self_select(apikey)
        format_query_result(result, output_dir)
    elif command in ["add", "娣诲姞", "澧炲姞"] and args.stock:
        # 娣诲姞鑲＄エ
        query = f"add {args.stock} to my watchlist"
        result = manage_self_select(apikey, query)
        format_manage_result(result, query)
    elif command in ["delete", "del", "remove", "鍒犻櫎", "绉婚櫎"] and args.stock:
        # 鍒犻櫎鑲＄エ
        query = f"remove {args.stock} from my watchlist"
        result = manage_self_select(apikey, query)
        format_manage_result(result, query)
    else:
        # 鑷劧璇█澶勭悊
        query = args.command
        if args.stock:
            query += " " + args.stock
        
        # Decide whether this is query intent or manage intent
        if any(keyword in query for keyword in ["查询", "列表", "自选", "watchlist"]):
            result = query_self_select(apikey)
            format_query_result(result, output_dir)
        else:
            result = manage_self_select(apikey, query)
            format_manage_result(result, query)

if __name__ == "__main__":
    main()
