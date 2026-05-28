"""Report service – generates HTML/PDF backtest reports."""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from server.schemas.api import ReportRequest
from server.services.backtest_service import get_result_raw

_REPORTS_DIR = Path("data/quant_lab/artifacts/reports/api")
_REPORTS_DIR.mkdir(parents=True, exist_ok=True)

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
_ENV = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
)


def generate_report(req: ReportRequest) -> dict:
    result_id = req.backtest_result_id
    data = get_result_raw(result_id) if result_id else None
    if data is None:
        return {"error": "Backtest result not found", "report_id": ""}

    report_id = f"rpt_{uuid.uuid4().hex[:10]}"
    report_ts = datetime.utcnow().isoformat(timespec="seconds") + "Z"

    if req.format == "html":
        path = _render_html_report(report_id, data, report_ts)
    elif req.format == "pdf":
        path = _render_pdf_report(report_id, data, report_ts)
    else:
        path = _render_html_report(report_id, data, report_ts)

    return {
        "report_id": report_id,
        "format": req.format,
        "path": str(path),
        "generated_at": report_ts,
    }


def _render_html_report(report_id: str, data: dict, ts: str) -> Path:
    try:
        template = _ENV.get_template("report.html")
        html = template.render(
            report_id=report_id,
            generated_at=ts,
            strategy=data.get("strategy", {}),
            config=data.get("config", {}),
            metrics=data.get("metrics", {}),
            equity_curve=data.get("equity_curve", []),
            holdings=data.get("holdings", []),
            orders=data.get("orders", []),
            diagnostics=data.get("diagnostics", {}),
        )
    except Exception:
        html = _fallback_html(report_id, data, ts)

    path = _REPORTS_DIR / f"{report_id}.html"
    path.write_text(html, encoding="utf-8")
    return path


def _render_pdf_report(report_id: str, data: dict, ts: str) -> Path:
    html_path = _render_html_report(report_id, data, ts)
    try:
        from weasyprint import HTML
        pdf_path = _REPORTS_DIR / f"{report_id}.pdf"
        HTML(filename=str(html_path)).write_pdf(str(pdf_path))
        return pdf_path
    except ImportError:
        return html_path


def _fallback_html(report_id: str, data: dict, ts: str) -> str:
    m = data.get("metrics", {})
    s = data.get("strategy", {})
    rows = "\n".join(
        f"<tr><td>{p.get('date','')}</td><td>{p.get('equity',0):.2f}</td>"
        f"<td>{p.get('net_return',0):.6f}</td></tr>"
        for p in data.get("equity_curve", [])[:50]
    )
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Backtest Report {report_id}</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1200px;margin:0 auto;padding:20px;color:#333}}
h1{{color:#1a1a2e}} h2{{color:#16213e;border-bottom:2px solid #0f3460;padding-bottom:8px}}
table{{border-collapse:collapse;width:100%;margin:12px 0}} th,td{{border:1px solid #ddd;padding:8px;text-align:left}}
th{{background:#0f3460;color:#fff}} tr:nth-child(even){{background:#f2f2f2}}
.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:16px 0}}
.metric-card{{background:#f8f9fa;border-radius:8px;padding:16px;text-align:center;border:1px solid #e9ecef}}
.metric-card .value{{font-size:1.5em;font-weight:700}} .positive{{color:#28a745}} .negative{{color:#dc3545}}
.disclaimer{{background:#fff3cd;padding:12px;border-radius:4px;margin-top:24px;font-size:0.85em}}
</style></head><body>
<h1>Quant Lab Backtest Report</h1>
<p>Report ID: {report_id} | Generated: {ts}</p>
<h2>Strategy: {s.get('name','N/A')}</h2>
<p>ID: {s.get('strategy_id','')} | Family: {s.get('family','')}</p>
<div class="metrics">
<div class="metric-card"><div class="value {'positive' if m.get('annual_return',0)>0 else 'negative'}">{m.get('annual_return',0):.4%}</div><div>Annual Return</div></div>
<div class="metric-card"><div class="value">{m.get('sharpe',0):.4f}</div><div>Sharpe Ratio</div></div>
<div class="metric-card"><div class="value negative">{m.get('max_drawdown',0):.4%}</div><div>Max Drawdown</div></div>
<div class="metric-card"><div class="value">{m.get('avg_turnover',0):.4f}</div><div>Avg Turnover</div></div>
<div class="metric-card"><div class="value">{m.get('rank_ic',0):.6f}</div><div>Rank IC</div></div>
<div class="metric-card"><div class="value">{m.get('discovery_score',0):.4f}</div><div>Discovery Score</div></div>
</div>
<h2>Equity Curve (first 50 points)</h2>
<table><tr><th>Date</th><th>Equity</th><th>Daily Return</th></tr>{rows}</table>
<div class="disclaimer"><strong>Disclaimer:</strong> {s.get('disclaimer','Research and simulation only. Not investment advice.')}</div>
</body></html>"""