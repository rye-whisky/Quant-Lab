"""Factor API routes."""
from __future__ import annotations

from fastapi import APIRouter

from server.services import factor_service
from server.services import factor_analysis_service
from server.schemas.api import FactorAnalysisRequest

router = APIRouter(prefix="/factors", tags=["factors"])


@router.get("", response_model=list)
def list_factors():
    return [f.model_dump() for f in factor_service.get_all_factors()]


@router.get("/categories")
def list_categories():
    return [c.model_dump() for c in factor_service.get_categories()]


@router.post("/analysis")
def factor_analysis(req: FactorAnalysisRequest):
    return factor_analysis_service.compute_factor_ic_analysis(req, max_forward_days=req.max_forward_days)

@router.post("/quantile-test")
def factor_quantile_test(req: FactorAnalysisRequest):
    return factor_analysis_service.compute_factor_quantile_test(req)

@router.get("/{factor_id}")
def get_factor(factor_id: str):
    info = factor_service.get_factor(factor_id)
    if info is None:
        return {"error": f"Factor '{factor_id}' not found"}
    return info.model_dump()
