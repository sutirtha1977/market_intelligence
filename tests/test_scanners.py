"""Scanner rules, runner behaviour and the scan catalogue."""

import pandas as pd
import pytest

from services.scanners.common import scanner_runner
from services.scanners.common.scanner_display_engine import display_engine
from services.scanners.common.scanner_signal_store import normalize_bias, prepare_signals
from services.scanners.future_short.future_short_logic_engine import future_short_logic_engine
from services.scanners.momentum_long.momentum_long_logic_engine import logic_engine as momentum
from services.scanners.registry import SCANNERS, STRATEGIES, scanner_title
from services.scanners.weekly_long.weekly_long_logic_engine import weekly_long_logic_engine

WEEKLY = {
    "signal_low": 90, "min_low_4w_ago": 91, "sma_20_2w_ago": 95, "signal_sma_20": 96,
    "signal_close": 100, "close_1w_ago": 100, "signal_rsi_3": 70, "signal_rsi_9": 60,
    "signal_ema_rsi_9_3": 55, "signal_wma_rsi_9_21": 50, "signal_obv": 10,
    "signal_obv_sma_13": 9, "signal_pct_price_change": 9.99,
}
MOMENTUM = {
    "previous_rsi_9": 40, "previous_wma_rsi_9_21": 41, "signal_rsi_9": 45,
    "signal_wma_rsi_9_21": 50, "signal_obv": 10, "signal_obv_sma_13": 9,
    "signal_pct_price_change": 9.99,
}
MOMENTUM_PASS = MOMENTUM | {"signal_rsi_9": 51}
SHORT = {
    "signal_close": 100, "signal_sma_20": 101, "signal_sma_50": 102, "signal_sma_200": 99,
    "prev_rsi_9": 55, "prev_wma_rsi_9_21": 50, "signal_rsi_9": 45,
    "signal_wma_rsi_9_21": 49, "signal_ema_rsi_9_3": 48,
}


@pytest.mark.parametrize(("logic", "row", "breaking"), [
    (weekly_long_logic_engine, WEEKLY, {
        "signal_low": 92, "sma_20_2w_ago": 96, "close_1w_ago": 101, "signal_rsi_3": 60,
        "signal_obv": 9, "signal_pct_price_change": 10,
    }),
    (momentum, MOMENTUM_PASS, {
        "previous_rsi_9": 41, "signal_rsi_9": 50, "signal_wma_rsi_9_21": 29,
        "signal_obv": 9, "signal_pct_price_change": 10,
    }),
    (future_short_logic_engine, SHORT, {
        "signal_close": 99, "prev_rsi_9": 50, "signal_rsi_9": 49,
        "signal_wma_rsi_9_21": 50, "signal_ema_rsi_9_3": 45,
    }),
])
def test_every_rule_is_required(logic, row, breaking):
    assert len(logic(pd.DataFrame([row]), "yahoo_india_equity")) == 1
    for column, value in breaking.items():
        assert logic(pd.DataFrame([row | {column: value}]), "yahoo_india_equity").empty, column


def signal_frame(year: int) -> pd.DataFrame:
    return pd.DataFrame({
        "symbol_id": [1], "symbol": [" ABC "], "signal_date": [f"{year}-03-02"],
        "signal_timeframe": ["1wk"], "signal_open": [1.0], "signal_high": [2.0],
        "signal_low": [0.5], "signal_close": [1.5], "signal_adj_close": [1.5],
        "signal_pct_price_change": [3.0], "marketcap": [5e9], "sector": [None],
    })


@pytest.fixture
def runner(tmp_path, monkeypatch):
    """Run scans in a temporary folder without a database."""
    monkeypatch.setattr(scanner_runner, "SCANNER_DIR", tmp_path)
    saved = []
    monkeypatch.setattr(
        scanner_runner, "save_scanner_signals",
        lambda df, *_: saved.append(int(df["signal_date"].iloc[0][:4])),
    )

    def run(data, **options):
        return scanner_runner.run_scanner(
            "yahoo_india_equity", "demo", "BUY", data, lambda df, _: df,
            start_year=2026, lookback_years=3, **options,
        )

    run.folder, run.saved = tmp_path / "demo" / "yahoo_india_equity", saved
    return run


def by_year(_asset, start, _end):
    return signal_frame(int(start[:4]))


def test_runner_collects_all_years(runner):
    result = runner(by_year)
    assert result["Signal Date"].dt.year.tolist() == [2026, 2025, 2024]
    assert runner.saved == [2026, 2025, 2024]
    assert result.attrs["failed_years"] == []


def test_strategy_mode_neither_saves_nor_mixes_years(runner):
    result = runner(by_year, save_signals=False, start_year_only=True)
    assert result["Signal Date"].dt.year.tolist() == [2026]
    assert runner.saved == []
    assert len(list(runner.folder.glob("*.csv"))) == 3


def test_partial_failure_is_reported_and_keeps_old_files(runner):
    runner.folder.mkdir(parents=True)
    (runner.folder / "DEMO_2025.csv").write_text("previous")

    def data(asset, start, end):
        if start.startswith("2025"):
            raise RuntimeError("boom")
        return by_year(asset, start, end)

    result = runner(data)
    assert result.attrs["failed_years"] == [2025]
    assert (runner.folder / "DEMO_2025.csv").read_text() == "previous"


def test_total_failure_raises(runner):
    def data(*_):
        raise RuntimeError("database down")

    with pytest.raises(RuntimeError, match="database down"):
        runner(data)


def test_completed_run_replaces_stale_files(runner):
    runner.folder.mkdir(parents=True)
    (runner.folder / "DEMO_2011.csv").write_text("old")
    runner(by_year)
    assert not (runner.folder / "DEMO_2011.csv").exists()


def test_missing_indicators_stop_the_run_before_touching_files(runner):
    runner.folder.mkdir(parents=True)
    kept = runner.folder / "DEMO_2020.csv"
    kept.write_text("old")
    with pytest.raises(scanner_runner.MissingIndicatorsError, match="ce_direction"):
        runner(by_year, required_indicators=("ce_direction",))
    assert kept.exists()


def test_store_preparation_types():
    row = prepare_signals(signal_frame(2026)).iloc[0]
    assert (row["symbol"], row["sector"], row["marketcap"]) == ("ABC", "", 5_000_000_000)
    with pytest.raises(ValueError, match="Missing scanner signal columns"):
        prepare_signals(pd.DataFrame({"symbol": ["A"]}))
    assert normalize_bias("SELL") == "Sell"
    with pytest.raises(ValueError, match="Invalid scanner_bias"):
        normalize_bias("hold")


def test_display_engine_shape():
    shown = display_engine(signal_frame(2026))
    assert shown["Market Cap (Cr)"].iloc[0] == 500
    assert list(display_engine(pd.DataFrame()).columns) == list(shown.columns)


def test_catalogue():
    assert all(not scan.unavailable_reason and scan.rules for scan in SCANNERS)
    assert "ce_direction" in STRATEGIES[0].unavailable_reason
    assert scanner_title("future_short") == "Futures short"
    assert scanner_title("retired_scan") == "Retired scan"  # still in stored signals
