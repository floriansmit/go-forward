"""Marker age and depth correlation against a regular stratigraphy snapshot."""

import io
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from badlands_markers import correlate, marker_ages


def marker_panel(h, axes, key, settings, defaults):
    from badlands_builder import edit_rows

    if not st.checkbox("Correlate age and depth markers", key=key + "enable"):
        return
    model = settings.get("model_builder", {})
    if "start_Ma" in model or "start_age_ma" in model:
        oldest = model.get("start_Ma", model.get("start_age_ma"))
        step = settings["layer_interval_years"]
    else:
        st.caption(
            "Supply the original start age and fixed layer interval for this snapshot."
        )
        oldest = st.number_input(
            "Original model start age (Ma)",
            min_value=0.0,
            value=1.0,
            format="%.6f",
            key=key + "old",
        )
        step = st.number_input(
            "Original layer interval (years)",
            min_value=0.000001,
            value=5000.0,
            key=key + "step",
        )
    youngest = oldest - (h["layDepth"].shape[1] - 1) * step / 1e6
    st.caption(
        f"Recorded boundaries span {oldest:g} to {youngest:g} Ma, spaced {step:g} years apart."
    )
    names = ["marker", "age_Ma"]
    rows = edit_rows(
        "Marker age framework", names, model.get("markers", []), key + "ages"
    )
    ages = marker_ages(rows, oldest, min(youngest, model.get("end_Ma", youngest)))
    f = st.file_uploader("Well marker picks (CSV)", type=["csv"], key=key + "csv")
    cols = ["well", "marker", "x_m", "y_m", "depth_m"]
    records = model.get("picks", [])
    if f:
        df = pd.read_csv(io.BytesIO(f.getvalue()))
        if not set(cols) <= set(df):
            raise ValueError("Picks require well, marker, x_m, y_m and depth_m.")
        records = df[cols].to_dict("records")
    st.caption(
        "Use projected XY in metres and true vertical depths measured down from a common datum."
    )
    picks = edit_rows("Observed marker depths", cols, records, key + "picks")
    datum = st.number_input(
        "Marker depth datum elevation (m)",
        value=float(defaults.get("datum_elevation_m", 0)),
        key=key + "datum",
    )
    snap = st.checkbox(
        "Tie intermediate ages to the nearest recorded boundary", key=key + "snap"
    )
    if not picks:
        return
    table = correlate(h, axes, ages, picks, oldest, step, datum, snap)
    st.dataframe(table, hide_index=True)
    matched = table[table.status == "Matched"]
    if not matched.empty:
        fig = go.Figure()
        for name, g in matched.groupby("well"):
            g = g.sort_values("age_Ma")
            for label, x, y in [
                ("Observed", "age_Ma", "depth_m"),
                ("Model", "boundary_Ma", "model_depth_m"),
            ]:
                fig.add_scatter(
                    x=g[x],
                    y=g[y],
                    text=g.marker,
                    name=f"{name} · {label}",
                    mode="lines+markers",
                    line=dict(dash="dot" if label == "Observed" else "solid"),
                )
        fig.update_layout(
            xaxis_title="Marker age (Ma)",
            xaxis_autorange="reversed",
            yaxis_title="Vertical depth (m)",
            yaxis_autorange="reversed",
        )
        st.plotly_chart(fig, key=key + "ties")
        st.caption(
            f"{len(matched)} of {len(table)} picks matched. Mean model minus observed depth: {matched.residual_m.mean():.2f} m."
        )
    st.download_button(
        "Download marker correlations",
        table.to_csv(index=False),
        "marker_correlations.csv",
        key=key + "download",
    )
