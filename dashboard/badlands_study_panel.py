"""Sensitivity, model fit and empirical risk for full Badlands realizations."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from badlands_runtime import DISTRIBUTION, LINUX_HOME, probe_runtime
from badlands_study import (
    FACTORS,
    RESPONSES,
    SAMPLE,
    SCREEN,
    available_factors,
    create_study,
    design,
    response_surface,
    results,
)
from run_badlands_fsm import read_status, write_status


def launch(study, root):
    (study / "cancel.request").unlink(missing_ok=True)
    write_status(study, status="queued", stage="Waiting for worker", error="")
    try:
        with (study / "worker.log").open("a") as log:
            subprocess.Popen(
                [
                    sys.executable,
                    str(root / "scripts/badlands_study.py"),
                    str(study.resolve()),
                ],
                cwd=root,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
    except OSError as exc:
        write_status(study, status="failed", error=str(exc))
        raise


@st.cache_data(ttl=300, show_spinner=False)
def existing_solver():
    if os.name == "nt":
        runtime = {
            "backend": "wsl",
            "distribution": DISTRIBUTION,
            "python": LINUX_HOME + "/env/bin/python",
        }
        if probe_runtime(runtime):
            return runtime
    return None


def observations(project, key):
    picks = (
        project / "FSM pyBadlands/runs/Stenlille_marker_cal_05/calibration/all_ties.csv"
    )
    choices = ["Model outputs only", "Upload observations"]
    if picks.is_file():
        choices.append("Stenlille held-out markers")
        if picks.with_name("seismic.csv").is_file():
            choices.append("Stenlille seismic and held-out markers")
    mode = st.selectbox("Compare against", choices, key=key + "obs")
    if mode.startswith("Stenlille"):
        ties = pd.read_csv(picks)
        frame = ties.query("group == 'held out'")
        st.caption(
            "Compares preserved height above Base Gassum at the five held-out wells. Use with the Stenlille model coordinate and age framework."
        )
        markers = frame.rename(
            columns={
                "x": "x_m",
                "y": "y_m",
                "t": "elapsed_years",
                "observed_above_base_m": "observed_m",
            }
        )
        if mode == "Stenlille held-out markers":
            return markers
        # Recover the project's map-to-model transform from the saved well coordinates.
        center = ties[["easting", "northing"]].mean().to_numpy()

        def coords(df):
            return np.column_stack(
                (df[["easting", "northing"]].to_numpy() - center, np.ones(len(df)))
            )

        xy = ties[["x", "y"]].to_numpy()
        affine, _, rank, _ = np.linalg.lstsq(coords(ties), xy, rcond=None)
        if rank != 3 or not np.allclose(coords(ties) @ affine, xy, atol=0.1, rtol=0):
            raise ValueError(
                "The saved well coordinates do not define a consistent map transform."
            )
        seismic = (
            pd.read_csv(picks.with_name("seismic.csv"))
            .query("interval == 'full'")
            .dropna(subset=["observed_m"])
            .copy()
        )
        seismic[["x_m", "y_m"]] = coords(seismic) @ affine
        return pd.concat([markers, seismic], ignore_index=True)
    if mode == "Upload observations":
        st.caption(
            "CSV columns: x_m, y_m, observed_m. Use local model XY. For dated markers, add elapsed_years and supply height above the model base. Leave time blank for total seismic thickness."
        )
        upload = st.file_uploader(
            "Seismic thickness or marker picks", type="csv", key=key + "file"
        )
        if upload is None:
            raise ValueError(
                "Choose an observation CSV to include well or seismic fit."
            )
        return pd.read_csv(upload)


def study_panel(project, root, runs, external, allow_setup, installed, key):
    study_root = project / "FSM pyBadlands" / "studies"
    setup, history = st.tabs(["Design a study", "Study results"])
    with setup:
        choices = list(runs)
        if any(p.name == "Stenlille_marker_cal_05" for p in choices):
            fine = root / "outputs/Gassum_500m/embayment_500m"
            if (fine / "model.xml").is_file():
                choices.insert(0, fine)
        pending = st.session_state.pop(key + "pending_base", None)
        if pending in choices:
            st.session_state[key + "base"] = pending
        choice = st.selectbox(
            "Baseline model",
            [*choices, "Other prepared run folder"],
            format_func=lambda x: x.name if isinstance(x, Path) else x,
            key=key + "base",
        )
        path = (
            str(choice)
            if isinstance(choice, Path)
            else st.text_input("Baseline folder containing model.xml", key=key + "path")
        )
        if path:
            try:
                source = Path(path).resolve()
                if not all(
                    (source / f).is_file()
                    for f in ("model.xml", "settings.json", "run_model.py")
                ):
                    raise ValueError(
                        "Choose a prepared Badlands run containing its XML, settings and solver script."
                    )
                if not external and not installed:
                    external = existing_solver()
                created = configure(
                    study_root,
                    source,
                    project,
                    root,
                    external,
                    allow_setup,
                    installed,
                    key + str(source),
                )
                if created:
                    st.session_state[key + "history"] = created
                    st.rerun()
            except (OSError, ValueError, KeyError) as exc:
                st.info(str(exc))
    with history:
        folders = sorted(
            (
                p
                for p in study_root.glob("*")
                if not p.name.startswith(".") and (p / "design.json").is_file()
            ),
            reverse=True,
        )
        if not folders:
            st.caption("Saved studies will appear here after you start a design.")
            return
        study = st.selectbox(
            "Saved study", folders, format_func=lambda p: p.name, key=key + "history"
        )
        active = read_status(study).get("status") in {"queued", "running"}
        st.fragment(run_every=4 if active else None)(show_results)(
            study, root, key + study.name, active
        )


def configure(parent, source, project, root, external, allow_setup, installed, key):
    factors = available_factors(source)
    saved = (
        json.loads((source / "settings.json").read_text())
        .get("model_builder", {})
        .get("uncertainty_ranges_pct")
    )
    chosen = st.multiselect(
        "Uncertain inputs",
        factors,
        default=factors[:2] if saved is None else [k for k in saved if k in factors],
        format_func=lambda k: FACTORS[k][0],
        key=key + "factors",
    )
    ranges = {}
    for factor in chosen:
        lo, hi = st.slider(
            f"{FACTORS[factor][0]} (% of baseline)",
            1,
            300,
            tuple((saved or {}).get(factor, (75, 125))),
            key=key + factor,
            help=FACTORS[factor][2]
            + " 100% uses the baseline value. Choose a lower and an upper bound.",
        )
        ranges[factor] = (lo / 100, hi / 100)
    method = st.radio(
        "Study design",
        [SCREEN, SAMPLE],
        horizontal=True,
        key=key + "method",
        help="One factor at a time screens low and high settings. Latin hypercube varies inputs jointly, sampling independent uniform ranges for risk estimates.",
    )
    size, seed = 0, 0
    if method == SAMPLE:
        a, b = st.columns(2)
        total = a.number_input(
            "Total models to run",
            min_value=3,
            max_value=257,
            value=13,
            key=key + "total_models",
            help="Includes one reference model. For 60 runs, enter 60. The other 59 models sample the input ranges and determine the risk estimates.",
        )
        size = total - 1
        seed = b.number_input(
            "Sampling seed",
            0,
            2**31 - 1,
            42,
            key=key + "seed",
            help="Reuse a seed and ranges to reproduce the same design.",
        )
    else:
        st.caption("This design runs one reference plus two models per selected input (low and high). Choose Latin hypercube to set a total model count.")
    rows = design(ranges, method, size, seed)
    data = observations(project, key)
    with st.expander(f"Preview {len(rows)} simulations"):
        st.dataframe(pd.DataFrame(rows), hide_index=True)
    st.caption(
        f"{len(rows)} models will run sequentially: 1 reference + {len(rows) - 1} "
        f"{'sampled' if method == SAMPLE else 'low/high'} models."
    )
    if (source / "start_utc.txt").exists() and (source / "end_utc.txt").exists():
        elapsed = pd.Timestamp(
            (source / "end_utc.txt").read_text().strip()
        ) - pd.Timestamp((source / "start_utc.txt").read_text().strip())
        if elapsed.total_seconds() > 0:
            st.caption(
                f"At the baseline's recorded runtime, this design takes approximately {len(rows) * elapsed.total_seconds() / 3600:.1f} solver hours. Individual cases can vary."
            )
    if not installed and not allow_setup and not external:
        allow_setup = st.checkbox(
            "Allow one-time managed solver installation for this study",
            key=key + "install",
            help="Downloads the Badlands runtime if required. To use an existing installation, select it in Advanced solver settings.",
        )
    if st.button(
        "Run sensitivity study",
        icon=":material/play_arrow:",
        key=key + "start",
        disabled=not (installed or allow_setup or external),
    ):
        study = create_study(
            parent, source, ranges, method, size, seed, external, allow_setup, data
        )
        launch(study, root)
        return study


def show_results(study, root, key, was_active):
    plan = json.loads((study / "design.json").read_text())
    state = read_status(study)
    active = state.get("status") in {"queued", "running"}
    if was_active and not active:
        st.rerun()
    df = results(study, plan)
    done = df[df.status == "completed"]
    st.progress(
        len(done) / len(df),
        text=f"{len(done)} of {len(df)} completed · {state.get('stage', 'Prepared')}",
    )
    st.caption(f"Baseline model: {plan['source']}")
    if state.get("error"):
        st.error(state["error"])
    if active and st.button("Stop study", key=key + "stop"):
        (study / "cancel.request").touch()
        current = state.get("current")
        if current and Path(current).is_dir():
            (Path(current) / "cancel.request").touch()
        st.info("Stop requested.")
    if (
        state.get("status") in {"failed", "cancelled"}
        and not (study / "worker.lock").exists()
        and st.button("Retry unfinished cases", key=key + "retry")
    ):
        launch(study, root)
        st.rerun()
    st.dataframe(df.dropna(axis=1, how="all"), hide_index=True)
    st.download_button(
        "Download study results",
        df.to_csv(index=False),
        "study_results.csv",
        "text/csv",
        key=key + "csv",
    )
    if not done.empty:
        with st.expander("Inspect a completed case"):
            chosen = st.selectbox("Case", done.case.tolist(), key=key + "inspect")
            directory = study / chosen / done.set_index("case").loc[chosen, "folder"]
            st.text(str(directory))
            st.download_button(
                "Download case XML",
                (directory / "model.xml").read_bytes(),
                f"{chosen}.xml",
                key=key + "xml",
            )
    if len(done) != len(df):
        st.caption(
            "Sensitivity and probability summaries become available once all cases complete."
        )
        return
    labels = {
        **RESPONSES,
        **{
            r: f"{r[5:]} (volume-weighted mean over valid cells)"
            for r in done
            if r.startswith("calc_")
        },
    }
    responses = [r for r in labels if r in done and done[r].notna().all()]
    metric = st.selectbox(
        "Response", responses, format_func=labels.get, key=key + "response"
    )
    factors = list(plan["ranges"])
    ref = done.set_index("case").loc["reference", metric]
    if plan["method"] == SCREEN:
        effects = []
        indexed = done.set_index("case")
        for f in factors:
            for level in ("low", "high"):
                effects.append(
                    {
                        "Input": FACTORS[f][0],
                        "Setting": level,
                        "Change from reference": indexed.loc[f"{f}_{level}", metric]
                        - ref,
                    }
                )
        st.caption(
            f"Reference: {ref:.3g}. Each bar changes one input while the others stay at their baseline values."
        )
        st.plotly_chart(
            px.bar(
                pd.DataFrame(effects),
                x="Change from reference",
                y="Input",
                color="Setting",
                barmode="group",
                orientation="h",
            ),
            key=key + "effects",
        )
        return
    sample = done[done.case != "reference"]
    q = sample[metric].quantile([0.1, 0.5, 0.9])
    for col, (label, value) in zip(st.columns(3), q.items(), strict=True):
        col.metric(f"P{int(label * 100)}", f"{value:.3g}")
    st.caption(
        "Ascending percentiles of the sampled runs. Probabilities assume independent, uniform input ranges. The reference run is excluded."
    )
    a, b = st.columns(2)
    op = a.selectbox(
        "Count as risk when response is", ["below", "above"], key=key + "op"
    )
    threshold = b.number_input(
        "Decision threshold", value=float(ref), key=key + metric + "threshold"
    )
    hits = (
        (sample[metric] < threshold) if op == "below" else (sample[metric] > threshold)
    )
    st.metric(
        "Estimated risk",
        f"{hits.mean():.0%}",
        help=f"{hits.sum()} of {len(hits)} simulations meet the selected condition.",
    )
    st.caption(
        f"{hits.sum()} of {len(hits)} sampled models are {op} {threshold:g}. One case represents {100 / len(hits):.1f} percentage points."
    )
    st.plotly_chart(
        px.histogram(sample, x=metric, labels=labels).add_vline(x=threshold),
        key=key + "hist",
    )
    corr = (
        sample[factors + [metric]].corr(method="spearman")[metric].drop(metric).dropna()
    )
    if not corr.empty:
        ranked = corr.rename(index=lambda f: FACTORS[f][0]).sort_values()
        st.bar_chart(ranked.rename("Rank correlation"), horizontal=True)
        st.caption(
            "Rank correlation measures monotonic association in these runs. Small ensembles and interactions can change the ranking."
        )
    with st.expander("Explore a response surface"):
        st.caption(
            "Estimate a response between simulated settings using linear terms and pairwise interactions. Leave-one-out errors show how well the surface predicts omitted runs."
        )
        if st.checkbox("Explore input settings", key=key + "surface"):
            point = {}
            for factor, (low, high) in plan["ranges"].items():
                point[factor] = (
                    st.slider(
                        FACTORS[factor][0] + " (%)",
                        round(100 * low),
                        round(100 * high),
                        100,
                        key=key + "proxy" + factor,
                    )
                    / 100
                )
            fit = response_surface(sample, plan["ranges"], metric, point)
            if fit is None:
                st.info(
                    "The response is constant or the design needs more independent cases to validate this surface."
                )
            else:
                prediction, q2, rmse = fit
                st.caption(f"Leave-one-out Q² {q2:.2f} · prediction RMSE {rmse:.3g}")
                if q2 > 0:
                    st.metric("Response surface estimate", f"{prediction:.3g}")
                else:
                    st.info(
                        "The surface predicts omitted cases poorly. Use the directly simulated responses for this design."
                    )
    with st.expander("Thickness risk map"):
        if st.checkbox("Show spatial probability", key=key + "showmap"):
            limit = st.number_input(
                "Minimum required thickness (m)",
                min_value=0.0,
                value=100.0,
                key=key + "maplimit",
            )
            count = None
            for row in sample.itertuples():
                with np.load(study / row.case / row.folder / "thickness_map.npz") as m:
                    if count is None:
                        x, y = m["x"], m["y"]
                        count = np.zeros((len(y), len(x)), dtype=int)
                    if not np.array_equal(x, m["x"]) or not np.array_equal(y, m["y"]):
                        st.error(
                            "Case grids differ. A shared XY grid is required for a probability map."
                        )
                        return
                    count += m["thickness"] < limit
            st.plotly_chart(
                px.imshow(
                    100 * count / len(sample),
                    x=x,
                    y=y,
                    origin="lower",
                    range_color=(0, 100),
                    labels={
                        "x": "Local X (m)",
                        "y": "Local Y (m)",
                        "color": "Below minimum (%)",
                    },
                ),
                key=key + "map",
            )
            east, north = np.meshgrid(x, y)
            table = pd.DataFrame(
                {
                    "x_m": east.ravel(),
                    "y_m": north.ravel(),
                    "minimum_thickness_m": limit,
                    "samples": len(sample),
                    "below_minimum": count.ravel(),
                    "probability_pct": 100 * count.ravel() / len(sample),
                }
            )
            st.download_button(
                "Download thickness risk map",
                table.to_csv(index=False),
                "thickness_risk.csv",
                "text/csv",
                key=key + "download_map",
            )
