# TradingView-Style Charts

## Overview

Authentic TradingView-style charting interface using **Lightweight Charts** (TradingView's official open-source library).

## Features

- **Interactive Candlestick Charts** - Real candlestick rendering with TradingView's exact look and feel
- **Multiple Timeframes** - Switch between 1D, 1W, 1M views
- **Technical Indicators**:
  - Moving Averages: EMA 9, EMA 21, SMA 20, SMA 50, SMA 200
  - Bollinger Bands
  - RSI 14
  - Volume histogram (synced with price chart)
- **Multi-Asset Support** - India/USA equities, indices, commodities, crypto, forex
- **Symbol Search** - Search across all asset classes
- **Synchronized Charts** - Volume and price charts with linked crosshair

## Usage

1. Navigate to **Markets > TradingView Charts** in the sidebar
2. Search for a symbol (e.g., RELIANCE.NS, AAPL, BTC-USD)
3. Select timeframe and add indicators
4. Interact with the chart:
   - Zoom: Scroll wheel or pinch
   - Pan: Click and drag
   - Crosshair: Hover to see OHLC values

## Technical Stack

- **Frontend**: Lightweight Charts v4.x (TradingView's official library)
- **Backend**: PostgreSQL with pre-computed indicators
- **Data Service**: `services/chart/chart_data_service.py`
- **UI Module**: `operations/ops_charts/chart_ops.py`

## Data Flow

```
User Input → Symbol Search → Fetch from DB → Format Data → Render Chart
                                ↓
                        price_df + indicator_df
                                ↓
                        Lightweight Charts JS
```

## Color Scheme

Matches TradingView's dark theme:
- Background: `#131722`
- Grid: `#1e222d`
- Up Candles: `#26a69a` (teal)
- Down Candles: `#ef5350` (red)
- Indicators: Blue, Orange, Cyan, Purple, Red (configurable)

## Notes

- All data is static (no real-time WebSocket feeds)
- Charts use UTC timestamps from your database
- Indicators are pre-computed in `*_indicators` tables
- Chart state is managed in Streamlit session state
