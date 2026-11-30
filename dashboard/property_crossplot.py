"""Matched-cell property comparisons shared by all workflow profiles."""

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

NULLS = [-999.0, -77777.0, 2147483646.0]


def cell_frame(active, properties):
    """Preserve Eclipse I-fastest identity, including gaps in active cells."""
    active = np.asarray(active, dtype=bool)
    k, j, i = np.indices(active.shape)
    mask = active.ravel()
    frame = pd.DataFrame(
        {
            "CellIndex": np.flatnonzero(mask),
            "I": i.ravel()[mask] + 1,
            "J": j.ravel()[mask] + 1,
            "K": k.ravel()[mask] + 1,
        }
    )
    for name, values in properties.items():
        values = np.asarray(values, dtype=float)
        if values.shape != active.shape:
            raise ValueError(f"{name}: property shape does not match the grid")
        frame[name] = values.ravel()[mask]
    return frame


def linked_property(table, name, shape):
    """Join result values by CellIndex; ambiguous duplicate results are rejected."""
    if "CellIndex" not in table or name not in table:
        return None
    indices = pd.to_numeric(table["CellIndex"], errors="coerce")
    valid = (
        indices.notna()
        & (indices == np.floor(indices))
        & indices.between(0, np.prod(shape) - 1)
    )
    pairs = pd.DataFrame(
        {
            "id": indices[valid].astype(int),
            "value": pd.to_numeric(table.loc[valid, name], errors="coerce"),
        }
    )
    if (pairs.groupby("id")["value"].nunique(dropna=False) > 1).any():
        raise ValueError(f"{name}: conflicting values for the same CellIndex")
    pairs = pairs.drop_duplicates("id")
    result = np.full(shape, np.nan)
    result.ravel()[pairs["id"].to_numpy()] = pairs["value"].to_numpy()
    return result


def filter_frame(frame, x, y, colour=None, *, facies=None, bounds=None, log_axes=()):
    """Clean only selected properties; real zeros and negative elevations survive."""
    frame = frame.copy()
    fields = list(dict.fromkeys([x, y, *([colour] if colour else []), *(bounds or {})]))
    for name in fields:
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
        frame.loc[frame[name].isin(NULLS) | ~np.isfinite(frame[name]), name] = np.nan
    valid = frame[fields].notna().all(axis=1)
    if facies is not None and colour:
        valid &= frame[colour].isin(facies)
    for name, (low, high) in (bounds or {}).items():
        valid &= frame[name].between(low, high)
    for name in log_axes:
        valid &= frame[name] > 0
    return frame.loc[valid].copy()


