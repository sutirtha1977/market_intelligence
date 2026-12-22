"""
Post-scanner BUY-date analysis.

Run:
    python test_script.py

The script:
  * reads weekly scanner signals for a selected year;
  * resolves price/indicator tables from ASSET_TABLE_CONFIG;
  * analyses only from the next calendar week through signal_date + 60 days;
  * combines completed weekly structure with daily entry conditions;
  * exports one row per distinct BUY opportunity to scanner_buy_dates_<year>.csv.

Expected price/indicator columns:
    symbol_id, date, timeframe, open, high, low, close
Indicator columns:
    symbol_id, date, timeframe, sma_20, obv, obv_sma_21
Optional TradingView column (if present):
    tv_buy_signal

IMPORTANT DATA CONVENTION:
    WEEKLY_DATE_IS_CLOSE_DATE=True assumes a weekly row's `date` is the
    date on which that weekly candle completed. If your database stores the
    week-start date instead, change this setting and adapt the weekly-date
    completion logic before relying on the results.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
from sqlalchemy import text

from database.connection import get_engine
from config.db_config import ASSET_TABLE_CONFIG


# ---------------------------- USER SETTINGS ----------------------------

ANALYSIS_DAYS = 60
WEEKLY_TIMEFRAME = "1wk"
DAILY_TIMEFRAME = "1d"

# True when weekly `date` is the candle's completion/session date (e.g. Friday).
WEEKLY_DATE_IS_CLOSE_DATE = True

# Daily close must be within this percentage of weekly SMA20 to qualify as
# "near weekly SMA20". 2% is the agreed threshold.
WEEKLY_SMA_PROXIMITY_PCT = 2.0

# Avoid treating an oversized daily candle as a normal entry.
OVERSIZED_CANDLE_PCT = 10.0

OUTPUT_PREFIX = "scanner_buy_dates"


# ---------------------------- SMALL HELPERS ----------------------------

def _safe_table_name(name: str) -> str:
    """Only allow simple SQL identifiers from the trusted table configuration."""
    if not name or not name.replace("_", "").isalnum():
        raise ValueError(f"Unsafe table name in ASSET_TABLE_CONFIG: {name!r}")
    return f'public."{name}"'


def _next_week_start(signal_date: date) -> date:
    """Monday of the calendar week immediately after the signal date's week."""
    days_until_next_monday = 7 - signal_date.weekday()
    return signal_date + timedelta(days=days_until_next_monday)


def _as_bool(value: Any) -> bool:
    if pd.isna(value):
        return False
    return bool(value)


def _near_weekly_sma(price: float, sma: float) -> bool:
    if pd.isna(price) or pd.isna(sma) or sma == 0:
        return False
    return abs(price - sma) / abs(sma) * 100.0 <= WEEKLY_SMA_PROXIMITY_PCT


def _read_symbol_data(
    engine,
    table_name: str,
    symbol_id: int,
    start_date: date,
    end_date: date,
    timeframe: str,
) -> pd.DataFrame:
    table = _safe_table_name(table_name)
    query = text(f"""
        SELECT *
        FROM {table}
        WHERE symbol_id = :symbol_id
          AND timeframe = :timeframe
          AND date >= :start_date
          AND date <= :end_date
        ORDER BY date
    """)
    df = pd.read_sql_query(
        query,
        con=engine,
        params={
            "symbol_id": symbol_id,
            "timeframe": timeframe,
            "start_date": start_date,
            "end_date": end_date,
        },
    )
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def _merge_price_indicators(
    price_df: pd.DataFrame,
    indicator_df: pd.DataFrame,
) -> pd.DataFrame:
    if price_df.empty:
        return price_df.copy()

    # Keep price fields authoritative and add indicator fields by symbol/date/timeframe.
    keys = ["symbol_id", "date", "timeframe"]
    if indicator_df.empty:
        merged = price_df.copy()
    else:
        indicator_cols = [
            c for c in indicator_df.columns
            if c not in price_df.columns or c in keys
        ]
        merged = price_df.merge(
            indicator_df[indicator_cols],
            on=keys,
            how="left",
            suffixes=("", "_ind"),
        )

    required = ["open", "high", "low", "close"]
    missing = [c for c in required if c not in merged.columns]
    if missing:
        raise ValueError(
            f"Price table is missing required columns {missing}. "
            "Update the SELECT/column mapping for your schema."
        )

    for col in ("sma_20", "obv", "obv_sma_21"):
        if col not in merged.columns:
            merged[col] = pd.NA

    return merged.sort_values("date").reset_index(drop=True)


