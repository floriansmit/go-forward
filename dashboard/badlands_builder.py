"""DionisosFlow-style clastic setup using Badlands model inputs."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from badlands_design import (
    DEFAULT_CLASSES,
    bundled_curves,
    composite_curve,
    load_reference,
    local_curves,
    read_numbers,
    surface,
)
from badlands_simulation import histories_editor, script_editor, uncertainty_editor
from badlands_supply import mixed_sources, sediment_budget, transport_schedule
from badlands_geological_setup import domain_map, cumulative_history, depth_references, distributed_rivers
from badlands_processes import flexure_controls, resistance_controls
from badlands_markers import marker_ages
from badlands_map_editor import map_editor
from badlands_fsm import DEFAULTS, effective_process_step, regular_grid


def edit_rows(label, columns, rows, key):
    st.markdown(f"**{label}**")
    frame = pd.DataFrame(rows, columns=columns)
    for column in columns:
        frame[column] = frame[column].astype(
            "str"
            if column in {"name", "map_file", "class", "marker", "well", "inlet"}
            else "float64"
        )
    hints = {
        "age_Ma": "Millions of years before present. Use the interpreted age of the named horizon.",
        "load_Mt_yr": "Annual mass in millions of tonnes. For example, 0.1 supplies 100,000 tonnes per year.",
        "water_m3_s": "Mean discharge in cubic metres per second for the whole river. Enter it once per interval.",
        "water_m3_yr": "Annual water volume. A mean discharge of 1 m³/s supplies about 31.56 million m³/year.",
        "height_m": "Wave height in metres. The starter climate uses 1 m.",
        "activity_pct": "Percentage of the interval occupied by this wave climate. Use 100 for one continuous climate.",
        "period_yr": "Duration of one full sea-level cycle. For an orbital scenario, try 20,000, 41,000 or 100,000 years.",
        "amplitude_m": "Maximum departure from the reference curve. A 5 m amplitude gives a 10 m peak-to-trough swing.",
        "grain_mm": "Representative grain diameter. The example uses 0.25 mm sand and 0.01 mm silt-sized mud.",
        "density_kg_m3": "Converts incoming sediment mass to volume. The sand example uses 2,650 kg/m³.",
    }
    return (
        st.data_editor(
            frame,
            key=key,
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            column_config={
                c: st.column_config.NumberColumn(help=h)
                for c, h in hints.items()
                if c in columns
            },
        )
        .dropna(how="all")
        .to_dict("records")
    )


def map_view(x, y, z, title, unit, key):
    xs, ys = np.unique(x), np.unique(y)
    values = z.reshape(len(ys), len(xs))
    # Limit only the display resolution.
    ix = np.unique(np.linspace(0, len(xs) - 1, min(160, len(xs)), dtype=int))
    iy = np.unique(np.linspace(0, len(ys) - 1, min(160, len(ys)), dtype=int))
    mode = st.radio(
        "Map display",
        ["Contours", "3D surface", "Easting section"],
        horizontal=True,
        key=key + "mode",
    )
    if mode == "Easting section":
        row = (
            st.slider("Northing row", 1, len(ys), (len(ys) + 1) // 2, key=key + "row")
            - 1
        )
        fig = go.Figure(go.Scatter(x=xs, y=values[row], mode="lines"))
        fig.update_yaxes(title=unit)
        fig.update_xaxes(title="Easting (m)")
    else:
        draw = go.Contour if mode == "Contours" else go.Surface
        fig = go.Figure(
            draw(
                x=xs[ix],
                y=ys[iy],
                z=values[np.ix_(iy, ix)],
                colorscale="Earth",
                colorbar={"title": unit},
            )
        )
        fig.update_layout(
            xaxis_title="Easting (m)",
            yaxis_title="Northing (m)",
            yaxis_scaleanchor="x",
            scene={
                "xaxis_title": "Easting (m)",
                "yaxis_title": "Northing (m)",
                "zaxis_title": unit,
            },
        )
    fig.update_layout(title=title, height=365, margin=dict(t=45, l=10, r=10, b=10))
    st.plotly_chart(fig, key=key + "plot")


def forcing_intervals(label, fields, defaults, key, start):
    basis = st.radio(
        "Schedule units",
        ["Elapsed years", "Geological age (Ma)"],
        horizontal=True,
        key=key + "units",
    )
    state = st.session_state.setdefault(
        key + "draft", {"basis": basis, "seed": defaults, "revision": 0}
    )
    if state["basis"] != basis:
        state.update(
            basis=basis,
            seed=state.get("records", defaults),
            revision=state["revision"] + 1,
        )
    initial = pd.DataFrame(state["seed"], columns=fields)
    if basis == "Geological age (Ma)":
        for old, new in [("start_yr", "older_Ma"), ("end_yr", "younger_Ma")]:
            initial[old] = start - initial[old] / 1e6
            initial.rename(columns={old: new}, inplace=True)
    records = edit_rows(
        label,
        initial.columns,
        initial.values.tolist(),
        key + basis + str(state["revision"]),
    )
    if basis == "Geological age (Ma)":
        for r in records:
            r["start_yr"] = round((start - r.pop("older_Ma")) * 1e6, 8)
            r["end_yr"] = round((start - r.pop("younger_Ma")) * 1e6, 8)
    state["records"] = records
    return records


def single_river(key, classes, xs, ys, markers, start, end):
    ages = sorted({start, end, *markers.values()}, reverse=True)
    labels = {start: "Base", end: "Top", **{age: name for name, age in markers.items()}}
    intervals = [(start, end)]
    if len(ages) > 2:
        intervals.extend(zip(ages[:-1], ages[1:]))
    older, younger = st.selectbox(
        "When is this river active?",
        intervals,
        format_func=lambda pair: (
            (
                "Whole model"
                if pair == intervals[0]
                else f"{labels[pair[0]]} to {labels[pair[1]]}"
            )
            + f" · {pair[0]:g}–{pair[1]:g} Ma"
        ),
        key=key + "river_sequence",
    )
    x, y = st.columns(2)
    row = dict(
        inlet=st.text_input("River name", "River A", key=key + "river_name"),
        x_m=x.number_input(
            "Inlet easting (m)", value=float(xs[len(xs) // 2]), key=key + "river_x"
        ),
        y_m=y.number_input(
            "Inlet northing (m)", value=float(ys[1]), key=key + "river_y"
        ),
        start_yr=round((start - older) * 1e6, 8),
        end_yr=round((start - younger) * 1e6, 8),
        water_m3_s=x.number_input(
            "Mean water discharge (m³/s)",
            min_value=0.0,
            value=1.0,
            key=key + "river_q",
            help="Volume of water entering the basin each second, averaged over this river's active interval.",
        ),
        load_Mt_yr=y.number_input(
            "Mean sediment load (Mt/year)",
            min_value=0.0,
            value=0.01,
            format="%.5f",
            key=key + "river_load",
            help="0.01 Mt/year supplies 10,000 tonnes each year. Set the mass mixture below.",
        ),
    )
    if st.toggle("Place source centre on the map",key=key+"pickriver"):
        from badlands_geological_setup import pick_coordinates
        pick_coordinates(go.Figure(),xs,ys,key+"river_pick",key+"river_x",key+"river_y")
    remaining = 100
    for i, c in enumerate(classes):
        name = c["name"]
        if i == len(classes) - 1:
            share = remaining
            st.caption(f"{name} receives the remaining {share}% of the sediment mass.")
        elif remaining:
            share = st.slider(
                f"{name} share of total load (%)",
                0,
                remaining,
                min(70, remaining) if i == 0 else 0,
                key=key + "river_share" + str(i) + name,
                help="The class shares add to 100%. Each class density converts its mass to solid volume.",
            )
        else:
            share = 0
        row[name + " (%)"] = share
        remaining -= share
    return [row]


def model_builder(key, output_editor):
    setup,post = st.tabs(["Model building","Post-processing"])
    (
        domain,
        framework,
        sediments,
        structure,
        eustasy,
        supply,
        processes,
        waves,
        climate,
        uncertainty,
        simulation,
    ) = setup.tabs(
        [
            "Model domain",
            "Age framework",
            "Sediment classes",
            "Structural evolution",
            "Eustasy & cyclicity",
            "Sediment supply",
            "Transport processes",
            "Waves impact",
            "Climate",
            "Uncertainty parameters",
            "Simulation parameters",
        ]
    )
    output,scripts_tab = post.tabs(["Output properties","Property calculator"])
    cfg = DEFAULTS.copy()
    assets = {}

    def number(field, label, parent=st, **kwargs):
        hints = {
            "spacing_m": "Distance between DEM nodes. Smaller spacing resolves finer features and increases runtime. This example starts at 500 m.",
            "nx": "Number of nodes east–west. The starter model uses 31; domain width is (nodes − 1) × spacing.",
            "ny": "Number of nodes north–south. The starter model uses 31; increase this to extend the domain.",
            "roughness_m": "Standard deviation of the initial surface texture. Zero gives a smooth surface; the starter model uses 2 m.",
            "output_interval_years": "Years between saved snapshots. The example saves every 100,000 years. Shorter intervals consume more disk space.",
            "layer_interval_years": "Years represented by one depositional layer. A five-million-year run has 500 layers at 10 kyr, 100 at 50 kyr or 50 at 100 kyr. Shorter intervals resolve finer stratigraphy.",
            "process_max_step_years": "Longest adaptive transport step. Start at 1,000 years. A smaller cap resolves faster changes and takes longer. Short layers automatically limit the cap to one tenth of a layer.",
            "erodibility": "Stream-power coefficient. A larger value increases incision under the same slope and drainage area. Start with the project's 10⁻⁶ and calibrate to sediment yield.",
            "aerial_diffusion": "Land-surface smoothing by downslope transport. Larger values soften relief faster. The starter model uses 0.01 m²/yr.",
            "marine_diffusion": "Submarine smoothing. Larger values spread deposition farther downslope. The starter model uses 0.1 m²/yr.",
            "rainfall_m_year": "Annual rainfall supplied to the drainage network. The starter model uses 1 m/yr; use a regional climate estimate.",
            "sea_level_m": "Adds a constant elevation to the whole curve. Zero uses the reference as supplied.",
        }
        cfg[field] = parent.number_input(
            label,
            value=DEFAULTS[field],
            key=key + field,
            help=hints.get(field),
            **kwargs,
        )
        return cfg[field]

    with domain:
        run_name = st.text_input("Run name", "badlands_fsm", key=key + "name")
        cols = st.columns(3)
        for col, field in zip(cols, ["nx", "ny"]):
            number(
                field,
                f"DEM nodes {field[-1].upper()}",
                col,
                min_value=3,
                max_value=1000,
            )
        number("spacing_m", "Node spacing (m)", cols[2], min_value=1.0)
        number("origin_x", "Origin easting (m)", cols[0])
        number("origin_y", "Origin northing (m)", cols[1])
    with framework:
        cols=st.columns(2)
        start = cols[0].number_input(
            "Oldest age (Ma)",
            value=DEFAULTS["duration_years"] / 1e6,
            help="The default 5–0 Ma window represents five million years. Enter the geological ages for your formation.",
            min_value=0.0,
            format="%.6f",
            key=key + "start",
        )
        end = cols[1].number_input(
            "Youngest age (Ma)",
            value=0.0,
            min_value=0.0,
            format="%.6f",
            key=key + "end",
        )
        duration = cfg["duration_years"] = round((start - end) * 1e6, 8)
        if duration <= 0:
            raise ValueError("Oldest age must precede youngest age.")
    with simulation:
        preset = st.radio(
            "Time represented by each depositional layer",
            ["10 kyr", "50 kyr", "100 kyr", "Custom"], index=1,
            horizontal=True, key=key + "layer_preset",
            help="Each layer accumulates deposition and erosion over this interval.",
        )
        if preset == "Custom":
            number("layer_interval_years", "Layer interval (years)", min_value=0.000001)
        else:
            cfg["layer_interval_years"] = float(preset.split()[0]) * 1000
        cols = st.columns(2)
        cadence = {"Every layer": 1, "Every 2 layers": 2, "Every 5 layers": 5}
        spacing = st.selectbox("Snapshot schedule", ["Custom interval", *cadence, "Final snapshot interval"], key=key+"snap_schedule", help="Snapshots store the accumulated stratigraphy. The final snapshot still contains all preserved layers.")
        if spacing == "Custom interval":
            number("output_interval_years", "Save a snapshot every (years)", cols[0], min_value=0.000001)
        else:
            cfg["output_interval_years"] = duration if spacing not in cadence else cfg["layer_interval_years"] * cadence[spacing]
        number("process_max_step_years", "Maximum transport step (years)", cols[1], min_value=0.000001)
    with framework:
        st.caption(
            "Name dated horizons for correlation to wells. Elapsed time is measured from the oldest model age."
        )
        f = st.file_uploader(
            "Import marker ages (CSV: marker, age_Ma)",
            type=["csv"],
            key=key + "markerfile",
        )
        marker_input = []
        if f:
            import io

            table = pd.read_csv(io.BytesIO(f.getvalue()))
            if not {"marker", "age_Ma"} <= set(table.columns):
                raise ValueError("The framework CSV needs marker and age_Ma columns.")
            marker_input = table[["marker", "age_Ma"]].to_dict("records")
        marker_rows = edit_rows(
            "Dated horizons", ["marker", "age_Ma"], marker_input, key + "markerages"
        )
        markers = marker_ages(marker_rows, start, end)
        picks_file = st.file_uploader(
            "Import well depth picks (well, marker, x_m, y_m, depth_m)",
            type="csv",
            key=key + "setuppicksfile",
        )
        pick_cols = ["well", "marker", "x_m", "y_m", "depth_m"]
        pick_seed = []
        if picks_file:
            frame = pd.read_csv(picks_file)
            if not set(pick_cols) <= set(frame.columns):
                raise ValueError("Well picks need well, marker, x_m, y_m and depth_m.")
            pick_seed = frame[pick_cols].to_dict("records")
        picks = edit_rows("Well depth picks", pick_cols, pick_seed, key + "setuppicks")
        for pick in picks:
            if (
                not str(pick["well"]).strip()
                or pd.isna(pick["well"])
                or pick["marker"] not in markers
                or not np.isfinite([pick[k] for k in pick_cols[2:]]).all()
            ):
                raise ValueError("Each well pick needs a named well, defined marker, finite model XY and depth in metres.")
        if markers:
            elapsed = np.array([(start - age) * 1e6 for age in markers.values()])
            if st.checkbox(
                "Align depositional layer boundaries to markers", key=key + "align"
            ):
                import math

                intervals = [
                    cfg["layer_interval_years"],
                    cfg["output_interval_years"],
                    *elapsed,
                ]
                if not all(abs(v - round(v)) <= 1e-6 for v in intervals):
                    raise ValueError(
                        "Automatic alignment needs whole-year marker offsets and intervals."
                    )
                interval = math.gcd(*(round(v) for v in intervals))
                if interval < 1:
                    raise ValueError("Choose a positive output and layer interval.")
                cfg["layer_interval_years"] = float(interval)
                st.info(
                    f"Solver layer interval: {interval:,} yr ({duration / interval:,.0f} layers)."
                )
            indices = np.floor(elapsed / cfg["layer_interval_years"] + 0.5).astype(int)
            st.dataframe(
                pd.DataFrame(
                    {
                        "Marker": list(markers),
                        "Age (Ma)": list(markers.values()),
                        "Elapsed time (yr)": elapsed,
                        "Nearest boundary (Ma)": start
                        - indices * cfg["layer_interval_years"] / 1e6,
                    }
                ),
                hide_index=True,
            )
    if spacing in cadence:
        cfg["output_interval_years"] = cfg["layer_interval_years"] * cadence[spacing]
    process_step = effective_process_step(cfg)
    with simulation:
        with st.expander("Numerical precision and repeatability"):
            if st.toggle("Set a minimum process step", key=key+"usemin"):
                cfg["process_min_step_years"] = st.number_input("Minimum transport step (years)", min_value=.000001,
                    value=min(1.,process_step), format="%.6g", key=key+"minstep",
                    help="The default is at most one year. Lower this floor when steep gradients or brief events need smaller adaptive steps.")
            cfg["seed"] = st.number_input("Initial terrain noise seed", 0, 2147483647, int(cfg["seed"]), key=key+"terrain_seed",
                help="Keeping the same seed reproduces the roughness on a generated starting surface.")
        layer = cfg["layer_interval_years"]
        display = cfg["output_interval_years"]
        if np.isclose(duration / display, round(duration / display), rtol=0, atol=1e-8) and np.isclose(display / layer, round(display / layer), rtol=0, atol=1e-8):
            st.info(f"{duration / 1e6:g} Myr · {round(duration / layer):,} depositional layers · "
                    f"{round(duration / display):,} snapshot intervals. "
                    f"Transport advances in adaptive steps of at most {process_step:,g} years.")
        else:
            st.warning("Choose a snapshot interval that divides the run duration and contains whole layers.")
    with sediments:
        tracking = st.checkbox(
            "Track sediment classes through erosion and deposition",
            value=True,
            key=key + "track",
            help="New models track sand and mud by default. Edit the classes here or clear this option for a bulk run.",
        )
        classes = []
        active = 1.0
        if tracking:
            st.caption(
                "Order substrate layers from top to bottom. Badlands tracks each rock type by erodibility. Density converts river mass to volume; grain size documents the class."
            )
            classes = edit_rows(
                "Substratum layers",
                ["name", "grain_mm", "erodibility", "thickness_m", "density_kg_m3"],
                [list(c.values()) for c in DEFAULT_CLASSES],
                key + "classes",
            )
            if classes and st.toggle(
                "Sort sediment classes during downslope transport",
                key=key + "sort",
                help="Choose the share of the land and marine diffusion coefficients used by each class. River incision and wave D50 retain their own controls.",
            ):
                st.caption(
                    "100% uses the reference diffusion coefficients. A smaller percentage moves less of that class under the same slope. Calibrate these scenario values against well and seismic observations."
                )
                scenario = st.radio(
                    "Class mobility scenario",
                    ["Equal mobility", "Finer grains more mobile"],
                    horizontal=True,
                    key=key + "mobility",
                )
                sizes = [c["grain_mm"] for c in classes]
                for i, c in enumerate(classes):
                    # An editable end-member sensitivity scenario, not an empirical grain-size law.
                    fraction = (
                        1.0
                        if scenario == "Equal mobility" or max(sizes) == min(sizes)
                        else 1.0
                        - 0.75 * (sizes[i] - min(sizes)) / (max(sizes) - min(sizes))
                    )
                    for col, region in zip(
                        st.columns(2), ("land", "marine"), strict=True
                    ):
                        c["diffusion_" + region] = (
                            col.slider(
                                f"{c['name']} {region} mobility (%)",
                                0,
                                100,
                                round(100 * fraction),
                                key=key + scenario + str(i) + region,
                                help="50% halves this class’s diffusive flux from that donor environment. The finer-grain example spans 25–100%.",
                            )
                            / 100
                        )
            active = st.number_input(
                "Active layer thickness (m)",
                min_value=0.001,
                value=1.0,
                help="Thickness mixed by erosion and deposition. The starter scenario uses 1 m.",
                key=key + "active",
            )
    with eustasy:
        sources = {
            **bundled_curves(),
            **{f"OpenFlow · {name}": path for name, path in local_curves().items()},
        }
        choice = st.selectbox(
            "Reference curve",
            [
                "Constant",
                "User-defined table",
                "Import Haq / Miller / other curve",
                *sources,
            ],
            key=key + "ref",
        )
        reference = None
        provenance = choice
        if choice in sources:
            path = sources[choice]
            reference = load_reference(path)
            st.caption(
                f"{choice} · {reference[0, 0]:g}–{reference[-1, 0]:g} Ma · sea level in metres"
            )
            provenance = path.name
        elif choice.startswith("Import"):
            f = st.file_uploader(
                "Reference ages (Ma) and sea level (m)",
                type=["txt", "csv"],
                key=key + "refcsv",
            )
            if f is None:
                raise ValueError(
                    "Upload an age and sea-level table for the selected reference."
                )
            reference = read_numbers(f.getvalue(), 2)
            provenance = f.name
        elif choice == "User-defined table":
            table = edit_rows(
                "Sea-level tie points",
                ["age_Ma", "level_m"],
                [[start, 0.0], [end, 0.0]],
                key + "ties",
            )
            reference = np.array(
                [[r["age_Ma"], r["level_m"]] for r in table], dtype=float
            ).reshape(-1, 2)
        comparison = st.selectbox(
            "Comparison curve", ["None", *sources], key=key + "compare_ref"
        )
        offset = number("sea_level_m", "Sea-level offset (m)")
        cycles = edit_rows(
            "Superimposed cycles",
            ["period_yr", "amplitude_m", "phase_deg"],
            [],
            key + "cycles",
        )
        curve, base = composite_curve(start, duration, offset, reference, cycles)
        fig = go.Figure()
        for name, levels in [("Reference + offset", base), ("Composite", curve[:, 1])]:
            fig.add_scatter(
                x=start - curve[:, 0] / 1e6, y=levels, name=name, mode="lines"
            )
        if comparison != "None":
            other = load_reference(sources[comparison])
            inside = other[(other[:, 0] >= end) & (other[:, 0] <= start)]
            fig.add_scatter(
                x=inside[:, 0],
                y=inside[:, 1],
                name=comparison,
                mode="lines",
                line_dash="dot",
            )
        for name, age in markers.items():
            fig.add_vline(x=age, line_dash="dot", annotation_text=name)
        fig.update_layout(
            xaxis_title="Age (Ma)",
            xaxis_autorange="reversed",
            yaxis_title="Sea level (m)",
        )
        st.plotly_chart(fig, key=key + "seaplot")
        with framework:
            st.plotly_chart(fig,key=key+"agecurve")
    with structure:
        st.markdown("**Initial bathymetry and topography**")
        dem_file = st.file_uploader(
            "Initial surface (X, Y, vertical value in metres)",
            type=["csv", "xyz", "txt"],
            key=key + "dem",
        )
        if dem_file:
            dem = read_numbers(dem_file.getvalue(), 3)
            convention = st.radio(
                "Initial surface values",
                [
                    "Elevation (positive up)",
                    "Depth below starting sea level (positive down)",
                ],
                key=key + "bathsign",
            )
            if convention.startswith("Depth"):
                dem[:,2]=curve[0,1]-dem[:,2]
            xs, ys, order = regular_grid(dem)
            dem = dem[order]
            x, y, z = dem.T
        else:
            xs = cfg["origin_x"] + np.arange(cfg["nx"]) * cfg["spacing_m"]
            ys = cfg["origin_y"] + np.arange(cfg["ny"]) * cfg["spacing_m"]
            x, y = (a.ravel() for a in np.meshgrid(xs, ys))
            cols = st.columns(4)
            corners = [
                col.number_input(f"{name} elevation (m)", value=v, key=key + name)
                for col, name, v in zip(
                    cols, ["SW", "SE", "NW", "NE"], [250.0, 250.0, -150.0, -150.0]
                )
            ]
            rough = number("roughness_m", "Initial roughness (m)", min_value=0.0)
            z = surface(x, y, *corners) + np.random.default_rng(cfg["seed"]).normal(
                0, rough, len(x)
            )
        st.caption(
            "Add local highs or depressions with a Gaussian radius in metres. Elevation is positive upward."
        )
        edits = edit_rows(
            "Surface adjustments",
            ["x_m", "y_m", "radius_m", "height_m"],
            [],
            key + "edits",
        )
        z = z.copy()
        for e in edits:
            if not np.isfinite(list(e.values())).all() or e["radius_m"] <= 0:
                raise ValueError(
                    "Surface adjustments need finite coordinates, height and a positive radius."
                )
            z += e["height_m"] * np.exp(
                -((x - e["x_m"]) ** 2 + (y - e["y_m"]) ** 2) / (2 * e["radius_m"] ** 2)
            )
        z, bath_edits = map_editor(
            z, xs, ys, key + "bathdrawing", "Edit initial surface on map", "m"
        )
        dem = np.column_stack((x, y, z))
        domain.caption(
            f"Active footprint: {len(xs)} × {len(ys)} nodes, "
            f"E {xs[0]:g}–{xs[-1]:g} m, N {ys[0]:g}–{ys[-1]:g} m. "
            f"Simulation duration: {duration:g} years."
        )
        with domain:
            domain_map(xs, ys, key, assets, imported=bool(dem_file))
        map_view(x, y, z, f"Initial surface at {start:g} Ma", "m", key + "bath")
        st.markdown("**Subsidence history**")
        method = st.radio(
            "Structural forcing",
            ["Interval rates", "Dated cumulative maps"],
            horizontal=True,
            key=key + "structmode",
        )
        depth_grids = depth_references(key, markers, assets)
        if method == "Dated cumulative maps":
            history, events = cumulative_history(key, start, end, xs, ys, assets)
            interval_drawings = []
            sel = (
                st.selectbox(
                    "Structural interval",
                    range(len(events)),
                    format_func=lambda i: (
                        f"{history[i]['older_Ma']:g} to {history[i]['younger_Ma']:g} Ma"
                    ),
                    key=key + "cumevent",
                )
                if events
                else None
            )
        else:
            st.caption(
                "Enter positive-down corner rates in m/Myr or reference an uploaded XYZ rate map by filename. Uncovered intervals have zero displacement."
            )
            uploads = st.file_uploader(
                "Subsidence rate maps (X, Y, m/Myr)",
                accept_multiple_files=True,
                type=["csv", "xyz", "txt"],
                key=key + "maps",
            )
            maps = {f.name: f for f in uploads}
            cols = ["older_Ma", "younger_Ma", "SW", "SE", "NW", "NE", "map_file"]
            history = edit_rows(
                "Structural intervals",
                cols,
                [[start, end, 500.0, 500.0, 500.0, 500.0, ""]],
                key + "history",
            )
            events = []
            interval_drawings = []
            sel = None
            if history:
                sel = st.selectbox(
                    "Structural interval",
                    range(len(history)),
                    format_func=lambda i: (
                        f"{history[i]['older_Ma']:g} → {history[i]['younger_Ma']:g} Ma"
                    ),
                    key=key + "event",
                )
            for index, row in enumerate(history):
                t0, t1 = [round((start - row[c]) * 1e6, 8) for c in cols[:2]]
                name = row["map_file"]
                if pd.notna(name) and str(name).strip():
                    if name not in maps:
                        raise ValueError(f"Upload the subsidence map {name}.")
                    a = read_numbers(maps[name].getvalue(), 3)
                    _, _, order = regular_grid(a)
                    if a.shape != dem.shape or not np.allclose(
                        a[order, :2], dem[:, :2], rtol=0, atol=1e-6
                    ):
                        raise ValueError(
                            f"{name} must match the initial surface XY nodes."
                        )
                    rates = a[order, 2]
                else:
                    rates = surface(x, y, *(row[c] for c in cols[2:6]))
                rates, drawings = map_editor(
                    rates,
                    xs,
                    ys,
                    f"{key}tectonic:{t0}:{t1}",
                    "Edit interval subsidence rate on map",
                    "m/Myr",
                    visible=index == sel,
                )
                interval_drawings.append(drawings)
                events.append(dict(start_yr=t0, end_yr=t1, rate=rates / 1e6))
        if events:
            e = events[sel]
            kind = st.radio(
                "Structural map",
                ["Interval subsidence", "Evolved basement elevation"],
                horizontal=True,
                key=key + "mapkind",
            )
            displacement = e["rate"] * (e["end_yr"] - e["start_yr"])
            if kind == "Interval subsidence":
                values, title = displacement, "Interval subsidence (+ down)"
            else:
                values = z.copy()
                for event in events:
                    years = max(
                        0.0, min(e["end_yr"], event["end_yr"]) - event["start_yr"]
                    )
                    values -= event["rate"] * years
                title = f"Tectonic-only basement at {history[sel]['younger_Ma']:g} Ma (+ up)"
            map_view(x, y, values, title, "m", key + "disp")
        triangle = go.Figure()
        triangle.add_scatter(
            x=[start, end, end, start], y=[0, 0, -1, 0], mode="lines", showlegend=False
        )
        triangle.add_scatter(
            x=[start], y=[0], mode="markers", name="Initial bathymetry"
        )
        for name, age in markers.items():
            triangle.add_scatter(
                x=[age],
                y=[0],
                text=[name],
                mode="markers",
                showlegend=False,
                hovertemplate="%{text} · %{x} Ma",
            )
        triangle.add_scatter(
            x=[r["younger_Ma"] for r in history],
            y=[(r["younger_Ma"] - start) / (start - end) for r in history],
            mode="markers",
            name="Subsidence",
        )
        triangle.add_scatter(
            x=[end] * len(depth_grids),
            y=[(r["age_Ma"] - start) / (start - end) for r in depth_grids],
            text=[r["marker"] for r in depth_grids],
            mode="markers",
            name="Present-day depths",
            hovertemplate="%{text}",
        )
        triangle.update_layout(
            height=250,
            xaxis_title="Geological age (Ma)",
            xaxis_autorange="reversed",
            yaxis_visible=False,
            margin=dict(t=10, b=30),
        )
        st.plotly_chart(triangle,key=key+"timeline")
    with supply:
        fields = [
            "inlet",
            "start_yr",
            "end_yr",
            "x_m",
            "y_m",
            "water_m3_yr",
            "load_Mt_yr",
        ]
        if tracking:
            fields.insert(1, "class")
            st.caption(
                "Available sediment classes: "
                + ", ".join(str(c["name"]) for c in classes)
            )
        else:
            st.caption("Bulk river supply uses a sediment density of 2,650 kg/m³.")
        inlet = st.radio(
            "River supply",
            [
                "River mixtures",
                "Custom schedule",
                "Steady inlet",
                "Early sediment pulse",
            ],
            index=1,
            horizontal=True,
            key=key + "riverpreset",
            help="Start with a river at the middle of the southern model edge. Move its coordinates to your entry point in the schedule. Fluxes are example scenarios.",
        )
        defaults = []
        if inlet == "River mixtures":
            names = [c["name"] for c in classes]
            fields = [
                "inlet",
                "start_yr",
                "end_yr",
                "x_m",
                "y_m",
                "water_m3_s",
                "load_Mt_yr",
                *[f"{n} (%)" for n in names],
            ]
            defaults = [
                [
                    "River A",
                    0.0,
                    duration,
                    float(np.median(xs)),
                    float(ys[1]),
                    1.0,
                    0.01,
                    *[100.0 if i == 0 else 0.0 for i in range(len(names))],
                ]
            ]
            st.caption(
                "Use one row per river and active interval. Enter its total discharge and sediment load once. Class percentages are by mass and must sum to 100%."
            )
        elif inlet != "Custom schedule":
            if tracking and not classes:
                raise ValueError("Add a sediment class before placing a river inlet.")
            inflow = dict(
                inlet="River A",
                start_yr=0.0,
                end_yr=duration,
                x_m=float(np.median(xs)),
                y_m=float(ys[1]),
                water_m3_yr=31_557_600.0,
                load_Mt_yr=0.01,
            )
            if tracking:
                inflow["class"] = classes[0]["name"]
            if inlet == "Early sediment pulse":
                inflow.update(end_yr=duration / 2, load_Mt_yr=0.02)
            defaults = [[inflow[f] for f in fields]]
            st.caption(
                "Example inlet discharge is 1 m³/s. Both presets deliver the same total sediment over the run."
            )
        if inlet == "River mixtures" and not st.toggle(
            "Edit multiple rivers or custom intervals", key=key + "river_table"
        ):
            rows = single_river(key, classes, xs, ys, markers, start, end)
        else:
            rows = forcing_intervals(
                "River inputs",
                fields,
                defaults,
                key
                + "rivers"
                + (inlet if defaults else "")
                + ("|".join(names) if inlet == "River mixtures" else ""),
                start,
            )
        river_recipes=[]
        if inlet == "River mixtures":
            rows,river_recipes=distributed_rivers(rows,xs,ys,key)
            rows = mixed_sources(rows, classes)
        if rows:
            frame = pd.DataFrame(rows).drop_duplicates(["inlet", "x_m", "y_m"])
            ix = slice(None, None, max(1, len(xs) // 150))
            iy = slice(None, None, max(1, len(ys) // 150))
            fig = go.Figure(
                go.Heatmap(
                    x=xs[ix],
                    y=ys[iy],
                    z=dem[:, 2].reshape(len(ys), len(xs))[iy, ix],
                    colorscale="Earth",
                    colorbar={"title": "Bed (m)"},
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=frame.x_m,
                    y=frame.y_m,
                    text=frame.inlet,
                    mode="markers+text",
                    marker={
                        "color": "white",
                        "size": 10,
                        "line": {"color": "black", "width": 1},
                    },
                    textposition="top center",
                )
            )
            fig.update_layout(
                title="Sediment inlets",
                xaxis=dict(title="Easting (m)", range=[xs.min(), xs.max()]),
                yaxis=dict(
                    title="Northing (m)", range=[ys.min(), ys.max()], scaleanchor="x"
                ),
            )
            st.plotly_chart(fig, key=key + "inlets")
        budget_panel = st.container()
    with climate:
        seasonal = st.checkbox("Define rainfall by interval", key=key + "variable_rain")
        rain = []
        if seasonal:
            rain = edit_rows(
                "Rainfall intervals",
                ["start_yr", "end_yr", "rain_m_yr"],
                [[0.0, duration, 1.0]],
                key + "rains",
            )
            if not rain:
                raise ValueError("Add at least one rainfall interval.")
        else:
            number("rainfall_m_year", "Rainfall (m/year)", min_value=0.0)
    with waves:
        wave_settings = None
        if st.checkbox(
            "Enable wave-driven sediment redistribution", key=key + "usewaves"
        ):
            a, b = st.columns(2)
            step = a.number_input(
                "Wave update interval (yr)",
                value=float(process_step),
                min_value=0.001,
                help="Time between wave redistributions. The default follows the maximum transport step.",
                key=key + "twave",
            )
            size = b.number_input(
                "Wave grid spacing (m)",
                value=float(xs[1] - xs[0]),
                min_value=1.0,
                help="Spacing of the wave grid. Start at the DEM spacing.",
                key=key + "wres",
            )
            d50 = a.number_input(
                "Wave sediment D50 (mm)",
                value=0.1,
                min_value=0.001,
                help="Median grain diameter for wave transport. The starter value of 0.1 mm represents fine sand.",
                key=key + "wd50",
            )
            base = b.number_input(
                "Wave base depth (m)",
                value=20.0,
                min_value=0.1,
                help="Depth limit for wave redistribution. The starter scenario uses 20 m.",
                key=key + "wbase",
            )
            st.caption(
                "Use identical start/end times for climates in one interval. Activity is percent of that interval. Direction is where waves come from: east 0°, north 90°."
            )
            climate_preset = st.radio(
                "Wave climate scenario",
                ["Persistent swell", "Seasonal reversal"],
                horizontal=True,
                key=key + "wavepreset",
                help="The example climates use a 1 m wave height. Adjust directions and heights to match your basin.",
            )
            seasonal_waves = climate_preset == "Seasonal reversal"
            climates = (
                [[0.0, duration, 1.0, 90.0, 70.0], [0.0, duration, 1.0, 270.0, 30.0]]
                if seasonal_waves
                else [[0.0, duration, 1.0, 90.0, 100.0]]
            )
            wave_events = forcing_intervals(
                "Wave climates",
                ["start_yr", "end_yr", "height_m", "direction_deg", "activity_pct"],
                climates,
                key + "waveevents" + ("seasonal" if seasonal_waves else ""),
                start,
            )
            if wave_events:
                chart = go.Figure()
                for r in wave_events:
                    chart.add_scatterpolar(
                        theta=[r["direction_deg"]] * 2,
                        r=[0, r["height_m"]],
                        mode="lines+markers",
                        name=f"{r['start_yr']:g}–{r['end_yr']:g} yr · {r['activity_pct']:g}%",
                    )
                chart.update_layout(
                    polar=dict(
                        radialaxis_title="Height (m)",
                        angularaxis=dict(direction="counterclockwise"),
                    )
                )
                st.plotly_chart(chart, key=key + "waverose")
            wave_settings = dict(
                interval=step, spacing=size, d50_mm=d50, base_m=base, events=wave_events
            )
    with output:
        history_fields, history_depth = histories_editor(key+"history")
        options = output_editor()
        cfg["initial_porosity"] = st.number_input(
            "Surface porosity (fraction)",
            value=0.52,
            min_value=0.001,
            max_value=0.999,
            help="Initial pore volume fraction. The starter value 0.52 means 52% pore volume.",
            key=key + "poro0",
        )
        cfg["compaction_per_km"] = st.number_input(
            "Athy compaction coefficient (1/km)",
            value=0.47,
            min_value=0.001,
            help="Controls how quickly porosity falls with burial. The starter value is 0.47 per kilometre.",
            key=key + "poroC",
        )
    with structure:
        flexure = flexure_controls(key, process_step)
    regime = None
    with processes:
        st.markdown("**River transport through time**")
        timing = st.radio(
            "River delivery pattern",
            ["Steady within each interval", "Background flow and flood episodes"],
            horizontal=True,
            key=key + "transport_timing",
            help="Flood episodes concentrate the same total river water and sediment into shorter periods. The solver recalculates flow, erosion and deposition at each change.",
        )
        if timing == "Background flow and flood episodes":
            if not rows:
                st.info("Add an inlet under Sediment supply to apply flood episodes.")
            period = st.selectbox(
                "Repeat an episode every",
                [1000, 10000, 50000, 100000],
                index=1,
                format_func=lambda y: f"{y:,} years",
                key=key + "floodcycle",
                help="A geological episode represents a flood-prone period. The cycle starts when each river interval opens. A short final cycle keeps the same proportions.",
            )
            duty = st.slider(
                "Time in flood conditions (%)", 5, 95, 20, 5, key=key + "floodtime"
            )
            water = st.slider(
                "Water delivered during floods (%)",
                0,
                100,
                60,
                5,
                key=key + "floodwater",
            )
            by_class = len(classes) > 1 and st.toggle(
                "Give sand and mud different flood shares",
                key=key + "flood_classes",
                help="Concentrate one class into flood periods while preserving its total supply over each river interval.",
            )
            curve_shares = [("Water", water)]
            load = (
                80
                if by_class
                else st.slider(
                    "Sediment delivered during floods (%)",
                    0,
                    100,
                    80,
                    5,
                    key=key + "floodload",
                )
            )
            regime = dict(
                period_yr=period,
                event_fraction=duty / 100,
                water_fraction=water / 100,
                load_fraction=load / 100,
            )
            if by_class:
                fractions = {}
                for c in classes:
                    name = c["name"]
                    share = st.slider(
                        f"{name} load delivered during floods (%)",
                        0,
                        100,
                        load,
                        5,
                        key=key + "flood_share" + name,
                    )
                    fractions[name] = share / 100
                    curve_shares.append((name, share))
                regime["class_load_fractions"] = fractions
            else:
                curve_shares.append(("Sediment", load))
            st.caption(
                f"Flood discharge is {water / duty:.2g}× mean river flow. Background discharge is {(100 - water) / (100 - duty):.2g}× mean flow."
            )
            if rows:
                preview = go.Figure()
                for label, share in curve_shares:
                    low = (100 - share) / (100 - duty)
                    preview.add_scatter(
                        name=label,
                        x=[0, period * duty / 100, period],
                        y=[share / duty, low, low],
                        mode="lines",
                        line_shape="hv",
                    )
                preview.add_hline(y=1, line_dash="dot")
                preview.update_layout(
                    xaxis_title="Years from start of river cycle",
                    yaxis_title="Rate / mean rate",
                    height=280,
                    margin={"t": 20},
                )
                st.plotly_chart(preview, key=key + "flood_preview")
        st.markdown("**Channel incision and downslope transport**")
        for field, label in [
            ("erodibility", "Bulk stream-power erodibility"),
            ("aerial_diffusion", "Aerial diffusion (m²/year)"),
            ("marine_diffusion", "Marine diffusion (m²/year)"),
        ]:
            number(field, label, min_value=0.0, format="%.6g")
        if classes and "diffusion_land" in classes[0]:
            st.table(
                [
                    {
                        "Sediment": c["name"],
                        "Land diffusion (m²/yr)": cfg["aerial_diffusion"]
                        * c["diffusion_land"],
                        "Marine diffusion (m²/yr)": cfg["marine_diffusion"]
                        * c["diffusion_marine"],
                    }
                    for c in classes
                ]
            )
        with st.expander("Adjust how channel incision responds to discharge and slope"):
            cfg["stream_power_m"] = st.slider(
                "Discharge exponent",
                0.0,
                2.0,
                0.5,
                0.05,
                key=key + "stream_m",
                help="The Badlands default is 0.5. At fixed slope, doubling discharge multiplies the stream-power term by 2 raised to this exponent. Recalibrate erodibility when changing it.",
            )
            cfg["stream_power_n"] = st.slider(
                "Slope exponent",
                0.1,
                3.0,
                1.0,
                0.1,
                key=key + "stream_n",
                help="The default is 1.0, a linear slope response. A larger exponent increases the contrast between steep and gentle channels.",
            )
        if st.toggle(
            "Allow sediment to settle on gentle alluvial plains",
            key=key + "floodplain",
            help="Uses Badlands' slope-dependent alluvial deposition. The default run leaves this extra depositional process off.",
        ):
            cfg["alluvial_slope"] = (
                st.number_input(
                    "Maximum channel gradient (m/km)",
                    min_value=0.01,
                    value=1.0,
                    key=key + "alluvial_gradient",
                    help="A scenario value of 1 m/km means one metre of fall per kilometre. Both adjacent reaches must meet the native slope criterion.",
                )
                / 1000
            )
            cfg["alluvial_fill"] = (
                st.slider(
                    "Local relief available for deposition (%)",
                    1,
                    100,
                    50,
                    key=key + "alluvial_fill",
                    help="At 50%, the native deposition limit uses half the upstream elevation drop. The actual deposit also depends on sediment available to the river.",
                )
                / 100
            )
        resistance = resistance_controls(key, xs, ys, classes)
    sequence_bounds = [
        (round((start - age) * 1e6, 8), name) for name, age in markers.items()
    ]
    if rows:
        schedule = transport_schedule(rows, regime)
        budget = pd.DataFrame(
            sediment_budget(schedule, classes, duration, sequence_bounds)
        )
        with budget_panel:
            st.markdown("**Prescribed river budget**")
            if not budget.empty:
                st.caption(
                    f"{budget.mass_Mt.sum():,.3g} Mt supplied · {budget.solid_km3.sum():,.3g} km³ of solid sediment. Volumes exclude pore space."
                )
                st.dataframe(
                    budget[
                        [
                            "interval",
                            "inlet",
                            "sediment",
                            "phase",
                            "mass_Mt",
                            "solid_km3",
                            "water_m3",
                        ]
                    ].rename(
                        columns={
                            "mass_Mt": "Mass (Mt)",
                            "solid_km3": "Solid volume (km³)",
                            "water_m3": "Water (m³)",
                        }
                    ),
                    hide_index=True,
                )
    with scripts_tab:
        options["calculation_script"] = script_editor(key+"script", classes, history_fields)
    with uncertainty:
        ranges = uncertainty_editor(key+"uncertain")
    if duration/display < 1 or display/layer < 1 or not all(np.isclose(v,round(v),rtol=0,atol=1e-8) for v in (duration/display,display/layer)):
        raise ValueError("Choose a snapshot interval that divides the model duration and contains whole layers.")
    if cfg.get("process_min_step_years",0) > process_step:
        raise ValueError(f"Minimum process step exceeds the effective maximum of {process_step:g} years.")
    metadata = dict(
        history_fields=history_fields,
        history_shallow_m=history_depth,
        uncertainty_ranges_pct=ranges,
        transport_regime=regime,
        flexure=flexure,
        substrate_map=resistance["recipe"] if resistance else None,
        start_Ma=start,
        markers=marker_rows,
        picks=picks,
        structural_method=method,
        depth_grids=depth_grids,
        river_intervals=river_recipes,
        geological_assets=["geology/" + n for n in assets],
        end_Ma=end,
        reference=provenance,
        cycles=cycles,
        dem_source=dem_file.name if dem_file else "generated",
        initial_vertical_convention=convention
        if dem_file
        else "Elevation (positive up)",
        surface_edits=edits,
        bathymetry_map_edits=bath_edits,
        subsidence_map_edits=interval_drawings,
        structural_intervals=history,
        classes=classes,
        sources=rows,
        active_layer_m=active,
        rainfall_history=rain,
        wave_settings=wave_settings,
    )
    design = dict(
        geological_assets=assets,
        transport_regime=regime,
        sequence_bounds=sequence_bounds,
        flexure=flexure,
        substrate=resistance,
        metadata=metadata,
        events=events,
        curve=curve,
        classes=classes,
        sources=rows,
        active_m=active,
        rainfall=rain,
        waves=wave_settings,
    )
    return run_name, cfg, dem, design, options
