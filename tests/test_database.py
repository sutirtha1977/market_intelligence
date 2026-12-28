"""Persistence and query behaviour against a real PostgreSQL test database."""

import pandas as pd
import pytest

from config.db_config import NSE_INDEX

KEY = ["symbol_id", "timeframe", "date"]
EQUITY = "yahoo_india_equity"


def test_upsert_inserts_updates_and_skips_unchanged(db, add_symbol):
    from database.connection import get_db_connection_cm
    from database.query import upsert_frame

    symbol_id = add_symbol(EQUITY, "AAA", bars=0)
    frame = pd.DataFrame({
        "symbol_id": symbol_id, "timeframe": "1d",
        "date": pd.to_datetime(["2026-01-01", "2026-01-02"]), "close": [1.0, None],
    })

    def save(data):
        with get_db_connection_cm() as conn:
            return upsert_frame(conn, f"{EQUITY}_price", data, KEY)

    assert save(frame) == 2
    assert save(frame) == 0
    assert save(frame.assign(close=[1.0, 5.0])) == 1
    assert db(f"SELECT close FROM {EQUITY}_price ORDER BY date") == [(1.0,), (5.0,)]
    assert save(frame.head(0)) == 0


def test_failed_transaction_rolls_back(db):
    from database.connection import get_db_connection_cm

    with pytest.raises(RuntimeError), get_db_connection_cm() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO nse_holidays VALUES ('2026-01-01', 'Thu', 'X')")
        raise RuntimeError
    assert db("SELECT COUNT(*) FROM nse_holidays") == [(0,)]


def test_weekly_monthly_bars_match_pandas(db, add_symbol, daily_bars):
    add_symbol(NSE_INDEX, "Nifty 50", bars=400)
    daily = daily_bars(400)
    how = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    for timeframe, options in (
        ("1wk", {"rule": "W-MON", "label": "left", "closed": "left"}), ("1mo", {"rule": "MS"}),
    ):
        expected = daily.resample(on="date", **options).agg(how).dropna().reset_index()
        rows = db(
            f"SELECT date, open, high, low, close, volume FROM {NSE_INDEX}_price "
            "WHERE timeframe = %s ORDER BY date", (timeframe,),
        )
        actual = pd.DataFrame(rows, columns=expected.columns)
        actual["date"] = pd.to_datetime(actual["date"])
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False)


def test_refresh_is_idempotent(db, add_symbol):
    from services.indicator.indicator_engine import refresh_indicators
    from services.nse.nse_data_service import update_nse_index_srt, update_pct_price_change

    add_symbol(NSE_INDEX, "Nifty 50")
    for refresh in (
        lambda: refresh_indicators([NSE_INDEX]),
        lambda: update_pct_price_change(f"{NSE_INDEX}_price"),
        update_nse_index_srt,
    ):
        assert refresh() > 0
        assert refresh() == 0


def test_relative_strength_keeps_other_indicators(db, add_symbol):
    from services.indicator.indicator_engine import refresh_indicators
    from services.indicator.rs_engine import get_benchmark_id, run_rs_engine

    add_symbol("yahoo_india_index", "^NSMIDCP", "Nifty Next 50", seed=3)
    nifty = add_symbol("yahoo_india_index", "^NSEI", "Nifty 50", seed=2)
    add_symbol(EQUITY, "AAA")
    assert get_benchmark_id("yahoo_india_index_symbols") == nifty

    refresh_indicators([EQUITY])
    before = db(f"SELECT ROUND(SUM(sma_20)::numeric, 2) FROM {EQUITY}_indicators")
    assert run_rs_engine(EQUITY) > 0
    assert db(f"SELECT ROUND(SUM(sma_20)::numeric, 2) FROM {EQUITY}_indicators") == before
    # A later indicator refresh must not erase relative strength.
    refresh_indicators([EQUITY])
    assert db(f"SELECT COUNT(rs) FROM {EQUITY}_indicators")[0][0] > 0


