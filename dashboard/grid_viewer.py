"""Streamlit controls for the unsampled GRDECL cell-surface viewer."""

from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from grdecl_mesh import load_grid, load_property, mesh_figure


@st.cache_data(show_spinner=False, max_entries=3)
def cached_grid(path, mtime_ns, size):
    return load_grid(path)


@st.cache_data(show_spinner=False, max_entries=8)
def cached_property(path, mtime_ns, size, keyword, shape):
    return load_property(path, keyword, shape)


def render_grid_crossplot(path, df, names, key, *, values_from_table=False, **style):
    from property_crossplot import cell_frame, linked_property, render_crossplot

    path = Path(path)
    stamp = path.stat()
    grid = cached_grid(str(path), stamp.st_mtime_ns, stamp.st_size)

    def load_frame(wanted):
        properties = {}
        for name in wanted:
            values = None
            if not values_from_table or name not in df:
                values = cached_property(
                    str(path), stamp.st_mtime_ns, stamp.st_size, name, grid.shape
                )
            if values is None:
                values = linked_property(df, name, grid.shape)
            if values is None:
                raise ValueError(f"{name}: no cell-linked values are available")
            properties[name] = values
        return cell_frame(grid.active, properties)

    render_crossplot(names, load_frame, key, **style)


def render_grid_viewer(
    path,
    df,
    property_key,
    view,
    key,
    *,
    discrete_check,
    palette_reader,
    default_colour,
    facies_label,
    continuous_limits=None,
    colorscale="Viridis",
    values_from_table=False,
):
    path = Path(path)
    stamp = path.stat()
    try:
        with st.spinner("Loading grid cell geometry…"):
            grid = cached_grid(str(path), stamp.st_mtime_ns, stamp.st_size)
            values = (
                None
                if values_from_table
                else cached_property(
                    str(path),
                    stamp.st_mtime_ns,
                    stamp.st_size,
                    property_key,
                    grid.shape,
                )
            )
        if values is None:
            # Returned DFN values may live in a results table rather than the
            # geometry file. Join strictly by CellIndex; never by row order.
            if "CellIndex" not in df or property_key not in df:
                st.warning("This property has no values linked to the grid cells.")
                return []
            indices = pd.to_numeric(df["CellIndex"], errors="coerce").to_numpy(
                dtype=float
            )
            raw = pd.to_numeric(df[property_key], errors="coerce").to_numpy(dtype=float)
            good = (
                np.isfinite(indices)
                & (indices == np.floor(indices))
                & (indices >= 0)
                & (indices < grid.active.size)
            )
            values = np.full(grid.shape, np.nan)
            values.ravel()[indices[good].astype(int)] = raw[good]
            st.caption(
                "Showing only returned values linked by CellIndex; cells without a result are omitted."
            )
        # Keep the chart at a stable element position as slice controls change.
        with st.container():
            values = values.copy()
            values[np.isin(values, [-999.0, -77777.0, 2147483646.0])] = np.nan
            discrete = discrete_check(property_key, values.ravel())
            palette = None
            categories = []
            visible = grid.active.copy()
            if discrete:
                categories = sorted(
                    np.unique(np.rint(values[grid.active & np.isfinite(values)]))
                    .astype(int)
                    .tolist()
                )
                saved = palette_reader()
                palette = {
                    c: saved.get(c, default_colour(pos))
                    for pos, c in enumerate(categories)
                }
                selected = st.multiselect(
                    "Visible facies",
                    categories,
                    default=categories,
                    format_func=facies_label,
                    key=f"{key}_mesh_facies",
                )
                visible &= np.isin(values, selected)
            else:
                valid = values[grid.active & np.isfinite(values)]
                if "perm" in property_key.lower():
                    values[values <= 0] = np.nan
                    valid = np.log10(valid[valid > 0])
                if continuous_limits is None and valid.size:
                    continuous_limits = (float(valid.min()), float(valid.max()))
            nk, nj, ni = grid.shape

            def layer(axis, maximum, default=1):
                if maximum == 1:
                    st.caption(f"{axis} layer: 1")
                    return 1
                return st.slider(
                    f"{axis} layer",
                    1,
                    maximum,
                    min(default, maximum),
                    key=f"{key}_mesh_{axis}",
                )

            k, j, i = np.indices(grid.shape)
            exaggeration = 1.0
            section_axis = None
            if view == "Map viewer":
                selected = layer("K", nk)
                visible &= k == selected - 1
            elif view == "Cross-section":
                axis = st.selectbox(
                    "Cell section", ["I", "J", "K"], key=f"{key}_mesh_section_axis"
                )
                section_axis = axis
                axis_values, maximum = {"I": (i, ni), "J": (j, nj), "K": (k, nk)}[axis]
                visible &= axis_values == layer(axis, maximum, max(1, maximum // 2)) - 1
                exaggeration = st.slider(
                    "Vertical exaggeration", 1.0, 100.0, 20.0, 1.0, key=f"{key}_mesh_ve"
                )
            else:
                exaggeration = st.slider(
                    "Vertical exaggeration", 1.0, 100.0, 20.0, 1.0, key=f"{key}_mesh_ve"
                )
                mode = st.selectbox(
                    "Grid display",
                    ["Full model", "Cutaway", "I layer", "J layer", "K layer"],
                    key=f"{key}_mesh_mode",
                )
                if mode == "Cutaway":
                    cut_i = layer("I", ni, max(1, ni // 2))
                    cut_j = layer("J", nj, max(1, nj // 2))
                    visible &= ~((i < cut_i) & (j < cut_j))
                elif mode != "Full model":
                    axis = mode[0]
                    section_axis = axis
                    axis_values, maximum = {"I": (i, ni), "J": (j, nj), "K": (k, nk)}[
                        axis
                    ]
                    visible &= axis_values == layer(axis, maximum) - 1
                if nk > 1:
                    lo, hi = st.slider(
                        "K layer range", 1, nk, (1, nk), key=f"{key}_mesh_k_range"
                    )
                    visible &= (k >= lo - 1) & (k < hi)
        fig, count, faces = mesh_figure(
            grid,
            values,
            visible=visible,
            palette=palette,
            labels={c: facies_label(c) for c in categories},
            limits=continuous_limits,
            colorscale=colorscale,
            logarithmic="perm" in property_key.lower(),
            exaggeration=exaggeration,
            top_only=view == "Map viewer",
            revision=f"{path}:{stamp.st_mtime_ns}:{view}:{section_axis}",
            title=property_key,
            section_axis=section_axis,
        )
        if not faces:
            st.info("No active cells with valid values match the current selection.")
            return categories
        from grid_plot import grid_plot

        grid_plot(
            fig,
            key=f"{key}_grid_mesh",
            revision=f"{path}:{stamp.st_mtime_ns}:{view}:{section_axis}",
        )
        st.caption(
            f"{ni} × {nj} × {nk} grid · {count:,} selected active cells · {faces:,} exposed faces. "
            "Full-resolution geometry; point preview limits do not apply. Drag to rotate, scroll to zoom, hover for I/J/K and values."
            if view != "Map viewer"
            else f"K={selected} · {count:,} active cells · true cell top faces. Scroll to zoom; hover for I/J/K and values."
        )
        return categories
    except (ValueError, OSError, KeyError) as exc:
        st.error(f"Could not display grid cells: {exc}")
        return []
