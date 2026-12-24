"""India VIX history and derived regime features."""

import numpy as np
import pandas as pd
import talib

from config.db_config import ASSET_TABLE_CONFIG, NSE_INDEX
from config.logger import log
from database.connection import get_db_connection_cm
from database.query import fetch_frame, upsert_frame

TABLES = ASSET_TABLE_CONFIG[NSE_INDEX]

# Percentile upper bounds, checked in order; anything above is EXTREME.
REGIME_BOUNDS = ((0.2, "LOW"), (0.6, "NORMAL"), (0.8, "HIGH"))
REGIME_SIGNALS = {
    "LOW": "OPTION-BUY",
    "NORMAL": "SPREAD",
    "HIGH": "OPTION-SELL",
    "EXTREME": "HEDGE",
}


def calculate_vix_features(vix: pd.DataFrame) -> pd.DataFrame:
    """Add averages, change, percentile, regime and signal to date/vix rows."""
    out = vix.sort_values("date", ignore_index=True)
    values = out["vix"].to_numpy(dtype=np.float64)
    out["vix_ma_5"] = talib.SMA(values, timeperiod=5)
    out["vix_ma_10"] = talib.SMA(values, timeperiod=10)
    out["vix_change"] = out["vix"].diff()
    out["vix_percentile"] = out["vix"].rank(pct=True)
    out["vix_regime"] = np.select(
        [out["vix_percentile"] < bound for bound, _ in REGIME_BOUNDS],
        [name for _, name in REGIME_BOUNDS],
        default="EXTREME",
    )
    out["vix_signal"] = out["vix_regime"].map(REGIME_SIGNALS)
    return out


def compute_vix_features_talib() -> int:
    """Recalculate features for the stored VIX history. Returns rows changed."""
    vix = fetch_frame(f"SELECT date, vix FROM {TABLES['vix']} ORDER BY date")
    if vix.empty:
        raise RuntimeError("No VIX prices are stored. Run the VIX prices step first.")
    features = calculate_vix_features(vix)
    with get_db_connection_cm() as conn:
        changed = upsert_frame(conn, TABLES["vix"], features, ["date"])
    log(f"VIX features updated | rows={len(features)} | changed={changed}")
    return changed


def update_vix_daily_data() -> int:
    """Copy India VIX daily closes from the index price table."""
    with get_db_connection_cm() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            INSERT INTO {TABLES["vix"]} AS v (date, vix)
            SELECT p.date, ROUND(p.close::numeric, 2)
            FROM {TABLES["price"]} p
            JOIN {TABLES["symbol"]} s ON s.symbol_id = p.symbol_id
            WHERE UPPER(s.symbol) = 'INDIA VIX'
              AND p.timeframe = '1d'
            ON CONFLICT (date) DO UPDATE SET vix = EXCLUDED.vix
            WHERE v.vix IS DISTINCT FROM EXCLUDED.vix
            """
        )
        changed = cur.rowcount
    log(f"VIX prices updated | changed={changed}")
    return changed
