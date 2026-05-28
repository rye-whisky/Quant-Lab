from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

from quant_lab.models import DISCLAIMER, BacktestConfig, StrategySpec
from quant_lab.storage import QuantStore


@dataclass(frozen=True)
class SimulationOrder:
    symbol: str
    side: str
    quantity: int
    price: float
    target_weight: float
    reason: str

    def to_dict(self) -> dict:
        data = self.__dict__.copy()
        data["research_only"] = True
        data["disclaimer"] = DISCLAIMER
        return data


def generate_simulation_orders(
    latest_prices: pd.DataFrame,
    target_weights: pd.DataFrame,
    total_assets: float,
    current_positions: pd.DataFrame | None = None,
    config: BacktestConfig | None = None,
) -> list[SimulationOrder]:
    config = config or BacktestConfig()
    prices = latest_prices.copy()
    prices["symbol"] = prices["symbol"].astype(str)
    price_map = prices.set_index("symbol")["close"].astype(float).to_dict()
    targets = target_weights.copy()
    targets["symbol"] = targets["symbol"].astype(str)
    current = {}
    if current_positions is not None and not current_positions.empty:
        pos = current_positions.copy()
        pos["symbol"] = pos["symbol"].astype(str)
        current = pos.set_index("symbol")["quantity"].astype(int).to_dict()
    orders: list[SimulationOrder] = []
    for row in targets.itertuples(index=False):
        symbol = getattr(row, "symbol")
        weight = float(getattr(row, "target_weight"))
        price = float(price_map.get(symbol, 0.0))
        if price <= 0:
            continue
        target_qty = _round_lot((total_assets * weight) / price, config.board_lot)
        delta = target_qty - int(current.get(symbol, 0))
        if delta == 0:
            continue
        orders.append(
            SimulationOrder(
                symbol=symbol,
                side="buy" if delta > 0 else "sell",
                quantity=abs(delta),
                price=price,
                target_weight=weight,
                reason="strategy target rebalance; simulation only",
            )
        )
    return orders


def record_simulation_plan(store: QuantStore, strategy: StrategySpec, orders: list[SimulationOrder]) -> None:
    payload = {
        "strategy": strategy.to_dict(),
        "orders": [order.to_dict() for order in orders],
        "research_only": True,
    }
    store.write_json(f"simulation/{strategy.strategy_id}.json", payload)
    store.audit("simulation_plan_created", {"strategy_id": strategy.strategy_id, "order_count": len(orders)})


def _round_lot(quantity: float, board_lot: int) -> int:
    if quantity <= 0:
        return 0
    return int(math.floor(quantity / board_lot) * board_lot)

