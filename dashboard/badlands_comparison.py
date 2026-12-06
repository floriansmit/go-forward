"""Observed seismic isopachs and vertical well-log ties for a selected snapshot."""

import io
import json

import h5py
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from badlands_calibration import sample_xy, strat_axes, well_trace
from badlands_design import read_numbers
from badlands_las_facies import LEGEND, REGIONAL, detailed_curve, regional_curve, model_codes, regional_model_codes


def residuals(table, key, categorical=False):
    valid = table.dropna(subset=["observed", "modelled"]).copy()
    st.caption(f"{len(valid):,} of {len(table):,} observations matched the model.")
    if valid.empty:
        st.info("No overlapping samples with valid observations.")
        return
    valid["residual"] = valid.modelled - valid.observed
    if categorical:
        st.metric("Matching facies codes", f"{100 * (valid.residual == 0).mean():.1f}%")
    else:
        cols = st.columns(2)
        cols[0].metric("Mean model − observation", f"{valid.residual.mean():.3g}")
        cols[1].metric("RMSE", f"{np.sqrt((valid.residual**2).mean()):.3g}")
    st.download_button(
        "Download matched observations",
        valid.to_csv(index=False),
        "matched_observations.csv",
        key=key + "download",
    )


def compare_snapshot(path, key, defaults, settings=None, facies_config=None):
    with h5py.File(path) as h:
        axes = strat_axes(h)
        xs, ys, order = axes
        seis, well, markers = st.tabs(["Seismic thickness", "Well logs","Age–depth markers"])
        with markers:
            from badlands_marker_panel import marker_panel
            marker_panel(h, axes, key+"markers", settings or {}, defaults)
        with seis:
            n = h["layThick"].shape[1]
            interval = (
                (1, 1)
                if n == 1
                else st.slider(
                    "Depositional layers (oldest = 1)",
                    1,
                    n,
                    (1, n),
                    key=key + "interval",
                )
            )
            # Sum one layer at a time to bound memory.
            thick = np.zeros(len(order))
            for layer in range(interval[0] - 1, interval[1]):
                thick += h["layThick"][:, layer]
            grid = thick[order].reshape(len(ys), len(xs))
            sy, sx = (
                max(1, int(np.ceil(len(ys) / 200))),
                max(1, int(np.ceil(len(xs) / 200))),
            )
            fig = go.Figure(
                go.Heatmap(
                    x=xs[::sx], y=ys[::sy], z=grid[::sy, ::sx], colorbar={"title": "m"}
                )
            )
            fig.update_layout(
                title="Model interval thickness",
                xaxis_title="Easting (m)",
                yaxis_title="Northing (m)",
                yaxis_scaleanchor="x",
            )
            st.plotly_chart(fig, key=key + "thick")
            f = st.file_uploader(
                "Seismic interval (X, Y, thickness; same projected coordinates)",
                type=["csv", "xyz", "txt"],
                key=key + "isopach",
            )
            if f:
                x, y, obs = read_numbers(f.getvalue(), 3).T
                units = st.selectbox(
                    "Seismic interval units",
                    ["Depth thickness (m)", "Two-way time (ms)"],
                    key=key + "sunit",
                )
                if units.startswith("Two"):
                    velocity = st.number_input(
                        "Interval velocity (m/s)",
                        min_value=1.0,
                        value=2500.0,
                        key=key + "vel",
                    )
                    obs = obs * velocity / 2000
                if np.any(obs < 0):
                    raise ValueError("Seismic interval thickness must be non-negative.")
                pred = sample_xy(xs, ys, grid, x, y)
                table = pd.DataFrame(dict(x_m=x, y_m=y, observed=obs, modelled=pred))
                fig = go.Figure(
                    go.Scattergl(
                        x=x,
                        y=y,
                        mode="markers",
                        marker=dict(
                            color=pred - obs,
                            colorscale="RdBu",
                            cmid=0,
                            showscale=True,
                            colorbar={"title": "Δ m"},
                        ),
                    )
                )
                fig.update_layout(
                    title="Thickness residual at seismic picks",
                    xaxis_title="Easting (m)",
                    yaxis_title="Northing (m)",
                    yaxis_scaleanchor="x",
                )
                st.plotly_chart(fig, key=key + "resid")
                residuals(table, key + "s")
        with well:
            f = st.file_uploader(
                "Vertical well log (LAS or CSV with named columns)",
                type=["csv", "las"],
                key=key + "log",
            )
            if not f:
                return
            descriptions = {}
            well_name = ""
            if f.name.lower().endswith(".las"):
                import lasio

                log = lasio.read(
                    io.StringIO(f.getvalue().decode("utf-8-sig", errors="replace"))
                )
                frame = log.df().reset_index()
                descriptions = {curve.mnemonic: curve.descr for curve in log.curves}
                if "WELL" in log.well:
                    well_name = str(log.well["WELL"].value).strip()
            else:
                frame = pd.read_csv(io.BytesIO(f.getvalue()))
            if len(frame.columns) < 2:
                raise ValueError(
                    "The log needs a vertical depth column and an observation curve."
                )
            cols = st.columns(2)
            x = cols[0].number_input(
                "Well easting (m)", value=float(np.median(xs)), key=key + "wx"
            )
            y = cols[1].number_input(
                "Well northing (m)", value=float(np.median(ys)), key=key + "wy"
            )
            dcol = cols[0].selectbox(
                "Vertical depth column", frame.columns, key=key + "dcol"
            )
            vcol = cols[1].selectbox(
                "Observed curve", frame.columns, index=1, key=key + "vcol"
            )
            unit = cols[0].selectbox("Log depth units", ["m", "ft"], key=key + "dunit")
            datum = cols[1].number_input(
                "Elevation of log depth zero (m)",
                value=float(defaults.get("datum_elevation_m", 0)),
                key=key + "wdatum",
            )
            detailed = detailed_curve(vcol, descriptions.get(vcol, ""))
            regional = regional_curve(vcol, descriptions.get(vcol, ""))
            generic_facies = "facies" in (str(vcol) + descriptions.get(vcol, "")).lower()
            if generic_facies and not detailed and not regional and well_name:
                detailed = "stenlille" in well_name.lower()
                regional = not detailed
            prop = st.selectbox(
                "Compare with",
                [
                    "Porosity",
                    "Environmental facies",
                    "Gamma ray from environmental facies",
                ],
                index=int(detailed or regional), key=key + "prop" + str(vcol),
            )
            depth = pd.to_numeric(frame[dcol], errors="coerce").to_numpy(
                dtype=float
            ) * (0.3048 if unit == "ft" else 1)
            obs = pd.to_numeric(frame[vcol], errors="coerce").to_numpy(dtype=float)
            shallow = float(defaults.get("shallow_depth_m", 30))
            responses = defaults.get("facies_codes", [8, 4, 1])
            if (
                prop == "Porosity"
                and st.selectbox(
                    "Observed porosity units",
                    ["Fraction", "Percent"],
                    key=key + "punit",
                )
                == "Percent"
            ):
                obs = obs / 100
            if prop.startswith("Gamma"):
                st.caption(
                    "Synthetic gamma ray uses your three environmental end members (API)."
                )
                cols = st.columns(3)
                responses = [
                    c.number_input(name + " (API)", value=v, key=key + "gr" + name)
                    for c, name, v in zip(
                        cols,
                        ["Terrestrial", "Shallow marine", "Offshore"],
                        [55.0, 45.0, 100.0],
                    )
                ]
            pred = well_trace(h, axes, x, y, datum, depth, prop, shallow, responses)
            table = (
                pd.DataFrame(dict(depth_m=depth, observed=obs, modelled=pred))
                .replace([np.inf, -np.inf], np.nan)
                .sort_values("depth_m")
            )
            template = "Model codes"
            if prop == "Environmental facies":
                template = st.selectbox("Observed facies dictionary", ["Model codes", "Stenlille detailed", "Regional"],
                                        index=2 if regional else int(detailed), key=key+"laslegend"+str(vcol),
                                        help="Select the Petrel dictionary used when the LAS was exported. The same number has different meanings in each dictionary.")
            if template != "Model codes":
                names = json.loads(facies_config.read_text(encoding="utf-8")).get("facies_names", {}) if facies_config and facies_config.exists() else {}
                legend = REGIONAL if template == "Regional" else LEGEND
                mapping = (regional_model_codes(names) if template == "Regional" else
                           {model: las for las, model in model_codes(names).items()})
                table["LAS code"] = table.observed
                table["LAS facies"] = table.observed.map({k: v[0] for k, v in legend.items()})
                table["Model code"] = table.modelled
                table["modelled"] = table.modelled.map(mapping)
                table["observed"] = table.observed.where(table.observed.isin(set(legend) - {9}))
                legend_table = pd.DataFrame([{"LAS code": k, "Facies": name,
                                              "Model equivalents": ", ".join(str(m) for m, equivalent in mapping.items() if equivalent == k),
                                              "Colour": colour} for k, (name, colour) in legend.items()])
                with st.expander("Petrel facies legend and model equivalents", expanded=True):
                    st.dataframe(legend_table.style.map(lambda c: f"background-color: {c}", subset=["Colour"]), hide_index=True)
                    st.caption("Model predictions are plotted in LAS codes. Regional FA1, FA2 and FA3 include their lettered subdivisions. None, unknown LAS codes and unmapped model predictions are excluded from the match percentage.")
            fig = go.Figure()
            for col in ["observed", "modelled"]:
                fig.add_scatter(
                    x=table[col],
                    y=table.depth_m,
                    name=col.title(),
                    mode="markers" if template != "Model codes" else "lines+markers",
                    **({"marker": {"color": [legend[v][1] if v in legend else "#aaaaaa" for v in table[col]]},
                        "text": [legend[v][0] if v in legend else "" for v in table[col]]} if template != "Model codes" else {}),
                )
            fig.update_layout(
                xaxis_title=prop,
                yaxis_title="Vertical depth (m)",
                yaxis_autorange="reversed",
            )
            st.plotly_chart(fig, key=key + "tie")
            residuals(table, key + "w", prop == "Environmental facies")
