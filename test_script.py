import pandas as pd
import requests
from io import StringIO

url = (
    "https://www.nseindia.in/static/"
    "products-services/equity-derivatives-list-underlyings-information"
)

headers = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "text/html,application/xhtml+xml",
    "Referer": "https://www.nseindia.in/",
}

response = requests.get(url, headers=headers, timeout=30)
response.raise_for_status()

tables = pd.read_html(StringIO(response.text))

# Identify the table containing individual securities
df = next(
    table for table in tables
    if {"UNDERLYING", "SYMBOL"}.issubset(
        {str(col).strip().upper() for col in table.columns}
    )
)

# Standardize column names
df.columns = [str(col).strip().upper() for col in df.columns]

# Keep required columns
df = df[["UNDERLYING", "SYMBOL"]].copy()

# Clean values
for col in ["UNDERLYING", "SYMBOL"]:
    df[col] = (
        df[col]
        .astype("string")
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
    )

# Remove blank and null records
df = df.dropna(subset=["UNDERLYING", "SYMBOL"])

df = df[
    (df["UNDERLYING"] != "") &
    (df["SYMBOL"] != "")
]

# Remove all NIFTY-related records
df = df[
    ~df["UNDERLYING"].str.contains("NIFTY", case=False, na=False) &
    ~df["SYMBOL"].str.contains("NIFTY", case=False, na=False)
]

# Remove duplicates
df = (
    df.drop_duplicates(subset=["SYMBOL"])
      .sort_values("SYMBOL")
      .reset_index(drop=True)
)

# Display complete DataFrame
print(df.to_string(index=False))

print(f"\nTotal F&O Equity Securities: {len(df)}")

# Export
df.to_csv("nse_fo_individual_securities.csv", index=False)