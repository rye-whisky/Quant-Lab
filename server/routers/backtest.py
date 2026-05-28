# -*- coding: utf-8 -*-
"""Backtest API routes."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from server.services import backtest_service
from server.schemas.api import (
    BacktestRequest, BacktestResponse, WalkforwardRequest, CompareRequest,
)

router = APIRouter(prefix="/backtest", tags=["backtest"])


@router.post("/run")
def run_backtest(req: BacktestRequest):
    try:
        if req.train_test_split:
            return backtest_service.run_backtest_train_test(req)
        if req.backtest_mode == "single_stock":
            result = backtest_service.run_backtest_single_stock(req)
            return result.model_dump()
        result = backtest_service.run_backtest(req)
        return result.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/compare")
def compare_strategies(req: CompareRequest):
    return backtest_service.compare_strategies(req)


@router.post("/walkforward")
def run_walkforward(req: WalkforwardRequest):
    return backtest_service.run_walkforward(req)


@router.get("/results")
def list_results():
    return [r.model_dump() for r in backtest_service.list_results()]


@router.get("/results/{run_id}")
def get_result(run_id: str):
    result = backtest_service.get_result(run_id)
    if result is None:
        return {"error": f"Result '{run_id}' not found"}
    return result.model_dump()
