"""Market View: change, ranking and holiday arithmetic."""

from datetime import date

from services.market.today_service import get_today_snapshot, quote, rank_movers, trading_days_before


def test_quote_compares_the_last_two_closes():
    result = quote("Gold", [(date(2026, 12, 23), 100.0), (date(2026, 12, 24), 102.0)])
    assert (result["close"], result["change"], result["pct"]) == (102.0, 2.0, 2.0)
    assert quote("Gold", [])["close"] is None
    assert quote("Gold", [(date(2026, 12, 24), 100.0)])["pct"] is None


def test_movers_ignore_indices_behind_the_newest_date():
    day, old = date(2026, 12, 24), date(2026, 12, 1)
    rows = [
        {"name": name, "date": when, "close": close, "previous": 100.0}
        for name, when, close in (("A", day, 103.0), ("B", day, 101.0), ("C", day, 98.0), ("Old", old, 150.0))
    ]
    result = rank_movers(rows)
    assert [r["name"] for r in result["gainers"]] == ["A", "B"]
    assert [r["name"] for r in result["losers"]] == ["C"]
    assert result["total"] == 3


def test_trading_days_skip_weekends_and_holidays():
    # Sat 26 Dec 2026 to Tue 26 Jan 2027.
    assert trading_days_before(date(2026, 12, 26), date(2027, 1, 26), {date(2027, 1, 26)}) == 21


def test_snapshot_reads_stored_symbols(db, add_symbol):
    add_symbol("nse_india_index", "Nifty 50", exchange="Derivative Index")
    add_symbol("nse_india_index", "Nifty Bank", exchange="Sectoral Index", seed=4)
    add_symbol("yahoo_forex", "USDINR=X", exchange="FOREX")
    db(
        "INSERT INTO nse_vix_features (date, vix, vix_regime, vix_signal) VALUES "
        "('2026-12-23', 12, 'LOW', 'OLD'), ('2026-12-24', 18, 'HIGH', 'LATEST')"
    )
    data = get_today_snapshot()
    assert (data["vix"]["vix_regime"], data["vix"]["vix_signal"]) == ("HIGH", "LATEST")
    nifty = next(q for q in data["india"] if q["label"] == "Nifty 50")
    assert nifty["date"] == date(2026, 12, 24)
    assert data["forex"][0]["close"] > 0
    assert data["movers"]["Sectoral Index"]["total"] == 1
