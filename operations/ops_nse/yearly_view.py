# operations/nse_dashboard/yearly_view.py

import streamlit as st
import pandas as pd
import plotly.express as px

from services.index.nse_overview_service import get_index_yearly_heatmap


# --------------------------------------------------------------------------
def display_year_wise_heatmap(asset_key="nse_india_index"):

    all_indices = [
        "Nifty 50", "Nifty Bank", "Nifty Fin Service",
        "Nifty Auto", "Nifty FMCG", "Nifty IT", "Nifty Metal"
    ]

    selected_index = st.pills(
        "Select Index:",
        options=all_indices,
        default=all_indices[0],
        selection_mode="single"
    )

    if not selected_index:
        selected_index = all_indices[0]

    # --------------------------------------------------
    # 🔥 CALL SERVICE (CLEAN)
    # --------------------------------------------------
    heatmap_df = get_index_yearly_heatmap(
        symbol=selected_index,
        asset_key=asset_key
    )

    if heatmap_df is None or heatmap_df.empty:
        st.warning(f"No data found for {selected_index}")
        return

    # --------------------------------------------------
    # PLOT
    # --------------------------------------------------
    fig = px.imshow(
        heatmap_df,
        text_auto=True,
        color_continuous_scale="RdYlGn",
        aspect="auto",
        labels=dict(x="Month", y="Year", color="% Return"),
        zmin=-10,
        zmax=10
    )

    fig.update_layout(
        height=650,
        margin=dict(l=20, r=20, t=30, b=20),
        paper_bgcolor="white",
        plot_bgcolor="white",
        xaxis_title="Month",
        yaxis_title="Year",
        yaxis=dict(
            autorange="reversed",
            dtick=1,
            tickmode="linear"
        ),
        xaxis=dict(side="top")
    )

    st.plotly_chart(fig, width='stretch')