@st.fragment
def render_crossplot(
    names, load_frame, key, *, palette_reader, facies_label, default_colour
):
    """Load only chosen arrays; controls rerun independently of the 3D preview."""
    names = list(dict.fromkeys(names))
    if len(names) < 2:
        st.info("At least two numeric properties are needed for a cross-plot.")
        return
    upper = {name.upper(): name for name in names}
    x_default = upper.get("WATER", names[0])
    y_default = upper.get("BATHYMETRY", next(n for n in names if n != x_default))
    cols = st.columns(3)
    x = cols[0].selectbox(
        "X property", names, index=names.index(x_default), key=key + "_x"
    )
    y = cols[1].selectbox(
        "Y property", names, index=names.index(y_default), key=key + "_y"
    )
    colours = ["None", *names]
    colour = cols[2].selectbox(
        "Colour by",
        colours,
        index=colours.index(upper["FACIES"]) if "FACIES" in upper else 0,
        key=key + "_colour",
    )
    colour = None if colour == "None" else colour
    filter_name = st.selectbox("Range filter", ["None", *names], key=key + "_filter")
    wanted = list(
        dict.fromkeys(
            [
                x,
                y,
                *([colour] if colour else []),
                *([filter_name] if filter_name != "None" else []),
            ]
        )
    )
    try:
        frame = load_frame(wanted)
    except (ValueError, OSError, KeyError) as exc:
        st.error(f"Cross-plot: {exc}")
        return
    discrete = colour is not None and "FACIES" in colour.upper()
    selected = None
    palette = {}
    if discrete:
        valid = pd.to_numeric(frame[colour], errors="coerce")
        categories = sorted(
            valid[np.isfinite(valid) & ~valid.isin(NULLS)].unique().tolist()
        )
        selected = st.multiselect(
            "Cross-plot facies",
            categories,
            default=categories,
            format_func=lambda c: f"{int(c)} · {facies_label(int(c))}",
            key=key + "_facies",
        )
        saved = palette_reader()
        palette = {
            str(c): saved.get(int(c), default_colour(pos))
            for pos, c in enumerate(categories)
        }
    bounds = {}
    if filter_name != "None":
        values = pd.to_numeric(frame[filter_name], errors="coerce")
        values = values[np.isfinite(values) & ~values.isin(NULLS)]
        if not values.empty:
            cols = st.columns(2)
            # Include the property in keys so changing the filter resets its bounds.
            low = cols[0].number_input(
                "Minimum (inclusive)",
                value=float(values.min()),
                key=key + "_min_" + filter_name,
            )
            high = cols[1].number_input(
                "Maximum (inclusive)",
                value=float(values.max()),
                key=key + "_max_" + filter_name,
            )
            bounds[filter_name] = (low, high)
    cols = st.columns(3)
    xscale = cols[0].selectbox(
        "X scale", ["Linear", "Logarithmic", "Signed log"], key=key + "_xs"
    )
    yscale = cols[1].selectbox(
        "Y scale", ["Linear", "Logarithmic", "Signed log"], key=key + "_ys"
    )
    reverse = cols[2].checkbox(
        "Reverse Y (depth downward)",
        value=y.upper() == "BATHYMETRY",
        key=key + "_reverse_" + y,
    )
    filtered = filter_frame(
        frame,
        x,
        y,
        colour,
        facies=selected,
        bounds=bounds,
        log_axes=[
            name for name, scale in [(x, xscale), (y, yscale)] if scale == "Logarithmic"
        ],
    )
    st.caption(
        f"{len(filtered):,} of {len(frame):,} available active cells match. Values use each property's stored units; no scalar unit conversion is assumed. Logarithmic axes exclude zero and negative values; Signed log retains them."
    )
    if filtered.empty:
        st.info("No cells match these properties and filters.")
        return
    # Statistics and download always use the full matched population.
    shown = filtered.sample(n=min(75000, len(filtered)), random_state=0).copy()
    if len(shown) < len(filtered):
        st.caption(
            f"Displaying a reproducible sample of {len(shown):,} points; counts and CSV include every matching cell."
        )
    for axis, name, scale in [("_plot_x", x, xscale), ("_plot_y", y, yscale)]:
        shown[axis] = (
            np.sign(shown[name]) * np.log10(1 + np.abs(shown[name]))
            if scale == "Signed log"
            else shown[name]
        )
    plot_colour = colour
    if discrete:
        shown["_facies"] = shown[colour].map(str)
        plot_colour = "_facies"
    hover = list(
        dict.fromkeys([c for c in ["CellIndex", "I", "J", "K", *wanted] if c in shown])
    )
    fig = px.scatter(
        shown,
        x="_plot_x",
        y="_plot_y",
        color=plot_colour,
        color_discrete_map=palette,
        hover_data=hover,
        render_mode="webgl",
        opacity=0.65,
    )
    if discrete:
        for trace in fig.data:
            trace.name = (
                f"{int(float(trace.name))} · {facies_label(int(float(trace.name)))}"
            )
    fig.update_traces(marker_size=4)
    fig.update_layout(
        height=580,
        dragmode="pan",
        legend_title_text=colour or "",
        xaxis_title=x + (" · sign(v) log10(1+|v|)" if xscale == "Signed log" else ""),
        yaxis_title=y + (" · sign(v) log10(1+|v|)" if yscale == "Signed log" else ""),
    )
    fig.update_xaxes(type="log" if xscale == "Logarithmic" else "linear")
    fig.update_yaxes(
        type="log" if yscale == "Logarithmic" else "linear",
        autorange="reversed" if reverse else True,
    )
    if st.checkbox("Show comparison thresholds", key=key + "_thresholds"):
        cols = st.columns(2)
        xline = cols[0].number_input(
            "X threshold (stored units)",
            value=100.0 if x.upper() == "WATER" else float(filtered[x].median()),
            key=key + "_xline_" + x,
        )
        yline = cols[1].number_input(
            "Y threshold (stored units)",
            value=10.0 if y.upper() == "BATHYMETRY" else float(filtered[y].median()),
            key=key + "_yline_" + y,
        )
        for name, value, scale, vertical in [
            (x, xline, xscale, True),
            (y, yline, yscale, False),
        ]:
            if scale == "Logarithmic" and value <= 0:
                st.caption(f"{name}: a logarithmic threshold must be positive.")
                continue
            position = (
                float(np.sign(value) * np.log10(1 + abs(value)))
                if scale == "Signed log"
                else value
            )
            options = {
                "line_dash": "dash",
                "line_color": "#888888",
                "annotation_text": f"{name} = {value:g}",
            }
            if vertical:
                fig.add_vline(x=position, **options)
            else:
                fig.add_hline(y=position, **options)
    st.plotly_chart(
        fig,
        width="stretch",
        key=key + "_chart",
        config={"scrollZoom": True, "displaylogo": False},
    )
    st.caption(
        "Drag to pan, scroll to zoom, hover for cell values, and double-click to reset. Click legend entries to hide facies; use the facies filter to update counts and the export."
    )
    if discrete:
        counts = filtered.groupby(colour).size().rename("Cells").to_frame()
        counts["Cell fraction (%)"] = 100 * counts["Cells"] / len(filtered)
        st.dataframe(counts, width="stretch")
    st.download_button(
        "Download matching cells (CSV)",
        filtered.to_csv(index=False).encode("utf-8"),
        file_name="crossplot_cells.csv",
        mime="text/csv",
        key=key + "_download",
        on_click="ignore",
    )
