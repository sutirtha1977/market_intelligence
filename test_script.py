import yfinance as yf


def format_billions(val):
    return f"{val / 1e9:.2f}B" if val is not None else "N/A"


def format_pct(val):
    return f"{val * 100:.2f}%" if val is not None else "N/A"


symbol = "ICICIGI.NS"  # Replace with your target ticker
ticker = yf.Ticker(symbol)
info = ticker.info or {}

# 1. Extract raw values from .info
shares_out = info.get("sharesOutstanding")
implied_shares = info.get("impliedSharesOutstanding")
float_shares = info.get("floatShares")
insiders_pct = info.get("heldPercentInsiders")
institutions_pct = info.get("heldPercentInstitutions")

# 2. Fallback to major_holders if ownership percentages are missing in .info
if insiders_pct is None or institutions_pct is None:
    mh = ticker.major_holders
    if mh is not None and not mh.empty:
        # Newer yfinance versions use index labels in mh['Value']
        if "Value" in mh.columns:
            insiders_pct = insiders_pct or mh.loc[
                mh.index == "insidersPercentHeld", "Value"
            ].squeeze()
            institutions_pct = institutions_pct or mh.loc[
                mh.index == "institutionsPercentHeld", "Value"
            ].squeeze()

# 3. Display formatted results matching Yahoo Finance Statistics
stats = {
    "Shares Outstanding": format_billions(shares_out),
    "Implied Shares Outstanding": format_billions(implied_shares),
    "Float": format_billions(float_shares),
    "% Held by Insiders": format_pct(insiders_pct),
    "% Held by Institutions": format_pct(institutions_pct),
}

for label, value in stats.items():
    print(f"{label:<28} {value}")
