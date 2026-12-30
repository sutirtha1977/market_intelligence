"""Write the workbook of stock-wise tables and the example price charts."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from research.sma_trend_support.engine import sma
from research.sma_trend_support.measure import RESULTS, Panel

EXAMPLES = (("LICHSGFIN", 100), ("KOTAKBANK", 100), ("NHPC", 20), ("NATIONALUM", 120))


def examples():
    """Weekly close with the SMA each stock was given on data to 2016."""
    panel = Panel(pd.read_parquet(RESULTS / "bars_W.parquet"))
    touches = pd.read_parquet(RESULTS / "touches_W.parquet").query("shift == 0")
    close = panel.data["close"]
    fig, axes = plt.subplots(4, 1, figsize=(10, 13), dpi=200)
    for ax, (symbol, n) in zip(axes, EXAMPLES, strict=True):
        c = panel.symbols.index(symbol)
        date, line = panel.date[:, c], sma(close, n)[:, c]
        ax.plot(date, close[:, c], color="#8a8984", lw=1, label="Weekly close")
        ax.plot(date, line, color="#2a78d6", lw=2, label=f"{n}-week SMA")
        mine = touches[(touches["symbol"] == symbol) & (touches["n"] == n)]
        for won, marker, colour, name in (
            (True, "^", "#0b0b0b", "Touch that bounced"),
            (False, "x", "#d03b3b", "Touch that broke down"),
        ):
            t = mine.loc[mine["bounced"] == won, "touch"].to_numpy()
            ax.scatter(date[t], line[t], marker=marker, color=colour, s=34, zorder=3, label=name)
        split = pd.Timestamp("2016-12-31")
        ax.axvline(split, color="#52514e", lw=1, ls="--")
        early = mine[(mine["touch_date"] <= split) & (mine["done_date"] <= split)]["bounced"]
        later = mine[mine["touch_date"] > split]["bounced"]
        ax.set_title(
            f"{symbol}, {n}-week SMA: {early.sum()} of {len(early)} touches bounced to 2016, "
            f"then {later.sum()} of {len(later)}",
            loc="left",
            fontsize=12,
        )
        ax.set_yscale("log")
        ticks = [
            v
            for v in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000)
            if np.nanmin(close[:, c]) <= v <= np.nanmax(close[:, c])
        ]
        ax.set_yticks(ticks, [f"{v:,}" for v in ticks])
        ax.minorticks_off()
        ax.set_ylabel("Rs, log scale")
        ax.set_xlim(pd.Timestamp("2004-01-01"), pd.Timestamp("2027-01-31"))
        ax.grid(axis="y", color="#e1e0d9", lw=0.7)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(loc="upper left", fontsize=9, frameon=False, ncol=2)
    fig.tight_layout()
    fig.savefig(RESULTS / "examples.png")


def workbook():
    rank = pd.read_csv(RESULTS / "stock_ranking.csv")
    every = pd.read_csv(RESULTS / "all_stock_sma.csv")
    columns = {
        "timeframe": "Timeframe",
        "symbol": "Symbol",
        "company": "Company",
        "sector": "Sector",
        "n": "SMA (bars)",
        "touches": "Touches",
        "bounces": "Bounces",
        "bounce_rate": "Bounce rate",
        "chance_rate": "Chance rate",
        "touches_train": "Touches to 2016",
        "bounces_train": "Bounces to 2016",
        "touches_test": "Touches from 2017",
        "bounces_test": "Bounces from 2017",
        "score": "Shrunk excess",
        "trends": "Finished trends",
        "median_length": "Median length (bars)",
        "worst_drawdown": "Median worst drawdown in trend",
        "peak_to_break": "Median fall, peak to breakdown",
        "last_date": "Price date",
        "last_close": "Last close",
        "sma": "SMA now",
        "above_sma": "Distance from SMA",
        "atr_above": "Distance (ATR)",
        "near_now": "Near SMA now",
        "chosen_to_2016": "SMA chosen on data to 2016",
    }
    percent = {
        "Bounce rate",
        "Chance rate",
        "Shrunk excess",
        "Median worst drawdown in trend",
        "Median fall, peak to breakdown",
        "Distance from SMA",
    }
    trend = pd.concat(
        [
            pd.read_csv(RESULTS / f"trend_table_{f}.csv").assign(timeframe=t)
            for f, t in (("W", "weekly"), ("M", "monthly"))
        ]
    )
    notes = pd.DataFrame(
        {
            "Notes": [
                "Rankings describe the past. SMAs chosen on data to 2016 did not beat chance later.",
                "The SMA shown is each stock's best of nine on its full history, which flatters its rates.",
                "Bounce: after a touch, a close 1.5 ATR above the SMA before a close 0.5 ATR below it.",
                "Chance rate: the same measure on 200 shuffled copies of the stock's own bars.",
                "Members are NSE's NIFTY 200 list of 30 Dec 2026, so failed companies are missing.",
                "Near: established trend, last close from 0.5 ATR below to 1 ATR above the SMA.",
                "Analysis of historical prices, not investment advice.",
            ]
        }
    )
    with pd.ExcelWriter(RESULTS / "nifty200_sma_tables.xlsx", engine="openpyxl") as book:
        notes.to_excel(book, sheet_name="Read first", index=False)
        for name, frame in (
            ("Weekly ranking", rank[rank["timeframe"] == "weekly"]),
            ("Monthly ranking", rank[rank["timeframe"] == "monthly"]),
            ("Near SMA now", rank[rank["near_now"]]),
            ("Every stock and SMA", every),
        ):
            frame[list(columns)].rename(columns=columns).to_excel(book, sheet_name=name, index=False)
        trend.to_excel(book, sheet_name="Trends by SMA", index=False)
        pd.read_csv(RESULTS / "strategy.csv").to_excel(book, sheet_name="Strategy", index=False)
        pd.read_csv(RESULTS / "robustness.csv").to_excel(book, sheet_name="Other definitions", index=False)
        for sheet in book.book.worksheets:
            sheet.freeze_panes = "A2"
            for cells in sheet.columns:
                head = str(cells[0].value)
                sheet.column_dimensions[cells[0].column_letter].width = min(34, max(11, len(head) + 2))
                for cell in cells[1:]:
                    if head in percent:
                        cell.number_format = "0.0%"
                    elif isinstance(cell.value, float):
                        cell.number_format = "#,##0.00"
        book.book["Read first"].column_dimensions["A"].width = 110


if __name__ == "__main__":
    examples()
    workbook()