def _yahoo_frame(closes):
    return pd.DataFrame({
        "Date": ["2026-01-05", "2026-01-06"], "Open": closes, "High": closes, "Low": closes,
        "Close": closes, "Adj Close": closes, "Volume": [1, 2], "pct_price_change": [0.0, 1.0],
    })


def test_yahoo_batch_failure_keeps_earlier_batches(db, add_symbol, monkeypatch):
    from services.equity.yahoo import yahoo_service

    for name in ("AAA", "BBB", "CCC"):
        add_symbol(EQUITY, name, bars=0)
    good, bad = _yahoo_frame([1.0, 2.0]), _yahoo_frame(["not", "numbers"])
    monkeypatch.setattr(yahoo_service, "FREQUENCIES", ["1d"])
    monkeypatch.setattr(
        yahoo_service, "_download_symbols_data",
        lambda names, *_: {n: bad if n == "BBB" else good for n in names if n != "CCC"},
    )
    assert yahoo_service.insert_yahoo_price_data(EQUITY, batch_size=1) == ["BBB", "CCC"]
    assert db(f"SELECT COUNT(*) FROM {EQUITY}_price") == [(2,)]
    with pytest.raises(ValueError, match="No active symbols"):
        yahoo_service.insert_yahoo_price_data(EQUITY, symbols="ZZZ")


class _Session:
    """Stands in for requests.Session: publishes one snapshot, then times out."""

    def __init__(self, fail_on):
        self.fail_on = fail_on

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def get(self, url, **_):
        import requests

        day = url.rsplit("_", 1)[1][:8]
        if day == self.fail_on:
            raise requests.Timeout("timed out")
        response = requests.Response()
        response.status_code = 200
        response._content = (
            "Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,"
            "Closing Index Value,Change(%),Volume\n"
            f"Nifty 50,{day[:2]}-{day[2:4]}-{day[4:]},1,2,1,2,0,5\n"
        ).encode()
        return response


def test_incremental_update_never_leaves_a_gap(db, add_symbol, monkeypatch):
    from datetime import date, timedelta

    from services.nse import nse_data_service

    symbol_id = add_symbol(NSE_INDEX, "Nifty 50", bars=0)
    first = date.today() - timedelta(days=3)
    db(
        f"INSERT INTO {NSE_INDEX}_price (symbol_id, timeframe, date, close) VALUES (%s, '1d', %s, 1)",
        (symbol_id, first),
    )
    failing = first + timedelta(days=2)
    monkeypatch.setattr(nse_data_service.requests, "Session", lambda: _Session(f"{failing:%d%m%Y}"))
    with pytest.raises(RuntimeError, match="run again to continue"):
        nse_data_service.upsert_nse_index_incremental()
    assert db(f"SELECT MAX(date) FROM {NSE_INDEX}_price") == [(failing - timedelta(days=1),)]

    monkeypatch.setattr(nse_data_service.requests, "Session", lambda: _Session(None))
    assert nse_data_service.upsert_nse_index_incremental() == 2


def _signal(symbol_id, bias="Buy", scanner="weekly_long"):
    return (EQUITY, scanner, bias, symbol_id, "AAA", "1wk", 100.0)


def test_signals_join_latest_bars_and_do_not_leak_connections(db, add_symbol):
    from services.signals.signals_data_service import fetch_scanner_signals_with_latest_data

    symbol_id = add_symbol(EQUITY, "AAA")
    db(
        "INSERT INTO scanner_signals (asset_type, scanner_name, scanner_bias, symbol_id, symbol, "
        "signal_timeframe, signal_close, signal_date) VALUES (%s,%s,%s,%s,%s,%s,%s, CURRENT_DATE - 30)",
        _signal(symbol_id),
    )
    # An old signal is returned too: the page's "All" period needs it.
    db(
        "INSERT INTO scanner_signals (asset_type, scanner_name, scanner_bias, symbol_id, symbol, "
        "signal_timeframe, signal_close, signal_date) VALUES (%s,%s,%s,%s,%s,%s,%s, CURRENT_DATE - 400)",
        _signal(symbol_id),
    )
    # More calls than either pool holds: a leaked connection would exhaust it.
    for _ in range(25):
        signals = fetch_scanner_signals_with_latest_data(EQUITY)
    assert len(signals) == 2
    assert {"daily_sma_20", "daily_sma_50"} <= set(signals.columns)
    [(latest,)] = db(
        f"SELECT close FROM {EQUITY}_price WHERE symbol_id = %s AND timeframe = '1d' "
        "ORDER BY date DESC LIMIT 1", (symbol_id,),
    )
    assert signals["daily_close"].iloc[0] == latest


