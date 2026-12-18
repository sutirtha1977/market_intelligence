# operations/nse_dashboard/yearly_view.py

import calendar

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from core.tokens import DARK, LIGHT
from services.nse.nse_overview_service import get_index_yearly_heatmap

MONTHS = [calendar.month_abbr[i] for i in range(1, 13)]

ALL_INDICES = [
    "Nifty 50", "Nifty Bank", "Nifty Fin Service",
    "Nifty Auto", "Nifty FMCG", "Nifty IT", "Nifty Metal",
]

# Professional diverging scale (red -> neutral -> green), colour-blind friendlier
COLORSCALE = [
    [0.00, "#b71c1c"], [0.25, "#ef9a9a"], [0.50, "#f5f5f5"],
    [0.75, "#a5d6a7"], [1.00, "#1b5e20"],
]


# --------------------------------------------------------------------------
def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Make sure columns are Jan..Dec (handles 1..12 or full names) and rows are years."""
    df = df.copy()
    new_cols = []
    for c in df.columns:
        if isinstance(c, (int, np.integer)) and 1 <= int(c) <= 12:
            new_cols.append(MONTHS[int(c) - 1])
        else:
            new_cols.append(str(c)[:3].title())
    df.columns = new_cols
    df = df.reindex(columns=MONTHS)
    df.index = df.index.astype(int)
    # Postgres returns Decimal values -> force plain floats
    df = df.apply(lambda s: pd.to_numeric(s.map(lambda v: float(v) if v is not None else np.nan),
                                          errors="coerce")).astype(float)
    return df.sort_index()


def _annual_return(row: pd.Series) -> float:
    r = row.dropna()
    if r.empty:
        return np.nan
    return (np.prod(1 + r / 100) - 1) * 100


def _kpi(col, label, value, sub=None, positive=None):
    color = (
        "var(--mi-up, #087F5B)"
        if positive
        else "var(--mi-down, #C92A2A)"
        if positive is False
        else "var(--mi-text, #111827)"
    )
    col.markdown(
        f"""
        <div style="border:1px solid var(--mi-border,#E4E7EC);border-radius:8px;padding:8px 12px;background:var(--mi-surface,#FFFFFF)">
            <div style="font-size:11px;color:var(--mi-text-muted,#6B7280);text-transform:uppercase;letter-spacing:.5px">{label}</div>
            <div style="font-size:20px;font-weight:600;color:{color}">{value}</div>
            <div style="font-size:11px;color:var(--mi-text-secondary,#4B5563)">{sub or "&nbsp;"}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------
def _active_palette() -> dict[str, str]:
    return DARK if getattr(st.context.theme, "type", "light") == "dark" else LIGHT


def _build_heatmap(
    df: pd.DataFrame,
    show_annual: bool,
    clip: float,
    palette: dict[str, str] = LIGHT,
) -> go.Figure:
    annual = df.apply(_annual_return, axis=1)
    avg = df.mean()
    win_rate = (df > 0).sum() / df.notna().sum() * 100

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
            colorscale=COLORSCALE, zmin=-clip, zmax=clip, zmid=0,
            text=df.round(1).astype(object).where(df.notna(), ""),
            texttemplate="%{text}", textfont=dict(size=11),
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
                colorscale=COLORSCALE, zmin=-clip * 2, zmax=clip * 2, zmid=0,
                text=annual.round(1).to_numpy(dtype=object).reshape(-1, 1),
                texttemplate="<b>%{text}</b>", textfont=dict(size=11),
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
            colorscale=COLORSCALE, zmin=-clip, zmax=clip, zmid=0,
            text=[np.round(avg_vals, 1), np.round(win_vals, 0)],
            texttemplate="%{text}", textfont=dict(size=11),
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
        font=dict(family="Inter, Segoe UI, sans-serif", size=11, color=palette["text"]),
    )
    return fig


