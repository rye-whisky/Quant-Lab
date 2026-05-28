# -*- coding: utf-8 -*-
"""Pydantic request/response schemas for the Quant Lab API."""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------- Factors ----------

class FactorInfo(BaseModel):
    factor_id: str
    name: str
    category: str
    description: str
    formula: str
    inputs: list[str]
    window: int | None = None
    direction: Literal["higher", "lower"] = "higher"
    risk_notes: str = ""


class FactorCategory(BaseModel):
    key: str
    label: str
    count: int


# ---------- Strategies ----------

class StrategyTemplateInfo(BaseModel):
    template_id: str
    name: str
    family: str
    description: str
    logic: str
    logic_tree: dict[str, Any] | None = None
    exit_logic_tree: dict[str, Any] | None = None
    factor_rules: dict[str, float]
    default_params: dict[str, Any] = {}
    risk_profile: str = ""
    best_market: str = ""
    failure_modes: str = ""


class ComposeRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    factor_weights: dict[str, float] = Field(..., min_length=1)
    logic_tree: dict[str, Any] | None = None
    exit_logic_tree: dict[str, Any] | None = None
    family: str = "custom"
    top_n: int = Field(30, ge=1, le=200)
    rebalance: Literal["daily", "weekly", "monthly"] = "monthly"


class StrategyInfo(BaseModel):
    strategy_id: str
    name: str
    factors: dict[str, float]
    logic_tree: dict[str, Any] | None = None
    exit_logic_tree: dict[str, Any] | None = None
    rebalance: str
    weighting: str
    top_n: int
    family: str
    template_id: str
    description: str = ""
    logic: str = ""
    risk_profile: str = ""
    best_market: str = ""
    failure_modes: str = ""
    created_at: str = ""


# ---------- Backtest ----------

class BacktestRequest(BaseModel):
    mode: Literal["index", "stock", "future"] = "stock"
    asset_type: Literal["index", "stock", "future"] | None = None
    data_source: Literal["auto", "local_dfcf", "akshare", "demo"] = "auto"
    symbols: list[str] = []
    index: str = ""
    future: str = ""
    index_mode: Literal["constituents", "index"] = "constituents"
    strategy_id: str = ""
    factor_weights: dict[str, float] | None = None
    logic_tree: dict[str, Any] | None = None
    exit_logic_tree: dict[str, Any] | None = None
    strategy_name: str = ""
    start_date: str | None = None
    end_date: str | None = None
    initial_cash: float = Field(1_000_000.0, gt=0)
    rebalance: Literal["daily", "weekly", "monthly"] = "monthly"
    weighting: Literal["equal", "score"] = "score"
    top_n: int = Field(30, ge=1, le=200)
    commission_rate: float = Field(0.0003, ge=0)
    stamp_tax_rate: float = Field(0.0005, ge=0)
    slippage_rate: float = Field(0.0005, ge=0)
    use_demo_data: bool = False
    backtest_mode: Literal["cross_section", "single_stock"] = "cross_section"
    train_test_split: bool = False
    buy_threshold: float = 0.5
    sell_threshold: float = -0.3


class BacktestMetricsInfo(BaseModel):
    total_return: float = 0.0
    annual_return: float = 0.0
    annual_volatility: float = 0.0
    sharpe: float = 0.0
    max_drawdown: float = 0.0
    avg_turnover: float = 0.0
    ic: float = 0.0
    rank_ic: float = 0.0
    stability: float = 0.0
    capacity_penalty: float = 0.0
    discovery_score: float = 0.0
    calmar_ratio: float = 0.0
    sortino_ratio: float = 0.0
    win_rate: float = 0.0
    profit_loss_ratio: float = 0.0
    max_drawdown_duration: int = 0


class EquityPoint(BaseModel):
    date: str
    equity: float
    net_return: float
    cost: float


class HoldingRecord(BaseModel):
    date: str
    symbol: str
    target_weight: float


class OrderRecord(BaseModel):
    date: str
    symbol: str
    side: str
    target_weight_delta: float
    research_only: bool = True


class BacktestResponse(BaseModel):
    run_id: str = ""
    strategy_id: str
    strategy_name: str
    config: dict[str, Any]
    metrics: BacktestMetricsInfo
    equity_curve: list[EquityPoint]
    holdings: list[HoldingRecord]
    orders: list[OrderRecord]
    diagnostics: dict[str, Any] = {}
    benchmark_curve: list[dict[str, Any]] = []
    is_oos: bool = False
    disclaimer: str = ""


