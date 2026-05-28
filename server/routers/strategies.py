"""Strategy API routes."""
from __future__ import annotations

from fastapi import APIRouter

from server.schemas.api import ComposeRequest
from server.services import strategy_service

router = APIRouter(prefix="/strategies", tags=["strategies"])


@router.get("/templates")
def list_templates():
    return [t.model_dump() for t in strategy_service.get_templates()]


@router.get("/templates/{template_id}")
def get_template(template_id: str):
    info = strategy_service.get_template(template_id)
    if info is None:
        return {"error": f"Template '{template_id}' not found"}
    return info.model_dump()


@router.post("/compose")
def compose_strategy(req: ComposeRequest):
    info = strategy_service.compose_new_strategy(req)
    return info.model_dump()


@router.get("/saved")
def list_saved():
    return [s.model_dump() for s in strategy_service.get_saved_strategies()]


@router.get("/saved/{strategy_id}")
def get_saved(strategy_id: str):
    info = strategy_service.get_saved_strategy(strategy_id)
    if info is None:
        return {"error": f"Strategy '{strategy_id}' not found"}
    return info.model_dump()