
import yfinance as yf
import pandas as pd

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

SYMBOL = "^NSEI"
INTERVAL = "1d"
START_DATE = "2025-01-01"

# --------------------------------------------------
# DOWNLOAD DAILY DATA
# --------------------------------------------------

print("=" * 70)
print("YAHOO FINANCE DAILY DATA TEST")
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
    # NORMALIZE DATAFRAME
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
    # DISPLAY LATEST 15 DAILY RECORDS
    # --------------------------------------------------

    print("\nLATEST 15 DAILY RECORDS")
    print("-" * 70)

    print(
        df.tail(15).to_string(index=False)
    )

    # --------------------------------------------------
    # LATEST DAILY CANDLE
    # --------------------------------------------------

    latest = df.iloc[-1]

    print("\nLATEST DAILY CANDLE")
    print("-" * 70)

    print(f"Date     : {latest['Date']}")
    print(f"Open     : {latest['Open']}")
    print(f"High     : {latest['High']}")
    print(f"Low      : {latest['Low']}")
    print(f"Close    : {latest['Close']}")
    print(f"Adj Close: {latest['Adj Close']}")
    print(f"Volume   : {latest['Volume']}")

    # --------------------------------------------------
    # DATA VALIDATION
    # --------------------------------------------------

    print("\nDATA VALIDATION")
    print("-" * 70)

    print(f"Total daily records : {len(df)}")
    print(f"First date          : {df['Date'].min()}")
    print(f"Last date           : {df['Date'].max()}")
    print(f"Missing Close       : {df['Close'].isna().sum()}")

    print("\nSUCCESS: Yahoo daily download completed.")

except Exception as e:

    print("\nYAHOO DOWNLOAD FAILED")
    print(str(e))
