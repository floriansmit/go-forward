"""Interactive interpretation and seismic fitting of exported Badlands grids."""

import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from badlands_results import (
    classify,
    read_result,
    save_result,
    section_figure,
    seismic_fit,
)
from depth_preprocessing import grid_from_nodes, read_horizon
from grdecl_mesh import mesh_figure


@st.cache_data(show_spinner="Reading stratigraphy…", max_entries=3)
def cached_result(path, revision):
    return read_result(Path(path))


def horizon(upload, unit, down):
    with TemporaryDirectory() as directory:
        path = Path(directory) / ("horizon" + Path(upload.name).suffix)
        path.write_bytes(upload.getvalue())
        return read_horizon(path, unit, down)


def default_definitions(manifest):
    if "facies_definitions" in manifest:
        return manifest["facies_definitions"]
    return {
        str(code): dict(
            name="Badlands " + name.replace("_", " ") + " proxy", color=color
        )
        for (name, code), color in zip(
            manifest["facies_codes"].items(),
            ["#44915c", "#e5c343", "#4676b2"],
            strict=True,
        )
    }


def show_grid(grid, values, definitions, key):
    view = st.radio(
        "View",
        ["2D section", "3D model", "Fence diagram"],
        horizontal=True,
        key=key + "view",
    )
    _, nj, ni = grid.shape
    if view == "2D section":
        direction = st.radio(
            "Section direction",
            ["East–west", "North–south"],
            horizontal=True,
            key=key + "direction",
        )
        n = nj if direction == "East–west" else ni
        index = (
            st.select_slider(
                "Section position",
                options=list(range(1, n + 1)),
                value=(n + 1) // 2,
                key=key + direction,
            )
            if n > 1
            else 1
        )
        fig = section_figure(grid, values, direction, index - 1, definitions)
    else:
        mask = None
        if view == "Fence diagram":
            mask = np.zeros(grid.shape, bool)
            for label, n in [("East–west rows", nj), ("North–south columns", ni)]:
                default = sorted({1 + (n - 1) // 3, 1 + 2 * (n - 1) // 3})
                lines = st.multiselect(
                    label, range(1, n + 1), default=default, key=key + label
                )
                if label.startswith("East"):
                    mask[:, np.asarray(lines, int) - 1, :] = True
                else:
                    mask[:, :, np.asarray(lines, int) - 1] = True
            if not (mask & grid.active).any():
                st.info("Choose a section that crosses active cells.")
                return
        scale = st.select_slider(
            "Vertical exaggeration",
            options=[1, 2, 5, 10, 20, 50, 100],
            value=10,
            help="1× preserves physical proportions. Higher values reveal thin layers.",
            key=key + "scale",
        )
        fig, _, _ = mesh_figure(
            grid,
            values,
            visible=mask,
            palette={int(k): v["color"] for k, v in definitions.items()},
            labels={int(k): v["name"] for k, v in definitions.items()},
            exaggeration=scale,
            title="Facies",
        )
    st.plotly_chart(fig, key=key + "render")


def result_workbench(selected, source_dir, key):
    nodes, active, props, manifest = cached_result(
        str(selected), selected.stat().st_mtime_ns
    )
    definitions = default_definitions(manifest)
    project_path = source_dir / "facies_config.json"
    project = (
        json.loads(project_path.read_text(encoding="utf-8"))
        if project_path.exists()
        else {}
    )
    key += str(selected)
    tie = st.toggle(
        "Stretch or squeeze to seismic horizons",
        key=key + "tie",
        help="Use after comparing modelled and observed interval thickness. Each pillar follows the seismic top and base, keeping the relative positions of its internal layers.",
    )
    history = list(manifest.get("preparation", []))
    if tie:
        st.caption(
            "Upload depth surfaces covering the model in the same coordinate system and vertical datum. Use headerless X Y Z points, CSV or ZMAP."
        )
        a, b = st.columns(2)
        top = a.file_uploader("Seismic top", key=key + "top")
        base = b.file_uploader("Seismic base", key=key + "base")
        unit = a.selectbox(
            "Horizon coordinate units",
            ["m", "ft"],
            key=key + "unit",
            help="Applies to all three coordinates. Depth-convert time surfaces before uploading.",
        )
        sign = b.radio(
            "Vertical convention",
            ["Depth positive down", "Elevation positive up"],
            key=key + "sign",
        )
        if top is None or base is None:
            st.info("Choose both horizons to preview the fit.")
            return
        original_interval = nodes[-1, ..., 2] - nodes[0, ..., 2]
        nodes, active, props["FITTHICK"], summary = seismic_fit(
            nodes,
            active,
            horizon(top, unit, sign.startswith("Depth")),
            horizon(base, unit, sign.startswith("Depth")),
        )
        st.metric(
            "Median thickness multiplier",
            f"{summary['median_factor']:.2f}×",
            help="1× preserves thickness. 0.8× compresses by 20% and 1.2× stretches by 20%.",
        )
        st.caption(
            f"Range {summary['minimum_factor']:.2f}–{summary['maximum_factor']:.2f}×. Excluded {summary['excluded_cells']:,} cells touching pillars with no modelled interval."
        )
        if st.checkbox("Map the thickness adjustment", key=key + "adjustment"):
            difference = nodes[-1, ..., 2] - nodes[0, ..., 2] - original_interval
            difference[original_interval <= 1e-10] = np.nan
            fig = go.Figure(
                go.Heatmap(
                    x=nodes[0, 0, :, 0],
                    y=nodes[0, :, 0, 1],
                    z=difference,
                    zmid=0,
                    colorscale="RdBu",
                    colorbar_title="Change (m)",
                    hovertemplate="E %{x} m, N %{y} m<br>Thickness change %{z:.2f} m<extra></extra>",
                )
            )
            fig.update_layout(
                xaxis_title="Easting (m)",
                yaxis_title="Northing (m)",
                yaxis_scaleanchor="x",
            )
            st.plotly_chart(fig, key=key + "adjustmentmap")
        history.append(
            dict(
                operation="seismic stretch/squeeze",
                units=unit,
                vertical=sign,
                surfaces=[
                    dict(file=f.name, sha256=hashlib.sha256(f.getvalue()).hexdigest())
                    for f in (top, base)
                ],
                **summary,
            )
        )
        manifest["depth_convention"] = (
            "Depth below input seismic datum, metres positive down"
        )
    flow_properties = manifest.get("flow_properties", {})
    if flow_properties and st.toggle(
        "Explore river flow by layer",
        key=key + "flowmap",
        help="Inspect water discharge, transported sediment or local erosion before choosing environment thresholds.",
    ):
        cols = st.columns(2)
        quantity = cols[0].selectbox(
            "River property",
            list(flow_properties),
            format_func=flow_properties.get,
            key=key + "flowfield",
        )
        layers = props["BDLLAYER"][:, 0, 0].astype(int).tolist()
        layer = cols[1].selectbox(
            "Depositional layer",
            layers,
            key=key + "flowlayer",
            help="Layers are numbered from oldest to youngest.",
        )
        index = layers.index(layer)
        values = props[quantity][index]
        visible = active[index] & (values >= 0)
        if visible.any():
            fig = go.Figure(
                go.Heatmap(
                    x=(nodes[0, 0, 1:, 0] + nodes[0, 0, :-1, 0]) / 2,
                    y=(nodes[0, 1:, 0, 1] + nodes[0, :-1, 0, 1]) / 2,
                    z=np.where(visible, values, np.nan),
                    colorscale="Blues",
                    hoverongaps=False,
                )
            )
            fig.update_layout(
                title=flow_properties[quantity],
                xaxis_title="Easting (m)",
                yaxis_title="Northing (m)",
                yaxis_scaleanchor="x",
            )
            st.plotly_chart(fig, key=key + "flowplot")
            st.caption(
                f"Active cell range {values[visible].min():.4g}–{values[visible].max():.4g}. Each value averages the simulated timesteps for this layer."
            )
        else:
            st.info("This layer has no recorded river values in active cells.")
    interpret = st.toggle(
        "Define discrete facies",
        key=key + "interpret",
        help="Group active cells by ranges of a model property. These classes represent your interpretation of the model.",
    )
    if interpret:
        advanced = st.radio(
            "Classification method",
            ["Property ranges", "Environment calculator"],
            horizontal=True,
            index=int("environment_calculator" in manifest),
            key=key + "method",
        )
        if advanced == "Environment calculator":
            from badlands_environment_panel import environment_editor

            definitions = environment_editor(
                props, active, manifest, project, key + "env"
            )
            history.append(
                dict(
                    operation="environment rules",
                    recipe=manifest["environment_calculator"],
                )
            )
        else:
            definitions = range_editor(
                manifest, history, props, active, project, definitions, key
            )
    show_grid(grid_from_nodes(nodes, active), props["Facies"], definitions, key)
    if tie or interpret:
        name = st.text_input(
            "Prepared grid name", selected.stem + "_prepared", key=key + "name"
        )
        if st.button("Save prepared grid", key=key + "save", type="primary"):
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", name):
                raise ValueError(
                    "Use letters, digits, hyphens or underscores for the grid name."
                )
            target = selected.with_name(name + ".grdecl")
            save_result(
                target,
                nodes,
                active,
                props,
                dict(manifest, parent_grid=selected.name, preparation=history),
            )
            return target
    return None


def range_editor(manifest, history, props, active, project, definitions, key):
    names = {
        "BDLPALEO": "Depositional elevation (m)",
        "BDLTHICK": "Modelled layer thickness (m)",
        "PORO": "Modelled porosity (fraction)",
        "FITTHICK": "Seismic-fitted layer thickness (m)",
        "BDLLAYER": "Depositional layer number",
    }
    manifest.pop("environment_calculator", None)
    previous = next(
        (entry for entry in reversed(history) if entry["operation"] == "classify"),
        {},
    )
    fields = [k for k in names if k in props]
    field = st.selectbox(
        "Classify cells by",
        fields,
        index=fields.index(previous["property"])
        if previous.get("property") in fields
        else 0,
        format_func=names.get,
        key=key + "field",
    )
    values = props[field][active]
    st.caption(
        f"Active values range from {values.min():.4g} to {values.max():.4g}. The first row includes everything below the second row’s boundary. Each later row includes its lower bound."
    )
    if previous.get("property") == field and all(
        str(r["code"]) in definitions for r in previous["rules"]
    ):
        seeds = [(r["lower"], r["code"]) for r in previous["rules"]]
    elif field == "BDLPALEO" and "facies_definitions" not in manifest:
        order = ["offshore", "shallow_marine", "terrestrial"]
        seeds = [
            (bound, manifest["facies_codes"][name])
            for name, bound in zip(order, [None, -manifest["shallow_depth_m"], 0])
        ]
    else:
        codes = sorted(map(int, definitions))
        bounds = sorted(
            set(
                float(x)
                for x in np.quantile(values, [1 / 3, 2 / 3])
                if values.min() < x <= values.max()
            )
        )
        seeds = list(zip([None, *bounds], codes))
    rows = [
        {
            "From": bound,
            "Code": code,
            "Name": project.get("facies_names", {}).get(
                str(code), definitions[str(code)]["name"]
            ),
            "Colour": project.get("facies_colors", {}).get(
                str(code), definitions[str(code)]["color"]
            ),
        }
        for bound, code in seeds
    ]
    if project.get("facies_names"):
        with st.expander("Project facies codes"):
            st.table(
                [{"Code": k, "Name": v} for k, v in project["facies_names"].items()]
            )
    rulekey = key + field
    count = st.number_input(
        "Number of facies",
        1,
        100,
        len(rows),
        key=rulekey + "count",
        help="Start with two or three classes. Add a class when observations support another boundary.",
    )
    used = set(map(int, project.get("facies_names", {}))) | set(map(int, definitions))
    for i in range(len(rows), count):
        code = max(used, default=0) + 1
        used.add(code)
        previous = rows[-1]["From"] if rows else None
        bound = (
            float(values.max())
            if previous is None
            else float(previous) + max(float(np.ptp(values)) / 10, 0.01)
        )
        rows.append(
            dict(From=bound, Code=code, Name=f"Facies {code}", Colour="#9b7562")
        )
    rows = rows[:count]
    for i, row in enumerate(rows):
        col = st.columns([3, 1, 2, 1])
        rowkey = rulekey + str(i)
        row["Name"] = col[0].text_input(
            "Facies name", row["Name"], key=rowkey + "label"
        )
        row["Colour"] = col[1].color_picker(
            "Colour", row["Colour"], key=rowkey + "colour"
        )
        if i:
            row["From"] = col[2].number_input(
                "Starts at",
                value=float(row["From"]),
                format="%.6g",
                key=rowkey + "bound",
                help="At this value the cell enters this facies. Use the same units as the selected property.",
            )
        else:
            col[2].caption("Includes lowest values")
        row["Code"] = col[3].number_input(
            "FDM code",
            min_value=1,
            value=int(row["Code"]),
            key=rowkey + "code",
            help="Reuse a project code and name, or choose an unused positive integer.",
        )
    props["Facies"], definitions = classify(props[field], active, rows)
    manifest.update(
        facies_definitions=definitions,
        facies_codes={v["name"]: int(k) for k, v in definitions.items()},
        facies_method=f"User-defined ranges of {field}",
    )
    history.append(
        dict(
            operation="classify",
            property=field,
            rules=[
                dict(lower=float(r["From"]) if i else None, code=int(r["Code"]))
                for i, r in enumerate(rows)
            ],
        )
    )
    st.caption(
        " · ".join(
            f"{d['name']} {np.count_nonzero(active & (props['Facies'] == int(c))):,} cells"
            for c, d in definitions.items()
        )
    )
    return definitions
