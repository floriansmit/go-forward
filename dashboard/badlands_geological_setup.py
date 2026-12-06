"""Geological observations and time-dependent source inputs for the web model builder."""

import io
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from scipy.interpolate import RegularGridInterpolator

from badlands_design import read_numbers
from badlands_fsm import regular_grid
from badlands_supply import PROFILE_NAMES, inlet_footprint


def xyz_grid(upload):
    data = read_numbers(upload.getvalue(), 3)
    x, y, order = regular_grid(data)
    return x, y, data[order, 2].reshape(len(y), len(x))


def pick_coordinates(fig, xs, ys, chart_key, x_key, y_key):
    """Use a Plotly point selection to update the existing coordinate controls."""
    sample_x = xs[np.unique(np.linspace(0, len(xs) - 1, min(len(xs), 70), dtype=int))]
    sample_y = ys[np.unique(np.linspace(0, len(ys) - 1, min(len(ys), 70), dtype=int))]
    xx, yy = np.meshgrid(sample_x, sample_y)
    fig.add_scattergl(
        x=xx.ravel(),
        y=yy.ravel(),
        mode="markers",
        marker=dict(size=5, color="#589499", opacity=0.45),
        showlegend=False,
    )
    fig.update_layout(
        clickmode="event+select",
        xaxis_title="Model X (m)",
        yaxis_title="Model Y (m)",
        yaxis_scaleanchor="x",
    )

    def selected():
        points = st.session_state[chart_key]["selection"]["points"]
        if points:
            st.session_state[x_key] = float(points[-1]["x"])
            st.session_state[y_key] = float(points[-1]["y"])

    st.plotly_chart(fig, key=chart_key, on_select=selected, selection_mode="points")


