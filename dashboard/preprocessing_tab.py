"""Bulk depositional-grid import, horizon previews and present-day handoff."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from depth_preprocessing import (
    catalogue,
    default_grid_indices,
    discover_packages,
    export_batch,
    export_names,
    grid_from_nodes,
    horizon_depth_order,
    install_batch,
    prepare_batch,
    read_horizon,
    read_resqml,
    validate_companions,
)
from grdecl_mesh import mesh_figure


@st.cache_data(max_entries=64, show_spinner=False)
def cached_catalogue(path, mtime, size):
    return catalogue(path)


def catalogue_snapshot(path):
    path = Path(path)
    stamp = path.stat()
    rows = cached_catalogue(str(path), stamp.st_mtime_ns, stamp.st_size)
    validate_companions(rows)
    return rows


@st.cache_data(max_entries=2, show_spinner=False)
def cached_source(row_json, signatures):
    return read_resqml(json.loads(row_json))


def source_arrays(row):
    files = [Path(row["epc"]), *(Path(p) for p in row["proxies"].values())]
    signatures = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in files)
    return cached_source(json.dumps(row, sort_keys=True), signatures)


def save_uploads(files, folder, progress=None):
    folder.mkdir(parents=True, exist_ok=False)
    result = []
    for index, f in enumerate(files):
        if progress:
            progress(
                index / len(files), f"Saving file {index + 1}/{len(files)}: {f.name}"
            )
        path = folder / Path(f.name).name
        with path.open("xb") as target:
            target.write(f.getbuffer())
        result.append(str(path))
    if progress:
        progress(1.0, f"{len(files)} files saved")
    return result


def plot_horizons(top, base, key, ve=20.0):
    from grid_plot import grid_plot

    fig = go.Figure()
    for surface, name, colour in [(top, "Top", "#38a6c6"), (base, "Base", "#dd9744")]:
        if surface["shape"]:
            fig.add_trace(
                go.Surface(
                    x=surface["x"],
                    y=surface["y"],
                    z=-surface["z"],
                    name=name,
                    colorscale=[[0, colour], [1, colour]],
                    showscale=False,
                    opacity=0.8,
                    showlegend=True,
                    connectgaps=False,
                    hovertemplate=name
                    + "<br>X: %{x:.1f}<br>Y: %{y:.1f}<br>Depth: %{customdata:.1f} m<extra></extra>",
                    customdata=surface["z"],
                )
            )
        else:
            from scipy.spatial import Delaunay

            xy = np.column_stack((surface["x"], surface["y"]))
            triangles = Delaunay(xy).simplices
            fig.add_trace(
                go.Mesh3d(
                    x=xy[:, 0],
                    y=xy[:, 1],
                    z=-surface["z"],
                    i=triangles[:, 0],
                    j=triangles[:, 1],
                    k=triangles[:, 2],
                    name=name,
                    color=colour,
                    opacity=0.8,
                    showlegend=True,
                )
            )
    fig.update_layout(
        height=650,
        scene={
            "aspectmode": "data",
            "xaxis_title": "X (m)",
            "yaxis_title": "Y (m)",
            "zaxis_title": "Z (m; depth = −Z)",
        },
        margin={"l": 0, "r": 0, "t": 20, "b": 50},
    )
    coordinates = np.concatenate(
        [
            np.column_stack((s["x"].ravel(), s["y"].ravel(), s["z"].ravel()))
            for s in (top, base)
        ]
    )
    span = np.nanmax(coordinates, axis=0) - np.nanmin(coordinates, axis=0)
    aspect = np.maximum(span, 1e-6) * [1, 1, ve]
    aspect /= aspect.max()
    fig.update_layout(
        scene={
            "aspectmode": "manual",
            "aspectratio": dict(zip(("x", "y", "z"), aspect)),
        }
    )
    grid_plot(fig, key=key, revision=key)


def grid_preview(
    nodes,
    props,
    active,
    key,
    palette_reader,
    facies_label,
    default_colour,
    *,
    mode="Full grid",
    ve=20.0,
    layer=1,
):
    from grid_plot import grid_plot

    grid = grid_from_nodes(nodes, active)
    property_key = next((k for k in props if "FACIES" in k), next(iter(props), None))
    values = (
        props[property_key].astype(float).copy()
        if property_key
        else np.zeros(active.shape)
    )
    values[np.isin(values, [-999.0, -77777.0, 2147483646.0])] = np.nan
    palette = None
    labels = {}
    if property_key and "FACIES" in property_key:
        codes = np.unique(values[np.isfinite(values)]).astype(int)
        saved = palette_reader()
        palette = {
            int(c): saved.get(int(c), default_colour(i)) for i, c in enumerate(codes)
        }
        labels = {int(c): facies_label(int(c)) for c in codes}
    k, j, i = np.indices(active.shape)
    visible = active.copy()
    axis = None
    if mode == "Cutaway":
        visible &= ~(
            (i < max(1, active.shape[2] // 2)) & (j < max(1, active.shape[1] // 2))
        )
    elif mode in ("I layer", "J layer", "K layer"):
        axis = mode[0]
        visible &= {"I": i, "J": j, "K": k}[axis] == layer - 1
    fig, _, _ = mesh_figure(
        grid,
        values,
        visible=visible,
        palette=palette,
        labels=labels,
        exaggeration=ve,
        section_axis=axis,
        revision=key + mode,
        title=property_key or "Geometry",
    )
    grid_plot(fig, key=key, revision=key + mode)


@st.fragment
def render_preprocessing_tab(
    project,
    source_dir,
    *,
    palette_reader,
    facies_label,
    default_colour,
    folder_picker,
    file_picker,
):
    work = Path(project) / "Pre-processing"
    work.mkdir(parents=True, exist_ok=True)
    Path(source_dir).mkdir(parents=True, exist_ok=True)
    registry_path = work / "inputs.json"
    registry = (
        json.loads(registry_path.read_text(encoding="utf-8"))
        if registry_path.exists()
        else {"epc": [], "horizons": []}
    )
    prefix = f"pre::{Path(project).name}::"
    st.subheader("Pre-processing · present-day depth")
    st.caption(
        "Import paired RESQML EPC/HDF files, select top and base horizons, then stretch or squeeze the depositional layers to present-day depth. Facies and scalar properties are preserved."
    )
    with st.expander(
        "Import RESQML packages and horizons", expanded=not registry["epc"]
    ):
        st.caption(
            "For large local batches, load a folder to read the files in place. Browser uploads support up to 2 GB per RESQML file."
        )
        folder_field, browse = st.columns([5, 1], vertical_alignment="bottom")
        with folder_field:
            folder = st.text_input(
                "Local RESQML folder",
                key=prefix + "folder",
                help="Browse to a folder, or paste its path. EPC packages and their HDF companions are read in place.",
            )
        with browse:
            st.button(
                "Browse...",
                key=prefix + "browse_folder",
                icon=":material/folder_open:",
                width="stretch",
                on_click=folder_picker,
                kwargs={
                    "selection_key": prefix + "folder",
                    "error_key": prefix + "browse_error",
                    "title": "Select folder containing RESQML EPC and HDF files",
                },
            )
        if st.session_state.get(prefix + "browse_error"):
            st.error(st.session_state[prefix + "browse_error"])
        if st.button(
            "Load RESQML folder",
            key=prefix + "load_folder",
            disabled=not folder.strip(),
        ):
            try:
                with st.status("Loading RESQML folder...", expanded=True) as status:
                    bar = st.progress(0.0, text="Scanning folder...")
                    packages_in_folder = discover_packages(
                        folder.strip().strip('"'),
                        progress=lambda value, message: bar.progress(
                            value, text=message
                        ),
                        catalogue_reader=catalogue_snapshot,
                    )
                    status.update(
                        label=f"{len(packages_in_folder)} EPC/HDF packages validated",
                        state="complete",
                        expanded=False,
                    )
                added = [p for p in packages_in_folder if p not in registry["epc"]]
                registry["epc"].extend(added)
                registry_path.write_text(
                    json.dumps(registry, indent=2), encoding="utf-8"
                )
                st.session_state[prefix + "folder_notice"] = (
                    f"{len(added)} RESQML packages added. HDF files are read in place."
                )
            except (ValueError, OSError, KeyError, BadZipFile) as exc:
                st.error(str(exc))
        if st.session_state.get(prefix + "folder_notice"):
            st.success(st.session_state[prefix + "folder_notice"])
        packages = st.file_uploader(
            "RESQML files (.epc plus matching .h5/.hdf5)",
            type=["epc", "h5", "hdf5"],
            accept_multiple_files=True,
            max_upload_size=2048,
            key=prefix + "packages",
        )
        if st.button(
            "Save uploaded RESQML files",
            disabled=not packages,
            key=prefix + "save_packages",
        ):
            try:
                with st.status(
                    "Saving uploaded RESQML files...", expanded=True
                ) as status:
                    bar = st.progress(0.0, text="Starting file save...")
                    paths = save_uploads(
                        packages,
                        work / "inputs" / uuid4().hex,
                        progress=lambda value, message: bar.progress(
                            value, text=message
                        ),
                    )
                    status.update(
                        label=f"{len(paths)} files saved",
                        state="complete",
                        expanded=False,
                    )
                registry["epc"] += [
                    p for p in paths if Path(p).suffix.lower() == ".epc"
                ]
                registry_path.write_text(
                    json.dumps(registry, indent=2), encoding="utf-8"
                )
            except (ValueError, OSError) as exc:
                st.error(str(exc))
        st.button(
            "Browse horizon files...",
            icon=":material/file_open:",
            key=prefix + "browse_horizons",
            on_click=file_picker,
            kwargs={
                "selection_key": prefix + "local_horizons",
                "error_key": prefix + "horizon_browse_error",
                "title": "Select top/base depth horizon files",
                "filetypes": [
                    ("Depth horizons", "*.dat *.zmap *.grd *.xyz *.csv *.txt"),
                    ("All files", "*.*"),
                ],
            },
        )
        if st.session_state.get(prefix + "horizon_browse_error"):
            st.error(st.session_state[prefix + "horizon_browse_error"])
        chosen_horizons = st.session_state.get(prefix + "local_horizons", [])
        if chosen_horizons:
            st.caption(
                "Selected horizons: " + ", ".join(Path(p).name for p in chosen_horizons)
            )
        if st.button(
            "Add selected horizons",
            key=prefix + "add_horizons",
            disabled=not chosen_horizons,
        ):
            paths = [Path(p).resolve() for p in chosen_horizons]
            if any(
                not p.is_file()
                or p.suffix.lower()
                not in {".dat", ".zmap", ".grd", ".xyz", ".csv", ".txt"}
                for p in paths
            ):
                st.error("Choose existing ZMAP, XYZ or CSV horizon files.")
            else:
                registry["horizons"] = list(
                    dict.fromkeys([*registry["horizons"], *(str(p) for p in paths)])
                )
                registry_path.write_text(
                    json.dumps(registry, indent=2), encoding="utf-8"
                )
        horizons = st.file_uploader(
            "Depth horizons (ZMAP .dat/.zmap/.grd or numeric XYZ/CSV)",
            type=["dat", "zmap", "grd", "xyz", "csv", "txt"],
            accept_multiple_files=True,
            key=prefix + "horizons",
        )
        if st.button(
            "Save uploaded horizons",
            disabled=not horizons,
            key=prefix + "save_horizons",
        ):
            registry["horizons"] += save_uploads(
                horizons, work / "horizons" / uuid4().hex
            )
            registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
        local = st.text_area(
            "Or add local EPC and horizon paths (one file per line)",
            key=prefix + "local",
            help="Matching HDF companions stay alongside each EPC. Files are read in place.",
        )
        if st.button(
            "Add local files", key=prefix + "add_local", disabled=not local.strip()
        ):
            paths = [
                Path(p.strip().strip('"')).resolve()
                for p in local.splitlines()
                if p.strip()
            ]
            missing = [str(p) for p in paths if not p.is_file()]
            if missing:
                st.error("Files not found: " + ", ".join(missing))
            else:
                for p in paths:
                    kind = "epc" if p.suffix.lower() == ".epc" else "horizons"
                    if str(p) not in registry[kind]:
                        registry[kind].append(str(p))
                registry_path.write_text(
                    json.dumps(registry, indent=2), encoding="utf-8"
                )
    rows = []
    skipped = []
    inventory_progress = (
        st.progress(0.0, text="Reading RESQML package metadata...")
        if registry["epc"]
        else None
    )
    for index, filename in enumerate(registry["epc"]):
        try:
            inventory_progress.progress(
                index / len(registry["epc"]),
                text=f"Reading package {index + 1}/{len(registry['epc'])}: {Path(filename).name}",
            )
            p = Path(filename)
            group = catalogue_snapshot(p)
            rows.extend(group)
        except (ValueError, OSError, KeyError, BadZipFile) as exc:
            skipped.append({"Package": str(filename), "Reason": str(exc)})
    if inventory_progress:
        inventory_progress.progress(
            1.0,
            text=f"{len(registry['epc'])} packages inspected · {len(rows)} grids available",
        )
    if skipped:
        st.warning(
            f"{len(skipped)} incomplete or unreadable packages skipped. Re-add their EPC/HDF pairs or load the complete local folder."
        )
        with st.expander("Skipped package details"):
            st.dataframe(pd.DataFrame(skipped), hide_index=True, width="stretch")
    if not rows:
        st.info("Add one or more EPC packages with their HDF companions to begin.")
        return
    corrections = {
        (row["epc"], fix["declared"], fix["resolved"])
        for row in rows
        for fix in row.get("hdf_reference_fixes", {}).values()
    }
    if corrections:
        st.info(
            "Renamed HDF companions resolved by verifying all referenced dataset IDs. Original files were not modified."
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Package": Path(epc).name,
                        "Stored reference": Path(declared).name,
                        "Verified companion": Path(resolved).name,
                    }
                    for epc, declared, resolved in sorted(corrections)
                ]
            ),
            hide_index=True,
        )
    # Index-based selections must not transfer to different grids after imports change.
    inventory_key = hashlib.sha256(
        json.dumps([(row["epc"], row["uuid"]) for row in rows]).encode("utf-8")
    ).hexdigest()[:16]
    selected = st.multiselect(
        "Grids to fit",
        range(len(rows)),
        default=default_grid_indices(rows),
        format_func=lambda i: (
            f"{Path(rows[i]['epc']).name} · {rows[i]['title']} · {rows[i]['shape'][2]} × {rows[i]['shape'][1]} × {rows[i]['shape'][0]}"
        ),
        key=prefix + "models:" + inventory_key,
    )
    st.caption(
        "The fullest grid for each simulation in each package is selected initially. Simulation numbers are read from grid titles, including packages containing many simulations."
    )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Package": Path(rows[i]["epc"]).name,
                    "Grid": rows[i]["title"],
                    "I": rows[i]["shape"][2],
                    "J": rows[i]["shape"][1],
                    "K": rows[i]["shape"][0],
                    "EPC source XY units": rows[i]["crs"]["ProjectedUom"],
                    "EPC source depth units": rows[i]["crs"]["VerticalUom"],
                    "Geometry working/output units": "m",
                }
                for i in selected
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    if not selected:
        return
    st.caption(
        "Source units above come from the EPC metadata. All grid geometry previews and GRDECL geometry use metres; feet are converted using 1 ft = 0.3048 m. Horizon units are selected separately below."
    )
    preview_index = st.selectbox(
        "Grid to preview",
        selected,
        format_func=lambda i: rows[i]["title"],
        key=prefix + "preview_model:" + inventory_key,
    )
    mode = st.selectbox(
        "Preview display",
        ["Full grid", "Cutaway", "I layer", "J layer", "K layer"],
        key=prefix + "preview_mode",
    )
    ve = st.slider(
        "Preview vertical exaggeration",
        1.0,
        100.0,
        20.0,
        1.0,
        key=prefix + "preview_ve",
    )
    layer = 1
    if mode.endswith("layer"):
        maximum = rows[preview_index]["shape"][{"I": 2, "J": 1, "K": 0}[mode[0]]]
        if maximum > 1:
            layer = st.slider(
                "Preview layer",
                1,
                maximum,
                max(1, maximum // 2),
                key=prefix + "preview_layer",
            )
    try:
        with st.status("Loading selected RESQML grid...", expanded=True) as status:
            bar = st.progress(0.1, text="Reading HDF geometry and scalar properties...")
            nodes, props, active, _ = source_arrays(rows[preview_index])
            bar.progress(
                1.0,
                text=f"{active.size:,} cells loaded; coordinates converted to metres",
            )
            status.update(
                label=f"{active.size:,} cells loaded · working units: metres",
                state="complete",
                expanded=False,
            )
        with (
            st.expander("Preview depositional grid", expanded=True),
            st.spinner("Building 3D cell surfaces..."),
        ):
            grid_preview(
                nodes,
                props,
                active,
                prefix + "source:" + rows[preview_index]["uuid"],
                palette_reader,
                facies_label,
                default_colour,
                mode=mode,
                ve=ve,
                layer=layer,
            )
    except (ValueError, OSError, KeyError) as exc:
        st.error(f"Source preview: {exc}")
        return
    with st.expander("Property cross-plot"):
        if st.checkbox("Show property cross-plot", key=prefix + "show_crossplot"):
            from property_crossplot import cell_frame, render_crossplot

            render_crossplot(
                list(props),
                lambda wanted: cell_frame(
                    active, {name: props[name] for name in wanted}
                ),
                prefix + "crossplot:" + rows[preview_index]["uuid"],
                palette_reader=palette_reader,
                facies_label=facies_label,
                default_colour=default_colour,
            )
    spacing_i = float(
        np.median(np.linalg.norm(np.diff(nodes[0, ..., :2], axis=1), axis=-1))
    )
    spacing_j = float(
        np.median(np.linalg.norm(np.diff(nodes[0, ..., :2], axis=0), axis=-1))
    )
    st.caption(
        f"Imported horizontal spacing: I ≈ {spacing_i:,.1f} m; J ≈ {spacing_j:,.1f} m. Geometry axes and exported GRDECL geometry are in metres."
    )
    if not registry["horizons"]:
        st.info("Import at least two depth horizons to fit this grid.")
        return
    unit = st.selectbox(
        "Horizon coordinate and depth units", ["m", "ft"], key=prefix + "unit"
    )
    direction = st.selectbox(
        "Horizon Z convention",
        ["Positive depth downward", "Elevation positive upward"],
        key=prefix + "direction",
    )
    automatic = st.checkbox(
        "Automatically select top and base from horizon depths",
        value=True,
        key=prefix + "auto_horizons",
    )
    ordering_valid = True
    if automatic:
        try:
            with st.spinner(
                "Comparing horizon depth distributions over the grid footprint..."
            ):
                inferred_top, inferred_base, statistics = horizon_depth_order(
                    registry["horizons"],
                    unit,
                    direction == "Positive depth downward",
                    nodes[0, ..., :2],
                )
            st.session_state[prefix + "top"] = inferred_top
            st.session_state[prefix + "base"] = inferred_base
            st.caption(
                "Shallowest median depth is top; deepest is base. Horizons must remain separated at every grid pillar. Depths below are in metres, positive downward."
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            **{k: v for k, v in item.items() if k != "path"},
                            "Horizon": Path(item["path"]).name,
                        }
                        for item in statistics
                    ]
                ),
                hide_index=True,
            )
        except (ValueError, OSError) as exc:
            ordering_valid = False
            st.error(f"Automatic horizon selection: {exc}")
    top_path = st.selectbox(
        "Present-day top horizon",
        registry["horizons"],
        format_func=lambda p: Path(p).name,
        key=prefix + "top",
        disabled=automatic,
    )
    base_path = st.selectbox(
        "Present-day base horizon",
        registry["horizons"],
        index=min(1, len(registry["horizons"]) - 1),
        format_func=lambda p: Path(p).name,
        key=prefix + "base",
        disabled=automatic,
    )
    st.caption(
        "RESQML CRS units and offsets are applied automatically. Horizons and grids must share the same projected map CRS and depth datum. This operation does not reproject coordinates."
    )
    top = base = None
    try:
        top = read_horizon(top_path, unit, direction == "Positive depth downward")
        base = read_horizon(base_path, unit, direction == "Positive depth downward")
        with st.expander("Preview top and base horizons"):
            if st.checkbox("Show horizon surfaces", key=prefix + "show_horizons"):
                plot_horizons(
                    top,
                    base,
                    prefix + "horizon_plot:" + top_path + base_path + unit + direction,
                    ve=ve,
                )
    except (ValueError, OSError) as exc:
        st.error(f"Horizon preview: {exc}")
    inputs = {top_path, base_path}
    for i in selected:
        inputs.add(rows[i]["epc"])
        inputs.update(rows[i]["proxies"].values())
    signatures = [
        (p, Path(p).stat().st_mtime_ns, Path(p).stat().st_size)
        if Path(p).is_file()
        else (p, None, None)
        for p in sorted(inputs)
    ]
    config = json.dumps(
        {
            "rows": [rows[i] for i in selected],
            "top": top_path,
            "base": base_path,
            "unit": unit,
            "direction": direction,
            "signatures": signatures,
        },
        sort_keys=True,
    )
    state_key = prefix + "prepared"
    if st.button(
        "Fit selected grids and preview",
        key=prefix + "fit",
        disabled=not ordering_valid
        or top is None
        or base is None
        or top_path == base_path,
        type="primary",
    ):
        st.session_state.pop(state_key, None)
        try:
            with st.status(
                "Fitting selected grids to present-day depth...", expanded=True
            ) as status:
                bar = st.progress(0.0, text="Starting depth fit...")
                manifest = prepare_batch(
                    [rows[i] for i in selected],
                    top_path,
                    base_path,
                    work / "batches" / uuid4().hex,
                    horizon_unit=unit,
                    positive_down=direction == "Positive depth downward",
                    progress=lambda value, message: bar.progress(value, text=message),
                )
                status.update(
                    label=f"{len(manifest['models'])} grids fitted successfully · outputs in metres",
                    state="complete",
                    expanded=False,
                )
            st.session_state[state_key] = {"config": config, "manifest": manifest}
        except (ValueError, OSError, KeyError) as exc:
            st.error(f"Batch was not installed: {exc}")
    prepared = st.session_state.get(state_key)
    if not prepared:
        return
    if prepared["config"] != config:
        st.info("Inputs changed. Fit the selected grids again before installing them.")
        return
    manifest = prepared["manifest"]
    record = next(
        r
        for r in manifest["models"]
        if r["source_uuid"] == rows[preview_index]["uuid"]
        and r["source_epc"] == rows[preview_index]["epc"]
    )
    with np.load(record["arrays"], allow_pickle=False) as a:
        shifted = a["fitted"]
    st.subheader("Depositional and present-day comparison")
    left, right = st.columns(2)
    with left:
        st.write("Depositional")
        grid_preview(
            nodes,
            props,
            active,
            prefix + "before:" + record["source_uuid"],
            palette_reader,
            facies_label,
            default_colour,
            mode=mode,
            ve=ve,
            layer=layer,
        )
    with right:
        st.write("Present-day depth")
        grid_preview(
            shifted,
            props,
            active,
            prefix + "after:" + record["source_uuid"],
            palette_reader,
            facies_label,
            default_colour,
            mode=mode,
            ve=ve,
            layer=layer,
        )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Grid": r["title"],
                    "Minimum thickness (m)": r["thickness_range_m"][0],
                    "Maximum thickness (m)": r["thickness_range_m"][1],
                }
                for r in manifest["models"]
            ]
        ),
        hide_index=True,
    )
    st.caption(
        "The fit preserves each layer’s fractional depth, including local pinchouts. It is a geometric transformation; porosity and other properties are not recalculated."
    )
    name_prefix = st.text_input(
        "Grid base name", value="present_day", key=prefix + "export_name"
    )
    naming_valid = True
    try:
        names = export_names(manifest, name_prefix)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Source package": Path(r["source_epc"]).name,
                        "Grid title": r["title"],
                        "Workflow grid filename": name,
                    }
                    for r, name in zip(manifest["models"], names)
                ]
            ),
            hide_index=True,
        )
    except ValueError as exc:
        naming_valid = False
        st.error(str(exc))
    st.subheader("Export files to a folder")
    destination_field, destination_browse = st.columns(
        [5, 1], vertical_alignment="bottom"
    )
    with destination_field:
        export_folder = st.text_input(
            "Export destination folder",
            key=prefix + "export_folder",
            help="A new batch subfolder will be created here for the exported files.",
        )
    with destination_browse:
        st.button(
            "Browse export folder...",
            key=prefix + "browse_export",
            on_click=folder_picker,
            kwargs={
                "selection_key": prefix + "export_folder",
                "error_key": prefix + "export_browse_error",
                "title": "Select export destination folder",
            },
        )
    if st.session_state.get(prefix + "export_browse_error"):
        st.error(st.session_state[prefix + "export_browse_error"])
    export_format = st.radio(
        "Export format",
        ["GRDECL files (uncompressed)", "ZIP archive"],
        index=1,
        horizontal=True,
        key=prefix + "export_format",
    )
    archive_format = "none" if export_format == "GRDECL files (uncompressed)" else "zip"
    if archive_format == "none":
        st.caption(
            "Writes each named .GRDECL file directly into the new batch folder, without compression. An export manifest is saved alongside the grids."
        )
    else:
        st.caption(
            "Lossless ZIP compression preserves the exact GRDECL files. The EU portal accepts ZIP and 7z; TAR archives are not accepted. An export manifest is saved alongside the ZIP."
        )
    if st.button(
        "Export present-day grids to folder",
        key=prefix + "export",
        disabled=not naming_valid or not export_folder.strip(),
    ):
        try:
            destination = Path(export_folder.strip().strip('"')).expanduser().resolve()
            if not destination.is_dir():
                raise ValueError("Select an existing export destination folder")
            with st.status(
                "Exporting present-day grids...", expanded=True
            ) as export_status:
                bar = st.progress(0.0, text="Starting export...")
                result = export_batch(
                    manifest,
                    destination / (name_prefix.strip() + "_" + uuid4().hex[:8]),
                    name_prefix,
                    archive_format=archive_format,
                    progress=lambda value, message: bar.progress(value, text=message),
                )
                export_status.update(
                    label="Folder export complete", state="complete", expanded=False
                )
            prepared["folder_export"] = result
        except (ValueError, OSError) as exc:
            st.error(f"Folder export failed: {exc}")
    if prepared.get("folder_export"):
        result = prepared["folder_export"]
        result_format = (
            "uncompressed GRDECL files"
            if result["archive_format"] == "none"
            else "ZIP archive"
        )
        st.success(f"Last export: {result_format} saved to {result['folder']}")
        st.caption(
            f"Grid files: {result['exported_bytes'] / 1024**2:,.2f} MiB; uncompressed: {result['uncompressed_bytes'] / 1024**2:,.2f} MiB. Export is independent of adding grids to the workflow."
        )
    if st.button(
        "Use present-day grids in workflow",
        key=prefix + "install",
        disabled=prepared.get("installed", False) or not naming_valid,
    ):
        try:
            installed = install_batch(manifest, source_dir, name_prefix=name_prefix)
            prepared["installed"] = True
            prepared["installed_paths"] = installed
            (Path(record["fitted"]).parent / "installed.json").write_text(
                json.dumps(installed, indent=2), encoding="utf-8"
            )
            st.success(
                f"{len(installed)} present-day grids added to the project source folder. They are now available in the workflow model selectors."
            )
            st.rerun(scope="app")
        except (ValueError, OSError) as exc:
            st.error(str(exc))
    if prepared.get("installed"):
        st.success(
            f"{len(prepared['installed_paths'])} present-day grids are available in the workflow. Original input files were preserved."
        )