def test_symbol_search_paging_and_wildcards(db, add_symbol):
    from services.symbol.symbol_query_service import get_directory_overview, get_symbol_page

    for number in range(30):
        add_symbol(EQUITY, f"SYM{number:02d}", bars=0)
    add_symbol(EQUITY, "M&M_FIN", "100% Finance", exchange="BSE", bars=0)
    page = get_symbol_page(EQUITY, page=2, page_size=25)
    assert (page["total_records"], page["total_pages"], len(page["records"])) == (31, 2, 6)
    assert get_symbol_page(EQUITY, page=9, page_size=25)["total_records"] == 31
    assert [r["symbol"] for r in get_symbol_page(EQUITY, search="0% f")["records"]] == ["M&M_FIN"]
    assert get_symbol_page(EQUITY, search="_")["total_records"] == 1
    assert get_symbol_page(EQUITY, search="'; DROP TABLE x")["total_records"] == 0
    assert get_symbol_page(EQUITY, exchange="BSE", status="Active")["total_records"] == 1
    overview = get_directory_overview(EQUITY)
    assert (overview["total"], overview["exchanges"], overview["sectors"]) == (31, ["BSE", "NSE"], [])


def test_price_history_window_and_columns(db, add_symbol):
    from services.market.price_history_service import (
        fetch_price_history,
        fetch_price_history_around,
    )

    symbol_id = add_symbol(EQUITY, "AAA")
    history = fetch_price_history(EQUITY, symbol_id, bars=10, indicators=("rsi_9",))
    assert list(history.columns) == ["date", "open", "high", "low", "close", "volume", "deliv_per", "rsi_9"]
    assert len(history) == 10
    assert history["date"].is_monotonic_increasing
    window = fetch_price_history_around(EQUITY, symbol_id, "1d", "2026-06-01", days=7)
    assert window["date"].between("2026-05-25", "2026-06-08").all()
    with pytest.raises(ValueError, match="Unknown indicator"):
        fetch_price_history(EQUITY, symbol_id, indicators=("rsi_9; --",))


def test_symbol_import_replaces_dependents(db, add_symbol):
    from database.connection import get_db_connection_cm
    from services.symbol.symbol_service import refresh_one_symbol_table

    kept = add_symbol(EQUITY, "AAA", "Old name")
    sheet = pd.DataFrame({
        "Symbol": ["AAA", "BBB"], "Name": ["New name", None],
        "Series": ["EQ", "EQ"], "Exchange": ["NSE", "NSE"],
    })
    with get_db_connection_cm() as conn:
        assert refresh_one_symbol_table(EQUITY, sheet, conn) == 2
    assert db(f"SELECT symbol_id, name FROM {EQUITY}_symbols WHERE symbol = 'AAA'") == [(kept, "New name")]
    assert db(f"SELECT COUNT(*) FROM {EQUITY}_price") == [(0,)]


