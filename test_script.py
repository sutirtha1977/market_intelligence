import yfinance as yf
import pandas as pd
import json

# Initialize the stock object
ticker_symbol = "HAL.NS"
stock = yf.Ticker(ticker_symbol)

print(f"=== FETCHING ALL AVAILABLE DATA FOR {ticker_symbol} ===\n")

# 1. FETCH ALL METADATA AND FUNDAMENTALS (.info)
# This dictionary contains 100+ structural, financial, and valuation fields
stock_info = stock.info

print("--- 1. ALL AVAILABLE '.info' DICTIONARY KEYS ---")
print(f"Total metadata fields found: {len(stock_info)}")
# Pretty print the dictionary so you can see every single key-value pair
print(json.dumps(stock_info, indent=4, default=str))
print("\n" + "="*50 + "\n")


# 2. FETCH HISTORICAL PRICE DATA
# Returns a Pandas DataFrame with Open, High, Low, Close, Volume, Dividends, Stock Splits
print("--- 2. HISTORICAL PRICE DATA (Sample) ---")
historical_prices = stock.history(period="1mo") # Options: 1d, 5d, 1mo, 6mo, 1y, 5y, max
print(historical_prices.tail(5))
print("\n" + "="*50 + "\n")


# 3. FETCH INCOME STATEMENTS (Profit & Loss Account)
print("--- 3. ANNUAL & QUARTERLY INCOME STATEMENTS (Sample) ---")
print("\n[Annual Income Statement Columns]:")
print(stock.financials.index.tolist())
print("\n[Quarterly Income Statement Columns]:")
print(stock.quarterly_financials.index.tolist())
print("\n" + "="*50 + "\n")


# 4. FETCH BALANCE SHEET DATA
print("--- 4. ANNUAL & QUARTERLY BALANCE SHEETS (Sample) ---")
print("\n[Annual Balance Sheet Columns]:")
print(stock.balance_sheet.index.tolist())
print("\n[Quarterly Balance Sheet Columns]:")
print(stock.quarterly_balance_sheet.index.tolist())
print("\n" + "="*50 + "\n")


# 5. FETCH CASH FLOW STATEMENTS
print("--- 5. ANNUAL & QUARTERLY CASH FLOW STATEMENTS (Sample) ---")
print("\n[Annual Cash Flow Columns]:")
print(stock.cashflow.index.tolist())
print("\n" + "="*50 + "\n")


# 6. FETCH CORPORATE ACTIONS & UNUSUAL DATA POINTS
print("--- 6. EXTRA STOCK CORPORATE DATA ---")
print("\n[Dividends and Stock Splits History]:")
print(stock.actions.tail(5))

print("\n[Upcoming Earnings Dates / Past Earnings History]:")
try:
    print(stock.calendar)
except Exception:
    print("Calendar data not available for this ticker.")

print("\n[Analyst Price Targets & Recommendations]:")
try:
    print(stock.recommendations.tail(5))
except Exception:
    print("Recommendations data not available for this ticker.")