def _weekly_bar_is_completed(weekly_row: pd.Series, daily_date: date) -> bool:
    # With close-date storage, the weekly bar is usable on/after its date.
    # This prevents using an in-progress weekly candle for a daily decision.
    if WEEKLY_DATE_IS_CLOSE_DATE:
        return weekly_row["date"] <= daily_date

    # If weekly dates are week-start labels, the candle is considered complete
    # only after the Friday of that calendar week.
    week_end = weekly_row["date"] + timedelta(days=4)
    return week_end <= daily_date


def _latest_completed_week(
    weekly_df: pd.DataFrame,
    daily_date: date,
) -> pd.Series | None:
    eligible = weekly_df[
        weekly_df.apply(
            lambda row: _weekly_bar_is_completed(row, daily_date),
            axis=1,
        )
    ]
    if eligible.empty:
        return None
    return eligible.iloc[-1]


def _classify_buy_dates(
    signal: pd.Series,
    weekly: pd.DataFrame,
    daily: pd.DataFrame,
    analysis_end: date,
) -> list[dict[str, Any]]:
    """
    Return distinct BUY opportunities for one scanner signal.

    Weekly conditions are taken only from completed weekly candles.
    Daily candles determine the entry date. A new BUY is allowed after the
    prior setup becomes inactive (daily close below daily SMA20).
    """
    if weekly.empty or daily.empty:
        return []

    signal_high = signal.get("signal_high")
    signal_low = signal.get("signal_low")
    signal_week_sma20 = signal.get("signal_sma_20")

    if pd.isna(signal_high) or pd.isna(signal_low):
        return []

    # Weekly state flags are built chronologically from candles after the signal.
    seen_high_breakout = False
    seen_low_breakdown = False
    seen_recovery = False
    seen_weekly_pullback = False

    weekly_state_by_date: dict[date, dict[str, bool]] = {}
    for _, w in weekly.sort_values("date").iterrows():
        w_high = w.get("high")
        w_low = w.get("low")
        w_close = w.get("close")
        w_sma = w.get("sma_20")

        if pd.notna(w_high) and w_high > signal_high:
            seen_high_breakout = True
        if pd.notna(w_low) and w_low < signal_low:
            seen_low_breakdown = True

        # Pullback near weekly SMA after a breakout.
        if (
            seen_high_breakout
            and pd.notna(w_low)
            and pd.notna(w_sma)
            and _near_weekly_sma(float(w_low), float(w_sma))
        ):
            seen_weekly_pullback = True

        # Recovery after signal-week-low breakdown:
        # completed weekly close back in signal range and above weekly SMA20.
        if (
            seen_low_breakdown
            and pd.notna(w_close)
            and pd.notna(w_sma)
            and signal_low <= w_close <= signal_high
            and w_close > w_sma
        ):
            seen_recovery = True

        weekly_state_by_date[w["date"]] = {
            "high_breakout": seen_high_breakout,
            "low_breakdown": seen_low_breakdown,
            "recovery": seen_recovery,
            "weekly_pullback": seen_weekly_pullback,
            "weekly_close_above_signal_high": bool(
                pd.notna(w_close) and w_close > signal_high
            ),
            "weekly_in_consolidation": bool(
                pd.notna(w_close)
                and pd.notna(signal_week_sma20)
                and signal_week_sma20 <= w_close <= signal_high
            ),
        }

    results: list[dict[str, Any]] = []
    active_setup = False
    last_buy_date: date | None = None
    daily_rows = daily.sort_values("date").reset_index(drop=True)

    for i, d in daily_rows.iterrows():
        d_date = d["date"]
        if d_date > analysis_end:
            break

        w = _latest_completed_week(weekly, d_date)
        if w is None:
            continue

        state = weekly_state_by_date.get(w["date"])
        if state is None:
            continue

        d_close = d.get("close")
        d_open = d.get("open")
        d_high = d.get("high")
        d_low = d.get("low")
        d_sma = d.get("sma_20")
        obv = d.get("obv")
        obv_ma = d.get("obv_sma_21")

        if pd.isna(d_close) or pd.isna(d_sma):
            continue

        # A close below daily SMA20 ends the active run, allowing a later
        # distinct BUY opportunity if the setup re-forms.
        if d_close <= d_sma:
            active_setup = False
            continue

        # Require two consecutive daily closes above SMA20 by default.
        two_day_sma_confirmation = False
        if i >= 1:
            prev = daily_rows.iloc[i - 1]
            two_day_sma_confirmation = (
                pd.notna(prev.get("close"))
                and pd.notna(prev.get("sma_20"))
                and prev["close"] > prev["sma_20"]
                and d_close > d_sma
            )

        # Recovery exception: first close above SMA20 plus upward confirmation.
        recovery_one_day_confirmation = False
        if i >= 1:
            prev = daily_rows.iloc[i - 1]
            recovery_one_day_confirmation = (
                d_close > d_sma
                and pd.notna(prev.get("high"))
                and d_close > prev["high"]
            )

        if not (two_day_sma_confirmation or recovery_one_day_confirmation):
            continue

        obv_confirmed = (
            pd.notna(obv) and pd.notna(obv_ma) and obv > obv_ma
        )

        prev_daily_high = (
            daily_rows.iloc[i - 1].get("high") if i >= 1 else pd.NA
        )
        upward_move = (
            pd.notna(prev_daily_high) and pd.notna(d_close)
            and d_close > prev_daily_high
        )

        near_weekly_sma = (
            pd.notna(d_low)
            and pd.notna(w.get("sma_20"))
            and _near_weekly_sma(float(d_low), float(w["sma_20"]))
        )

        gap_breakout = (
            pd.notna(d_open)
            and d_open > signal_high
            and (i == 0 or daily_rows.iloc[i - 1]["close"] <= signal_high)
        )

        # Avoid normal entries on an oversized daily candle (>10%).
        candle_pct = (
            (float(d_close) - float(d_open)) / float(d_open) * 100.0
            if pd.notna(d_open) and d_open not in (0, None)
            else 0.0
        )
        if candle_pct > OVERSIZED_CANDLE_PCT:
            continue

        tv_buy = False
        for tv_col in ("tv_buy_signal", "tradingview_buy_signal", "buy_signal"):
            if tv_col in d.index and _as_bool(d.get(tv_col)):
                tv_buy = True
                break

        classification = None

        # Priority 1: breakout followed by weekly SMA pullback.
        if (
            state["high_breakout"]
            and state["weekly_pullback"]
            and near_weekly_sma
            and obv_confirmed
            and upward_move
        ):
            classification = "STRONG BUY - BREAKOUT PULLBACK"

        # Priority 2: recovery after signal-week-low breakdown.
        elif (
            state["low_breakdown"]
            and state["recovery"]
            and (two_day_sma_confirmation or recovery_one_day_confirmation)
        ):
            classification = (
                "BUY - LOW BREAKDOWN RECOVERY WITH TV CONFIRMATION"
                if tv_buy
                else "BUY - LOW BREAKDOWN RECOVERY"
            )

        # Priority 3: direct breakout and daily confirmation.
        elif (
            state["high_breakout"]
            and (state["weekly_close_above_signal_high"] or d_close > signal_high)
            and two_day_sma_confirmation
        ):
            classification = "BUY - DIRECT BREAKOUT"

        # Priority 4: consolidation between signal high and weekly SMA20.
        elif (
            state["weekly_in_consolidation"]
            and two_day_sma_confirmation
            and upward_move
        ):
            classification = (
                "BUY - CONSOLIDATION WITH TV CONFIRMATION"
                if tv_buy
                else "BUY - RANGE CONSOLIDATION"
            )

        # Gap breakout is marked separately because the observation flags it
        # as a higher-risk entry.
        if classification and gap_breakout:
            classification = "RISKY BUY - GAP BREAKOUT"

        # Signal-week TV BUY: subsequent daily SMA20 confirmation.
        if (
            classification is None
            and tv_buy
            and two_day_sma_confirmation
            and d_close > signal_low
        ):
            classification = "BUY - TV SIGNAL FOLLOW-THROUGH"

        if classification is None:
            continue

        # Prevent duplicate rows while the same bullish move remains active.
        # A later close below daily SMA20 resets active_setup.
        if active_setup:
            continue

        results.append({
            "Symbol": signal["symbol"],
            "Signal Date": signal["signal_date"],
            "BUY Date": d_date,
            "BUY Classification": classification,
        })
        active_setup = True
        last_buy_date = d_date

    return results