def test_profile_refresh_keeps_values_yahoo_omits(db, add_symbol, monkeypatch):
    from database.equity.symbols_info import SYMBOL_INFO_COLUMNS
    from services.symbol import symbol_service

    symbol_id = add_symbol(EQUITY, "AAA", bars=0)
    db(
        f'INSERT INTO {EQUITY}_symbols_info (symbol_id, sector, "marketCap") VALUES (%s, %s, %s)',
        (symbol_id, "Energy", 1),
    )
    info = dict.fromkeys(SYMBOL_INFO_COLUMNS) | {"marketCap": 9_007_199_254_740_993}
    monkeypatch.setattr(symbol_service, "YAHOO_INFO_DELAY", 0)
    monkeypatch.setattr(symbol_service, "fetch_one_symbol_info", lambda *_: info)
    assert symbol_service.refresh_yahoo_symbol_info()["success"] == 1
    assert db(f'SELECT sector, "marketCap" FROM {EQUITY}_symbols_info') == [
        ("Energy", 9_007_199_254_740_993)
    ]


def test_future_flags_roll_back_when_nothing_matches(db, add_symbol):
    from services.nse.nse_future_service import update_india_equity_future_flags

    add_symbol(EQUITY, "AAA", bars=0)
    add_symbol(EQUITY, "BBB", bars=0)
    assert update_india_equity_future_flags(pd.DataFrame({"SYMBOL": [" aaa "]})) == 1
    with pytest.raises(ValueError, match="No NSE F&O symbols matched"):
        update_india_equity_future_flags(pd.DataFrame({"SYMBOL": ["ZZZ"]}))
    assert db(f"SELECT symbol FROM {EQUITY}_symbols WHERE is_future") == [("AAA",)]


def test_monthly_returns_leave_missing_months_blank(db, add_symbol):
    from services.nse.nse_overview_service import get_index_monthly_returns

    add_symbol(NSE_INDEX, "Nifty 50", bars=30)
    table = get_index_monthly_returns("Nifty 50")
    assert table.loc[2026].notna().sum() == 1  # November is the base month
    assert pd.notna(table.loc[2026, "Dec"])


def test_price_tables_have_bhavdata_columns_defaulting_to_zero(db, add_symbol):
    from config.db_config import ASSET_KEYS, asset_tables

    columns = ("ttl_trd_qnty", "turnover_lacs", "no_of_trades", "deliv_qty", "deliv_per")
    for key in ASSET_KEYS:
        found = db(
            "SELECT column_name, column_default FROM information_schema.columns "
            "WHERE table_name = %s AND column_name = ANY(%s)",
            (asset_tables(key)["price"], list(columns)),
        )
        assert {name: float(default) for name, default in found} == dict.fromkeys(columns, 0), key
    add_symbol(EQUITY, "AAA", bars=3)
    rows = db(f"SELECT {', '.join(columns)} FROM {EQUITY}_price WHERE timeframe = '1d'")
    assert rows == [(0, 0, 0, 0, 0)] * 3


# Eight flat weeks, then a signal week in the first week of 2026.
_WEEK = {
    "close": 100.0, "low": 95.0, "pct_price_change": 0.0, "sma_20": 90.0, "sma_50": 80.0,
    "sma_100": 80.0, "sma_200": 80.0, "rsi_3": 40.0, "rsi_9": 40.0, "ema_rsi_9_3": 40.0,
    "wma_rsi_9_21": 40.0, "obv": 1.0, "obv_sma_13": 5.0, "obv_sma_21": 99.0,
}
_SIGNAL_WEEK = _WEEK | {
    "close": 101.0, "low": 95.0, "pct_price_change": 9.99, "sma_20": 91.0, "rsi_3": 70.0,
    "rsi_9": 60.0, "ema_rsi_9_3": 55.0, "wma_rsi_9_21": 50.0, "obv": 10.0, "obv_sma_13": 9.0,
}


