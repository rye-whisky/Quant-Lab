"""Report API routes."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse

from server.schemas.api import ReportRequest
from server.services import report_service

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("/generate")
def generate_report(req: ReportRequest):
    result = report_service.generate_report(req)
    if result.get("error"):
        return result
    return result


@router.get("/{report_id}/download")
def download_report(report_id: str, format: str = "html"):
    from pathlib import Path
    reports_dir = Path("data/quant_lab/artifacts/reports/api")
    if format == "pdf":
        path = reports_dir / f"{report_id}.pdf"
        media_type = "application/pdf"
        filename = f"{report_id}.pdf"
    else:
        path = reports_dir / f"{report_id}.html"
        media_type = "text/html"
        filename = f"{report_id}.html"
    if not path.exists():
        html_path = reports_dir / f"{report_id}.html"
        if html_path.exists():
            return FileResponse(str(html_path), media_type="text/html", filename=filename)
        return {"error": f"Report '{report_id}' not found"}
    return FileResponse(str(path), media_type=media_type, filename=filename)


@router.get("/{report_id}/view")
def view_report(report_id: str):
    from pathlib import Path
    path = Path("data/quant_lab/artifacts/reports/api") / f"{report_id}.html"
    if not path.exists():
        return {"error": f"Report '{report_id}' not found"}
    return HTMLResponse(path.read_text(encoding="utf-8"))