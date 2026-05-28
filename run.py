#!/usr/bin/env python
"""One-click launcher for AH Quant Lab web application."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
WEB_DIST = WEB_DIR / "dist"


def ensure_frontend_built():
    if WEB_DIST.exists() and (WEB_DIST / "index.html").exists():
        return
    print("[quant_lab] Frontend not built. Installing dependencies and building...")
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    if not WEB_DIR.joinpath("node_modules").exists():
        subprocess.check_call([npm, "install"], cwd=str(WEB_DIR))
    subprocess.check_call([npm, "run", "build"], cwd=str(WEB_DIR))
    print("[quant_lab] Frontend build complete.")


def main():
    os.chdir(str(ROOT))
    ensure_frontend_built()
    print("[quant_lab] Starting server at http://localhost:8000")
    print("[quant_lab] Press Ctrl+C to stop.")
    try:
        import webbrowser
        webbrowser.open("http://localhost:8000")
    except Exception:
        pass
    import uvicorn
    uvicorn.run("server.main:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    main()