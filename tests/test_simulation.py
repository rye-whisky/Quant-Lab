import pandas as pd

from quant_lab.simulation import generate_simulation_orders


def test_simulation_orders_are_board_lot_rounded():
    latest = pd.DataFrame({"symbol": ["000001", "000002"], "close": [10.0, 21.0]})
    targets = pd.DataFrame({"symbol": ["000001", "000002"], "target_weight": [0.2, 0.1]})
    orders = generate_simulation_orders(latest, targets, total_assets=100_000)
    payload = {order.symbol: order for order in orders}
    assert payload["000001"].quantity == 2000
    assert payload["000002"].quantity == 400
    assert all(order.to_dict()["research_only"] for order in orders)