def domain_map(xs, ys, key, assets, imported):
    fig = go.Figure()
    with st.expander("Domain map layers"):
        wells = st.file_uploader(
            "Wells CSV (well, x_m, y_m)", type="csv", key=key + "wells"
        )
        horizon = st.file_uploader(
            "Seismic horizon XYZ", type=["xyz", "csv", "txt"], key=key + "horizon"
        )
        culture = st.file_uploader(
            "Cultural boundaries (projected GeoJSON)",
            type=["geojson", "json"],
            key=key + "culture",
        )
        st.caption("Use the model coordinate system in metres for all layers.")
    if horizon:
        x, y, z = xyz_grid(horizon)
        ix, iy = max(1, len(x) // 200), max(1, len(y) // 200)
        fig.add_heatmap(
            x=x[::ix], y=y[::iy], z=z[::iy, ::ix], colorbar_title="Horizon (m)"
        )
        assets["domain_horizon.xyz"] = horizon.getvalue()
    if culture:
        obj = json.loads(culture.getvalue())
        for feature in obj.get("features", [obj]):
            geom = feature.get("geometry", feature)
            kind = geom.get("type")
            coords = geom.get("coordinates", [])
            if kind == "LineString":
                lines = [coords]
            elif kind in ("MultiLineString", "Polygon"):
                lines = coords
            elif kind == "MultiPolygon":
                lines = [ring for poly in coords for ring in poly]
            else:
                raise ValueError(
                    "Use GeoJSON linework or polygon outlines in model coordinates."
                )
            for line in lines:
                arr = np.asarray(line, dtype=float)
                if arr.ndim != 2 or arr.shape[1] < 2:
                    raise ValueError("Cultural linework needs XY coordinates.")
                fig.add_scatter(
                    x=arr[:, 0],
                    y=arr[:, 1],
                    mode="lines",
                    line_color="#875e42",
                    showlegend=False,
                )
        assets["domain_culture.geojson"] = culture.getvalue()
    if wells:
        frame = pd.read_csv(io.BytesIO(wells.getvalue()))
        if not {"x_m", "y_m", "well"} <= set(frame):
            raise ValueError("Wells CSV needs well, x_m and y_m.")
        fig.add_scatter(
            x=frame.x_m, y=frame.y_m, text=frame.well, mode="markers+text", name="Wells"
        )
        assets["domain_wells.csv"] = wells.getvalue()
    for axis, other, vertical in ((xs, ys, True), (ys, xs, False)):
        xx, yy = [], []
        for v in axis[
            np.unique(np.linspace(0, len(axis) - 1, min(len(axis), 35), dtype=int))
        ]:
            xx.extend([v, v, None])
            yy.extend([other[0], other[-1], None])
        fig.add_scatter(
            x=xx if vertical else yy,
            y=yy if vertical else xx,
            mode="lines",
            line=dict(color="#408184", width=1),
            showlegend=False,
            hoverinfo="skip",
        )
    fig.update_layout(
        xaxis_title="Model X (m)",
        yaxis_title="Model Y (m)",
        yaxis_scaleanchor="x",
        height=370,
    )
    if not imported and st.toggle(
        "Place domain origin by selecting a map point", key=key + "place_origin"
    ):
        pick_coordinates(
            fig, xs, ys, key + "domain_pick", key + "origin_x", key + "origin_y"
        )
    else:
        st.plotly_chart(fig, key=key + "domainplot")


def cumulative_history(key, start, end, xs, ys, assets):
    uploads = st.file_uploader(
        "Cumulative subsidence grids (XYZ, metres positive down)",
        type=["xyz", "csv", "txt"],
        accept_multiple_files=True,
        key=key + "cumulative",
    )
    st.caption(
        "Assign each grid its geological age. Movement is linear between dated maps and stops after the youngest map."
    )
    dated = []
    for f in uploads:
        age = st.number_input(
            f"Age of {f.name} (Ma)",
            min_value=end,
            max_value=start,
            value=end,
            format="%.6f",
            key=key + "cumage" + f.name,
        )
        dated.append((age, f))
    previous = np.zeros(len(xs) * len(ys))
    prior = start
    history, events = [], []
    for i, (age, f) in enumerate(sorted(dated, key=lambda pair: -pair[0])):
        if age >= prior:
            raise ValueError(
                "Cumulative maps need unique ages younger than the initial surface."
            )
        x, y, z = xyz_grid(f)
        sampler = RegularGridInterpolator(
            (y, x), z, bounds_error=False, fill_value=np.nan
        )
        current = sampler((ys[:, None], xs[None, :])).ravel()
        if not np.isfinite(current).all():
            raise ValueError(f"{f.name} must cover the model domain.")
        a, b = [round((start - v) * 1e6, 8) for v in (prior, age)]
        if b <= a:
            raise ValueError(
                "Choose distinct geological ages for the cumulative grids."
            )
        events.append(dict(start_yr=a, end_yr=b, rate=(current - previous) / (b - a)))
        path = f"cumulative_{i + 1}.xyz"
        assets[path] = f.getvalue()
        history.append(
            dict(
                older_Ma=prior, younger_Ma=age, map_file=f.name, asset="geology/" + path
            )
        )
        prior, previous = age, current
    return history, events


def depth_references(key, markers, assets):
    result = []
    files = st.file_uploader(
        "Present-day depth grids (XYZ, metres positive down)",
        type=["xyz", "csv", "txt"],
        accept_multiple_files=True,
        key=key + "depthrefs",
    )
    if files and not markers:
        raise ValueError("Define markers in Age framework before tying depth grids.")
    for i, f in enumerate(files):
        marker = st.selectbox(
            f"Marker for {f.name}", list(markers), key=key + "depthmarker" + f.name
        )
        x, y, z = xyz_grid(f)
        path = f"present_depth_{i + 1}.xyz"
        assets[path] = f.getvalue()
        result.append(
            dict(
                marker=marker,
                age_Ma=markers[marker],
                file=f.name,
                asset="geology/" + path,
            )
        )
        with st.expander(f"{marker} · {f.name}"):
            sx, sy = max(1, len(x) // 200), max(1, len(y) // 200)
            fig = go.Figure(
                go.Heatmap(
                    x=x[::sx], y=y[::sy], z=z[::sy, ::sx], colorbar_title="Depth (m)"
                )
            )
            fig.update_yaxes(scaleanchor="x")
            st.plotly_chart(fig, key=key + "depthpreview" + str(i))
    return result


def distributed_rivers(rows, xs, ys, key):
    """Keep authored intervals and compile their footprints into native per-site fluxes."""
    expanded, recipes, totals = [], [], []
    for i, row in enumerate(rows):
        prefix = key + "footprint" + str(i)
        with st.expander(
            f"{row['inlet']} · source footprint · {row['start_yr']:g}–{row['end_yr']:g} yr"
        ):
            shape = st.selectbox("Spatial profile", PROFILE_NAMES, key=prefix + "shape")
            profile = dict(shape=shape)
            if shape != "Point":
                cols = st.columns(3)
                profile["width_m"] = cols[0].number_input(
                    "Full width (m)",
                    min_value=0.01,
                    value=float(3 * (xs[1] - xs[0])),
                    key=prefix + "width",
                )
                profile["bearing_deg"] = cols[1].number_input(
                    "Line bearing (°)",
                    0.0,
                    180.0,
                    90.0,
                    key=prefix + "bearing",
                    help="Clockwise from model north along the source line.",
                )
                if shape == "Gaussian":
                    profile["sigma_pct"] = cols[2].slider(
                        "Gaussian spread (% of width)", 1, 100, 20, key=prefix + "sigma"
                    )
            sites = inlet_footprint(
                xs, ys, float(row["x_m"]), float(row["y_m"]), profile
            )
            if shape != "Point":
                peak = max(w for x, y, w in sites)
                fig = go.Figure(
                    go.Scatter(
                        x=[x for x, y, w in sites],
                        y=[y for x, y, w in sites],
                        customdata=[100 * w for x, y, w in sites],
                        mode="lines+markers",
                        marker_size=[8 + 24 * w / peak for x, y, w in sites],
                        hovertemplate="X %{x}, Y %{y}<br>Share %{customdata:.2f}%",
                    )
                )
                fig.update_layout(
                    xaxis_title="Model X (m)",
                    yaxis_title="Model Y (m)",
                    yaxis_scaleanchor="x",
                    height=260,
                )
                st.plotly_chart(fig, key=prefix + "preview")
        recipes.append(dict(row, profile=profile))
        for x, y, weight in sites:
            expanded.append(
                dict(
                    row,
                    x_m=x,
                    y_m=y,
                    water_m3_s=row["water_m3_s"] * weight,
                    load_Mt_yr=row["load_Mt_yr"] * weight,
                )
            )
    ages = sorted({r[k] for r in rows for k in ("start_yr", "end_yr")})
    for a, b in zip(ages, ages[1:]):
        active = [r for r in rows if r["start_yr"] <= a and r["end_yr"] >= b]
        if active:
            totals.append(
                {
                    "Start (yr)": a,
                    "End (yr)": b,
                    "Water (m³/s)": sum(r["water_m3_s"] for r in active),
                    "Sediment (Mt/yr)": sum(r["load_Mt_yr"] for r in active),
                }
            )
    if totals:
        with st.expander("Interval supply totals"):
            st.dataframe(pd.DataFrame(totals), hide_index=True)
    return expanded, recipes


def saved_inlet_totals(run):
    """Sum compiled class and site records over each active solver interval."""
    import xml.etree.ElementTree as ET
    from collections import defaultdict
    from badlands_supply import SECONDS_PER_YEAR

    changes = defaultdict(list)
    for river in ET.parse(run / "model.xml").findall("rivers/river"):
        xy = tuple(float(river.findtext(tag)) for tag in ("rposX", "rposY"))
        water = float(river.findtext("rQw")) / SECONDS_PER_YEAR
        load = float(river.findtext("rQs"))
        for tag, sign in (("rstart", 1), ("rend", -1)):
            changes[float(river.findtext(tag))].append(
                (xy, sign, sign * water, sign * load)
            )
    counts = defaultdict(int)
    water = load = 0.0
    times = sorted(changes)
    rows = []
    for a, b in zip(times, times[1:]):
        for xy, n, q, m in changes[a]:
            counts[xy] += n
            if counts[xy] == 0:
                del counts[xy]
            water += q
            load += m
        if counts:
            rows.append(
                {
                    "Start (yr)": a,
                    "End (yr)": b,
                    "Inlet locations": len(counts),
                    "Water (m³/s)": water,
                    "Sediment (Mt/yr)": load,
                }
            )
    return rows