def _build_annual_bar(
    df: pd.DataFrame,
    palette: dict[str, str] = LIGHT,
) -> go.Figure:
    annual = df.apply(_annual_return, axis=1)
    colors = [palette["up"] if v >= 0 else palette["down"] for v in annual.values]
    fig = go.Figure(
        go.Bar(
            x=annual.index.astype(str), y=annual.values, marker_color=colors,
            text=[f"{v:.1f}%" for v in annual.values], textposition="outside",
            hovertemplate="<b>%{x}</b><br>%{y:.2f}%<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_color=palette["border"], line_width=1)
    fig.update_layout(
        height=300, margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor=palette["surface"],
        plot_bgcolor=palette["surface"],
        yaxis=dict(title="Annual %", gridcolor=palette["border"]),
        font=dict(size=11, color=palette["text"]),
    )
    return fig


# --------------------------------------------------------------------------
def display_year_wise_heatmap(asset_key="nse_india_index"):

    # ---------- Controls ----------
    selected_index = st.pills(
        "Select an index",
        options=ALL_INDICES,
        default=ALL_INDICES[0],
        selection_mode="single",
    ) or ALL_INDICES[0]

    c1, c2, c3 = st.columns([2, 2, 1.5])

    heatmap_df = get_index_yearly_heatmap(symbol=selected_index, asset_key=asset_key)
    if heatmap_df is None or heatmap_df.empty:
        st.warning(f"No data found for {selected_index}")
        return

    df = _normalize(heatmap_df)

    min_y, max_y = int(df.index.min()), int(df.index.max())
    year_range = c1.slider("Year range", min_y, max_y, (max(min_y, max_y - 14), max_y))
    clip = c2.slider("Colour range (± %)", 3, 20, 10)
    show_annual = c3.toggle("Annual column", value=True)

    df = df.loc[year_range[0]:year_range[1]]
    if df.dropna(how="all").empty:
        st.warning("No data in selected range")
        return

    # ---------- KPIs ----------
    annual = df.apply(_annual_return, axis=1).dropna()
    flat = df.stack()
    avg_month = df.mean()
    best_m, worst_m = str(avg_month.idxmax()), str(avg_month.idxmin())
    best_v, worst_v = float(avg_month.max()), float(avg_month.min())

    k = st.columns(5)
    _kpi(k[0], "Avg annual", f"{annual.mean():.1f}%", f"{len(annual)} years", annual.mean() >= 0)
    _kpi(k[1], "Best year", f"{annual.max():.1f}%", str(annual.idxmax()), True)
    _kpi(k[2], "Worst year", f"{annual.min():.1f}%", str(annual.idxmin()), False)
    _kpi(k[3], "Positive months", f"{(flat > 0).mean() * 100:.0f}%", f"{len(flat)} months")
    _kpi(k[4], "Best / worst month", f"{best_m} / {worst_m}",
         f"{best_v:+.1f}% / {worst_v:+.1f}%")

    st.write("")

    # ---------- Charts ----------
    palette = _active_palette()
    tab_heat, tab_bar, tab_data = st.tabs(["Heatmap", "Annual returns", "Data"])

    with tab_heat:
        st.plotly_chart(
            _build_heatmap(df, show_annual, clip, palette),
            width="stretch",
            config={"displayModeBar": False},
            alt=f"Monthly returns for {selected_index} from {year_range[0]} to {year_range[1]}",
        )
        st.caption("Monthly % returns · Annual = compounded monthly returns · "
                   "Avg % = mean per calendar month · Win % = share of positive months")

    with tab_bar:
        st.plotly_chart(
            _build_annual_bar(df, palette),
            width="stretch",
            config={"displayModeBar": False},
            alt=f"Annual compounded returns for {selected_index}",
        )

    with tab_data:
        out = df.copy()
        out["Year"] = df.apply(_annual_return, axis=1)
        st.dataframe(
            out.style.background_gradient(cmap="RdYlGn", vmin=-clip, vmax=clip).format("{:.2f}"),
            width="stretch",
            height=420,
            alt=f"Monthly and annual return data for {selected_index}",
        )
        st.download_button(
            "Download CSV", out.round(2).to_csv().encode(),
            file_name=f"{selected_index.replace(' ', '_').lower()}_yearly_heatmap.csv",
            mime="text/csv",
        )