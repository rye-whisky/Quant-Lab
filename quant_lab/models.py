from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal, TypeAlias


WeightingMode = Literal["equal", "score"]
RebalanceFrequency = Literal["daily", "weekly", "monthly"]
StrategyConditionOperator: TypeAlias = Literal[
    "gt", "gte", "lt", "lte", "eq",
    "between", "not_between",
    "top_pct", "bottom_pct",
    "rank_top_n", "rank_bottom_n",
    "factor_gt", "factor_gte", "factor_lt", "factor_lte",
    "cross_above", "cross_below",
    "is_finite",
]
StrategyLogicTree: TypeAlias = dict[str, Any]


DISCLAIMER = (
    "Research and simulation only. This output is not personalized investment "
    "advice, does not guarantee returns, and must not be used as an automatic "
    "real-money trading instruction."
)


@dataclass(frozen=True)
class FactorDefinition:
    factor_id: str
    name: str
    category: str
    description: str
    formula: str
    inputs: list[str]
    window: int | None = None
    direction: Literal["higher", "lower"] = "higher"
    risk_notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StrategyTemplate:
    template_id: str
    name: str
    family: str
    description: str
    logic: str
    factor_rules: dict[str, float]
    default_params: dict[str, Any] = field(default_factory=dict)
    risk_profile: str = ""
    best_market: str = ""
    failure_modes: str = ""
    logic_tree: StrategyLogicTree | None = None
    exit_logic_tree: StrategyLogicTree | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RiskLimits:
    max_names: int = 30
    min_names: int = 5
    max_single_weight: float = 0.1
    max_turnover: float = 1.0
    exclude_st: bool = True
    require_tradable: bool = True
    avoid_limit_locked: bool = True


@dataclass(frozen=True)
class BacktestConfig:
    initial_cash: float = 1_000_000.0
    rebalance: RebalanceFrequency = "monthly"
    weighting: WeightingMode = "score"
    commission_rate: float = 0.0003
    stamp_tax_rate: float = 0.0005
    slippage_rate: float = 0.0005
    board_lot: int = 100
    train_ratio: float = 0.5
    validation_ratio: float = 0.25
    benchmark_symbol: str = ""
    backtest_mode: Literal["cross_section", "single_stock"] = "cross_section"


@dataclass(frozen=True)
class StrategySpec:
    strategy_id: str
    name: str
    factors: dict[str, float]
    rebalance: RebalanceFrequency = "monthly"
    weighting: WeightingMode = "score"
    top_n: int = 30
    risk_limits: RiskLimits = field(default_factory=RiskLimits)
    filters: dict[str, Any] = field(default_factory=dict)
    logic_tree: StrategyLogicTree | None = None
    exit_logic_tree: StrategyLogicTree | None = None
    thesis: str = ""
    family: str = "multi_factor"
    template_id: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    logic: str = ""
    risk_profile: str = ""
    best_market: str = ""
    failure_modes: str = ""
    source: str = "generated"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat(timespec="seconds") + "Z")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["disclaimer"] = DISCLAIMER
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StrategySpec":
        payload = dict(data)
        payload.pop("disclaimer", None)
        if isinstance(payload.get("risk_limits"), dict):
            payload["risk_limits"] = RiskLimits(**payload["risk_limits"])
        allowed = set(cls.__dataclass_fields__)
        payload = {key: value for key, value in payload.items() if key in allowed}
        return cls(**payload)


@dataclass
class BacktestResult:
    strategy: StrategySpec
    config: BacktestConfig
    metrics: dict[str, float]
    equity_curve: list[dict[str, Any]]
    holdings: list[dict[str, Any]]
    orders: list[dict[str, Any]]
    diagnostics: dict[str, Any] = field(default_factory=dict)
    benchmark_curve: list[dict[str, Any]] = field(default_factory=list)
    is_oos: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy.to_dict(),
            "config": asdict(self.config),
            "metrics": self.metrics,
            "equity_curve": self.equity_curve,
            "holdings": self.holdings,
            "orders": self.orders,
            "diagnostics": self.diagnostics,
            "disclaimer": DISCLAIMER,
        }
