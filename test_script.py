
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

SYMBOL = "^NSEI"
INTERVAL = "1wk"
START_DATE = "2025-01-01"

# --------------------------------------------------
# DOWNLOAD WEEKLY DATA
# --------------------------------------------------

print("=" * 70)
print("YAHOO FINANCE WEEKLY DATA TEST")
print("=" * 70)

print(f"Symbol   : {SYMBOL}")
print(f"Interval : {INTERVAL}")
print(f"Start    : {START_DATE}")

ticker = yf.Ticker(SYMBOL)

try:

    df = ticker.history(
        start=START_DATE,
        interval=INTERVAL,
        auto_adjust=False,
        actions=False,
        repair=False,
        keepna=True,
        timeout=30
    )

    if df is None or df.empty:

        print("\nERROR: Yahoo returned empty data.")
        raise SystemExit(1)

    # --------------------------------------------------
    # NORMALIZE
    # --------------------------------------------------

    df = df.reset_index()

    print("\nDATAFRAME COLUMNS:")
    print(df.columns.tolist())

    date_column = next(
        (
            col for col in df.columns
            if str(col).lower() in ("date", "datetime")
        ),
        None
    )

    if date_column is None:
        raise ValueError("Date column not found")

    df.rename(
        columns={date_column: "Date"},
        inplace=True
    )

    # --------------------------------------------------
    # DISPLAY LATEST DATA
    # --------------------------------------------------

    print("\nLATEST 15 WEEKLY RECORDS")
    print("-" * 70)

    print(
        df.tail(15).to_string(index=False)
    )

    # --------------------------------------------------
    # LATEST WEEK
    # --------------------------------------------------

    latest = df.iloc[-1]

    print("\nLATEST WEEKLY CANDLE")
    print("-" * 70)

    print(f"Date   : {latest['Date']}")
    print(f"Open   : {latest['Open']}")
    print(f"High   : {latest['High']}")
    print(f"Low    : {latest['Low']}")
    print(f"Close  : {latest['Close']}")
    print(f"Volume : {latest['Volume']}")

    # --------------------------------------------------
    # DATA VALIDATION
    # --------------------------------------------------

    print("\nDATA VALIDATION")
    print("-" * 70)

    print(f"Total weekly records : {len(df)}")
    print(f"First date           : {df['Date'].min()}")
    print(f"Last date            : {df['Date'].max()}")
    print(f"Missing Close values : {df['Close'].isna().sum()}")

    print("\nSUCCESS: Yahoo weekly download completed.")

    # --------------------------------------------------
    # SAVE CSV
    # --------------------------------------------------

    filename = "nifty_weekly_test.csv"

    df.to_csv(
        filename,
        index=False
    )

    print(f"\nCSV saved: {filename}")

except Exception as e:

    print("\nYAHOO DOWNLOAD FAILED")
    print(str(e))

