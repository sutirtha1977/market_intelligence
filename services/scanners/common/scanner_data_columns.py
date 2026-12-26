# services/scanners/common/scanner_data_columns.py
SCANNER_SIGNAL_COLUMNS_SQL = """
    p.symbol_id,
    s.symbol,

    p.date AS signal_date,
    p.timeframe AS signal_timeframe,

    si."marketCap" AS marketcap,
    si.sector AS sector,

    p.high AS signal_high,
    p.low AS signal_low,
    p.open AS signal_open,
    p.close AS signal_close,
    p.adj_close AS signal_adj_close,

    p.volume AS signal_volume,
    p.pct_price_change AS signal_pct_price_change,

    p.ttl_trd_qnty AS signal_ttl_trd_qnty,
    p.turnover_lacs AS signal_turnover_lacs,
    p.no_of_trades AS signal_no_of_trades,
    p.deliv_qty AS signal_deliv_qty,
    p.deliv_per AS signal_deliv_per,

    i.sma_20 AS signal_sma_20,
    i.sma_50 AS signal_sma_50,
    i.sma_100 AS signal_sma_100,
    i.sma_200 AS signal_sma_200,

    i.rsi_3 AS signal_rsi_3,
    i.rsi_9 AS signal_rsi_9,
    i.rsi_10_ema_21 AS signal_rsi_10_ema_21,
    i.ema_rsi_9_3 AS signal_ema_rsi_9_3,
    i.wma_rsi_9_21 AS signal_wma_rsi_9_21,

    i.bb_upper AS signal_bb_upper,
    i.bb_middle AS signal_bb_middle,
    i.bb_lower AS signal_bb_lower,

    i.rs AS signal_rs,
    i.rs_ma AS signal_rs_ma,
    i.rs_slope AS signal_rs_slope,
    i.rs_ma_rising AS signal_rs_ma_rising,
    i.rs_ma_falling AS signal_rs_ma_falling,

    i.obv AS signal_obv,
    i.obv_sma_13 AS signal_obv_sma_13,
    i.obv_sma_21 AS signal_obv_sma_21
"""