def test_weekly_long_rules_and_year_boundary(db, add_symbol):
    from services.scanners.weekly_long.weekly_long_data_engine import weekly_long_data_engine

    symbol_id = add_symbol(EQUITY, "AAA", bars=0)
    price_columns = ("close", "low", "pct_price_change")
    weeks = pd.date_range("2025-11-10", periods=9, freq="W-MON")
    for number, day in enumerate(weeks):
        row = _SIGNAL_WEEK if number == 8 else _WEEK
        for table, columns in (
            (f"{EQUITY}_price", price_columns),
            (f"{EQUITY}_indicators", tuple(c for c in row if c not in price_columns)),
        ):
            db(
                f"INSERT INTO {table} (symbol_id, timeframe, date, {', '.join(columns)}) "
                f"VALUES (%s, '1wk', %s, {', '.join(['%s'] * len(columns))})",
                (symbol_id, day.date(), *(row[c] for c in columns)),
            )

    def scan():
        return weekly_long_data_engine(EQUITY, "2026-01-01", "2026-12-31")

    found = scan()
    assert len(found) == 1
    assert (found["close_1w_ago"].iloc[0], found["min_low_4w_ago"].iloc[0]) == (100, 95)
    assert found["signal_obv_sma_13"].iloc[0] == 9

    breaking = {
        "low": 96, "close": 99.5, "sma_20": 90, "rsi_3": 60, "rsi_9": 55, "ema_rsi_9_3": 50,
        "obv": 9, "pct_price_change": 10, "sma_50": 101, "sma_100": 101, "sma_200": 101,
    }
    signal_date = weeks[8].date()
    for column, value in breaking.items():
        table = f"{EQUITY}_price" if column in price_columns else f"{EQUITY}_indicators"
        update = f"UPDATE {table} SET {column} = %s WHERE symbol_id = %s AND date = %s"
        db(update, (value, symbol_id, signal_date))
        assert scan().empty, column
        db(update, (_SIGNAL_WEEK[column], symbol_id, signal_date))


def test_momentum_long_rules(db, add_symbol):
    from services.scanners.momentum_long.momentum_long_data_engine import data_engine

    symbol_id = add_symbol(EQUITY, "AAA", bars=0)
    price_columns = ("close", "pct_price_change")
    averages = dict.fromkeys(("sma_20", "sma_50", "sma_100", "sma_200"), 90.0)
    # The previous bar is in 2025, the signal in 2026.
    previous = averages | {
        "close": 100.0, "pct_price_change": 0.0, "rsi_9": 40.0, "wma_rsi_9_21": 41.0,
        "obv": 1.0, "obv_sma_13": 5.0,
    }
    signal = averages | {
        "close": 100.0, "pct_price_change": 9.99, "rsi_9": 51.0, "wma_rsi_9_21": 50.0,
        "obv": 10.0, "obv_sma_13": 9.0,
    }
    weeks = {"2025-12-29": previous, "2026-01-05": signal}
    for day, row in weeks.items():
        for table, columns in (
            (f"{EQUITY}_price", price_columns),
            (f"{EQUITY}_indicators", tuple(c for c in row if c not in price_columns)),
        ):
            db(
                f"INSERT INTO {table} (symbol_id, timeframe, date, {', '.join(columns)}) "
                f"VALUES (%s, '1wk', %s, {', '.join(['%s'] * len(columns))})",
                (symbol_id, day, *(row[c] for c in columns)),
            )

    def scan():
        return data_engine(EQUITY, "2026-01-01", "2026-12-31")

    found = scan()
    assert len(found) == 1
    assert found["previous_rsi_9"].iloc[0] == 40

    for day, column, value in (
        ("2025-12-29", "rsi_9", 41), ("2026-01-05", "rsi_9", 50),
        ("2026-01-05", "wma_rsi_9_21", 29), ("2026-01-05", "obv", 9),
        ("2026-01-05", "pct_price_change", 10), ("2026-01-05", "close", 89),
        ("2026-01-05", "sma_50", 100), ("2026-01-05", "sma_100", 100),
        ("2026-01-05", "sma_200", 100),
    ):
        table = f"{EQUITY}_price" if column in price_columns else f"{EQUITY}_indicators"
        update = f"UPDATE {table} SET {column} = %s WHERE symbol_id = %s AND date = %s"
        db(update, (value, symbol_id, day))
        assert scan().empty, column
        db(update, (weeks[day][column], symbol_id, day))
