from pathlib import Path

from quant_lab.cli import main


def test_factor_and_strategy_cli_list(capsys):
    main(["factors", "list", "--category", "trend"])
    output = capsys.readouterr().out
    assert "sma_distance_20" in output

    main(["strategies", "list", "--family", "mean_reversion"])
    output = capsys.readouterr().out
    assert "multi_ma_reversion" in output


def test_compose_cli_writes_strategy_registry(tmp_path: Path, capsys):
    store = tmp_path / "store"
    main(
        [
            "compose",
            "--store",
            str(store),
            "--factors",
            "momentum_60,volatility_20",
            "--name",
            "cli custom",
        ]
    )
    output = capsys.readouterr().out
    assert "Composed strategy" in output
    assert (store / "artifacts" / "strategies.json").exists()


def test_compose_strategy_accepts_logic_tree():
    from quant_lab.composer import compose_strategy

    strategy = compose_strategy(
        {"momentum_60": 1.0},
        "logic strategy",
        logic_tree={"type": "condition", "factor": "momentum_60", "operator": "gt", "value": 0.6},
    )
    assert strategy.logic_tree is not None