# ---------------------------- MAIN ANALYSIS ----------------------------

def analyse_scanner_signals_for_year(year: int) -> pd.DataFrame:
    if isinstance(year, bool) or not isinstance(year, int):
        raise TypeError("year must be an integer")
    if not 1 <= year <= 9998:
        raise ValueError("year must be between 1 and 9998")

    engine = get_engine()

    signals_query = text("""
        SELECT *
        FROM public.scanner_signals
        WHERE signal_date >= :year_start
          AND signal_date < :year_end
          AND signal_timeframe IN ('1wk', '1w', 'weekly')
        ORDER BY signal_date, asset_type, scanner_name, symbol
    """)

    signals = pd.read_sql_query(
        signals_query,
        con=engine,
        params={
            "year_start": date(year, 1, 1),
            "year_end": date(year + 1, 1, 1),
        },
    )

    if signals.empty:
        print(f"No weekly scanner signals found for {year}.")
        return pd.DataFrame(
            columns=["Symbol", "Signal Date", "BUY Date", "BUY Classification"]
        )

    signals["signal_date"] = pd.to_datetime(signals["signal_date"]).dt.date
    all_buy_rows: list[dict[str, Any]] = []

    for _, signal in signals.iterrows():
        asset_type = signal["asset_type"]
        symbol_id = int(signal["symbol_id"])

        if asset_type not in ASSET_TABLE_CONFIG:
            print(f"Skipping {signal['symbol']}: unknown asset_type {asset_type!r}")
            continue

        asset_cfg = ASSET_TABLE_CONFIG[asset_type]
        if "price" not in asset_cfg or "indicator" not in asset_cfg:
            print(f"Skipping {signal['symbol']}: price/indicator mapping missing")
            continue

        start_date = _next_week_start(signal["signal_date"])
        end_date = signal["signal_date"] + timedelta(days=ANALYSIS_DAYS)

        if start_date > end_date:
            continue

        price_table = asset_cfg["price"]
        indicator_table = asset_cfg["indicator"]

        weekly_price = _read_symbol_data(
            engine, price_table, symbol_id, start_date, end_date, WEEKLY_TIMEFRAME
        )
        weekly_ind = _read_symbol_data(
            engine, indicator_table, symbol_id, start_date, end_date, WEEKLY_TIMEFRAME
        )
        daily_price = _read_symbol_data(
            engine, price_table, symbol_id, start_date, end_date, DAILY_TIMEFRAME
        )
        daily_ind = _read_symbol_data(
            engine, indicator_table, symbol_id, start_date, end_date, DAILY_TIMEFRAME
        )

        weekly = _merge_price_indicators(weekly_price, weekly_ind)
        daily = _merge_price_indicators(daily_price, daily_ind)

        # Include a weekly SMA20 reference from the scanner row if the weekly
        # indicator history lacks SMA20 (the signal row itself is the reference).
        if "sma_20" not in weekly.columns:
            weekly["sma_20"] = pd.NA

        buy_rows = _classify_buy_dates(
            signal=signal,
            weekly=weekly,
            daily=daily,
            analysis_end=end_date,
        )
        all_buy_rows.extend(buy_rows)

    output = pd.DataFrame(
        all_buy_rows,
        columns=["Symbol", "Signal Date", "BUY Date", "BUY Classification"],
    )

    if not output.empty:
        output = output.sort_values(
            ["Signal Date", "Symbol", "BUY Date", "BUY Classification"]
        ).reset_index(drop=True)

    output_file = f"{OUTPUT_PREFIX}_{year}.csv"
    output.to_csv(output_file, index=False, date_format="%Y-%m-%d")

    print(f"\nWeekly scanner signals analysed: {len(signals)}")
    print(f"BUY opportunities found: {len(output)}")
    print(f"CSV exported: {output_file}")
    if output.empty:
        print("No qualifying BUY opportunities were found.")
    else:
        print(output.to_string(index=False))

    return output


def main() -> None:
    year_text = input("Enter the scanner signal year: ").strip()
    try:
        year = int(year_text)
    except ValueError as exc:
        raise SystemExit("Enter a valid integer year.") from exc

    analyse_scanner_signals_for_year(year)


if __name__ == "__main__":
    main()