class BacktestSummary(BaseModel):
    run_id: str = ""
    strategy_id: str
    strategy_name: str
    run_date: str
    mode: str
    annual_return: float
    sharpe: float
    max_drawdown: float
    discovery_score: float


# ---------- Compare ----------

class CompareStrategyItem(BaseModel):
    strategy_id: str = ""
    factor_weights: dict[str, float] | None = None
    logic_tree: dict[str, Any] | None = None
    exit_logic_tree: dict[str, Any] | None = None
    strategy_name: str = ""


class CompareRequest(BaseModel):
    strategies: list[CompareStrategyItem] = Field(..., min_length=2, max_length=4)
    data_source: Literal["auto", "local_dfcf", "akshare", "demo"] = "auto"
    symbols: list[str] = []
    index: str = ""
    future: str = ""
    index_mode: Literal["constituents", "index"] = "constituents"
    mode: Literal["index", "stock", "future"] = "stock"
    asset_type: Literal["index", "stock", "future"] | None = None
    start_date: str | None = None
    end_date: str | None = None
    initial_cash: float = Field(1_000_000.0, gt=0)
    rebalance: Literal["daily", "weekly", "monthly"] = "monthly"
    weighting: Literal["equal", "score"] = "score"
    top_n: int = Field(30, ge=1, le=200)
    commission_rate: float = Field(0.0003, ge=0)
    use_demo_data: bool = False


# ---------- Walkforward ----------

class WalkforwardRequest(BaseModel):
    strategy_id: str = ""
    data_source: Literal["auto", "local_dfcf", "akshare", "demo"] = "auto"
    factor_weights: dict[str, float] | None = None
    logic_tree: dict[str, Any] | None = None
    exit_logic_tree: dict[str, Any] | None = None
    strategy_name: str = ""
    symbols: list[str] = []
    index: str = ""
    future: str = ""
    index_mode: Literal["constituents", "index"] = "constituents"
    mode: Literal["index", "stock", "future"] = "stock"
    asset_type: Literal["index", "stock", "future"] | None = None
    initial_cash: float = Field(1_000_000.0, gt=0)
    rebalance: Literal["daily", "weekly", "monthly"] = "monthly"
    weighting: Literal["equal", "score"] = "score"
    top_n: int = Field(30, ge=1, le=200)
    commission_rate: float = Field(0.0003, ge=0)
    wf_mode: Literal["expanding", "rolling"] = "expanding"
    train_window: int = Field(252, ge=60)
    test_window: int = Field(63, ge=10)
    step: int = Field(63, ge=10)
    use_demo_data: bool = False


# ---------- Reports ----------

class ReportRequest(BaseModel):
    backtest_result_id: str = ""
    strategy_id: str = ""
    format: Literal["html", "pdf", "png"] = "html"
    include_charts: bool = True


# ---------- Data ----------

class IndexInfo(BaseModel):
    code: str
    name: str


class StockSearchResult(BaseModel):
    symbol: str
    name: str
    industry: str = ""


class PriceQueryParams(BaseModel):
    symbols: str
    start: str | None = None
    end: str | None = None

class FactorAnalysisRequest(BaseModel):
    factor_ids: list[str] = []
    mode: Literal["index", "stock", "future"] = "stock"
    asset_type: Literal["index", "stock", "future"] | None = None
    data_source: Literal["auto", "local_dfcf", "akshare", "demo"] = "auto"
    symbols: list[str] = []
    index: str = ""
    future: str = ""
    index_mode: Literal["constituents", "index"] = "constituents"
    start_date: str | None = None
    end_date: str | None = None
    max_forward_days: int = 60

class FactorICResult(BaseModel):
    factor_id: str
    mean_ic: float = 0.0
    ic_ir: float = 0.0
    ic_positive_ratio: float = 0.0
    decay: list[dict[str, float]] = []
    autocorrelation: dict[str, float] = {}

class FactorQuantileResult(BaseModel):
    factor_id: str
    quantile_returns: dict[str, float] = {}
    long_short_spread: float = 0.0
    monotonic: bool = False

class TrainTestResponse(BaseModel):
    train: BacktestResponse
    test: BacktestResponse
