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

df.columns = [str(col).strip().upper() for col in df.columns]

# Keep only the required columns
df = df[["UNDERLYING", "SYMBOL"]].copy()

df["UNDERLYING"] = df["UNDERLYING"].astype(str).str.strip()
df["SYMBOL"] = df["SYMBOL"].astype(str).str.strip()

df = df.drop_duplicates(subset=["SYMBOL"]).reset_index(drop=True)

print(df)
print(f"Total F&O securities: {len(df)}")