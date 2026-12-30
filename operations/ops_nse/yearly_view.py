"""Yearly view: monthly returns heatmap, annual returns and seasonality."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from core.components import (
    Stat,
    empty_state,
    load_error,
    signed_tone,
    stat_strip,
)
from core.tokens import FONT, active_palette, mix
from operations.common.queries import index_monthly_returns
from services.nse.nse_overview_service import MONTHS

INDICES = [
    "Nifty 50", "Nifty Bank", "Nifty Fin Service",
    "Nifty Auto", "Nifty FMCG", "Nifty IT", "Nifty Metal",
]


def _colorscale(palette: dict[str, str]) -> list[list]:
    """Diverging scale. Ends are tinted so one ink colour stays readable on all of it."""
    surface = palette["surface"]
    return [
        [0.0, mix(palette["down"], surface, 0.55)],
        [0.5, palette["surface-alt"]],
        [1.0, mix(palette["up"], surface, 0.55)],
    ]


def _label(value: float, digits: int = 1) -> str:
    return "" if np.isnan(value) else f"{value:.{digits}f}"


def annual_returns(monthly: pd.DataFrame) -> pd.Series:
    """Compound the available months of each year; years without data are NaN."""
    growth = (1 + monthly / 100).prod(axis=1, min_count=1)
    return (growth - 1) * 100


def _build_heatmap(
    df: pd.DataFrame,
    show_annual: bool,
    clip: float,
    palette: dict[str, str],
) -> go.Figure:
    """Monthly grid, compounded year column, and per-month average and win rate."""
    annual = annual_returns(df)
    avg = df.mean()
    win_rate = (df > 0).sum() / df.notna().sum() * 100
    scale = _colorscale(palette)

    years = [str(y) for y in df.index]

    # Layout: main grid + annual column on right, stats rows below
    fig = make_subplots(
        rows=2, cols=2,
        column_widths=[0.88, 0.12] if show_annual else [0.999, 0.001],
        row_heights=[0.88, 0.12],
        horizontal_spacing=0.01, vertical_spacing=0.02,
        shared_xaxes=False,
    )

    hover = "<b>%{y} %{x}</b><br>Return: %{z:.2f}%<extra></extra>"

    # Main monthly grid
    fig.add_trace(
        go.Heatmap(
            z=df.values, x=MONTHS, y=years,
            colorscale=scale, zmin=-clip, zmax=clip, zmid=0,
            text=df.round(1).astype(object).where(df.notna(), ""),
            texttemplate="%{text}", textfont=dict(size=11, color=palette["text"]),
            xgap=2, ygap=2, hovertemplate=hover,
            colorbar=dict(title="%", thickness=10, len=0.85, y=0.55, x=1.02),
        ),
        row=1, col=1,
    )

    # Annual column
    if show_annual:
        fig.add_trace(
            go.Heatmap(
                z=annual.to_numpy(dtype=float).reshape(-1, 1), x=["Year"], y=years,
                colorscale=scale, zmin=-clip * 2, zmax=clip * 2, zmid=0,
                text=[[_label(v)] for v in annual],
                texttemplate="<b>%{text}</b>", textfont=dict(size=11, color=palette["text"]),
                xgap=2, ygap=2, showscale=False,
                hovertemplate="<b>%{y}</b><br>Annual: %{z:.2f}%<extra></extra>",
            ),
            row=1, col=2,
        )

    # Stats rows: Avg % and Win rate %
    avg_vals = avg.to_numpy(dtype=float)
    win_vals = win_rate.to_numpy(dtype=float)
    fig.add_trace(
        go.Heatmap(
            z=[avg_vals, [np.nan] * 12], x=MONTHS, y=["Avg %", "Win %"],
            colorscale=scale, zmin=-clip, zmax=clip, zmid=0,
            text=[[_label(v) for v in avg_vals], [_label(v, 0) for v in win_vals]],
            texttemplate="%{text}", textfont=dict(size=11, color=palette["text"]),
            xgap=2, ygap=2, showscale=False, hoverinfo="skip",
        ),
        row=2, col=1,
    )

    fig.update_xaxes(side="top", showgrid=False, tickfont=dict(size=11), row=1, col=1)
    fig.update_xaxes(visible=False, row=2, col=1)
    fig.update_xaxes(side="top", showgrid=False, tickfont=dict(size=11), row=1, col=2)
    fig.update_yaxes(autorange="reversed", dtick=1, showgrid=False,
                     tickfont=dict(size=11), row=1, col=1)
    fig.update_yaxes(autorange="reversed", visible=False, row=1, col=2)
    fig.update_yaxes(autorange="reversed", tickfont=dict(size=10), row=2, col=1)

    fig.update_layout(
        height=max(420, 26 * len(df) + 140),
        margin=dict(l=10, r=10, t=30, b=10),
        paper_bgcolor=palette["surface"],
        plot_bgcolor=palette["surface"],
        font=dict(family=FONT, size=11, color=palette["text"]),
    )
    return fig


def _build_annual_bar(
    df: pd.DataFrame,
    palette: dict[str, str],
) -> go.Figure:
    """Compounded return per calendar year."""
    annual = annual_returns(df)
    colors = [palette["up"] if v >= 0 else palette["down"] for v in annual.values]
    fig = go.Figure(
        go.Bar(
            x=annual.index.astype(str), y=annual.values, marker_color=colors,
            text=[f"{v:.1f}%" for v in annual.values], textposition="outside", cliponaxis=False,
            marker_cornerradius=4,
            hovertemplate="<b>%{x}</b><br>%{y:.2f}%<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_color=palette["border"], line_width=1)
    fig.update_layout(
        height=300, margin=dict(l=10, r=10, t=28, b=10),
        paper_bgcolor=palette["surface"],
        plot_bgcolor=palette["surface"],
        yaxis=dict(title="Annual %", gridcolor=palette["border"]),
        font=dict(family=FONT, size=11, color=palette["text"]),
    )
    return fig


def _summary(df: pd.DataFrame) -> None:
    annual = annual_returns(df).dropna()
    months = df.stack().dropna()
    by_month = df.mean()
    average = float(annual.mean())
    stat_strip([
        Stat("Average year", f"{average:+.1f}%", f"{len(annual)} years", signed_tone(average)),
        Stat("Best year", f"{annual.max():+.1f}%", str(annual.idxmax()), signed_tone(annual.max())),
        Stat("Worst year", f"{annual.min():+.1f}%", str(annual.idxmin()), signed_tone(annual.min())),
        Stat("Positive months", f"{(months > 0).mean() * 100:.0f}%", f"of {len(months)} months"),
        Stat(
            "Best and worst month",
            f"{by_month.idxmax()}, {by_month.idxmin()}",
            f"{by_month.max():+.1f}% and {by_month.min():+.1f}% on average",
        ),
    ])


def display_year_wise_heatmap() -> None:
    index = st.pills(
        "Index", INDICES, default=INDICES[0], required=True, key="yearly_index"
    )
    try:
        df = index_monthly_returns(index)
    except Exception as exc:
        load_error("Monthly returns", exc)
        return
    if df.dropna(how="all").empty:
        empty_state(
            f"No monthly bars for {index}",
            "Run Weekly & monthly bars in System admin to build them.",
            "calendar_month",
        )
        return

    first, last = int(df.index.min()), int(df.index.max())
    range_col, clip_col, annual_col = st.columns(
        [2, 2, 1], vertical_alignment="bottom", gap="large"
    )
    years = (first, last)
    if first < last:
        years = range_col.slider(
            "Years", first, last, (max(first, last - 14), last), key=f"yearly_range_{index}"
        )
    clip = clip_col.slider("Colour range (± %)", 3, 20, 10, key="yearly_clip")
    show_annual = annual_col.toggle("Year column", value=True, key="yearly_annual")

    df = df.loc[years[0]:years[1]]
    if df.dropna(how="all").empty:
        empty_state("No returns in these years", "Widen the year range.", "calendar_month")
        return
    _summary(df)

    palette = active_palette()
    span = f"{index}, {years[0]} to {years[1]}"
    heat, bars, data = st.tabs(["Monthly heatmap", "Annual returns", "Data"])
    with heat:
        st.plotly_chart(
            _build_heatmap(df, show_annual, clip, palette),
            config={"displayModeBar": False},
            alt=f"Monthly returns for {span}",
        )
        st.caption(
            "Monthly returns in %. The year column compounds its months. "
            "Avg is the mean for each calendar month; Win is the share of positive months. "
            "Months without a bar are left blank and not counted."
        )
    with bars:
        st.plotly_chart(
            _build_annual_bar(df, palette),
            config={"displayModeBar": False},
            alt=f"Annual returns for {span}",
        )
    with data:
        table = df.assign(Year=annual_returns(df)).rename_axis("Calendar year")
        st.dataframe(
            table,
            height=420,
            column_config={
                name: st.column_config.NumberColumn(format="%+.2f%%")
                for name in [*MONTHS, "Year"]
            },
            alt=f"Return data for {span}",
        )
        st.download_button(
            "Download CSV", table.round(2).to_csv().encode(),
            f"{index.replace(' ', '_').lower()}_monthly_returns.csv", "text/csv",
            icon=":material/download:", on_click="ignore",
        )
