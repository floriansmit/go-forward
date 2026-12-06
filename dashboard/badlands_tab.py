"""Siliciclastic FSM setup, managed execution, and model handoff."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import streamlit as st
from badlands_fsm import (
    export_grdecl,
    install_export,
    prepare_run,
    stratal_files,
)
from badlands_runtime import cached_runtime, request_windows_support
from run_badlands_fsm import read_status, write_status
from run_badlands_pipeline import ACTIVE_STATUSES


def launch_pipeline(run: Path, root: Path, allow_setup: bool, external: dict | None):
    command = [sys.executable, str(root / "scripts" / "run_badlands_pipeline.py"), "--run-dir", str(run)]
    if allow_setup:
        command.append("--allow-setup")
    if external:
        command.extend(["--backend", external["backend"], "--python", external["python"], "--distribution", external["distribution"]])
    (run / "execution_settings.json").write_text(json.dumps({"allow_setup": allow_setup, "external": external}), encoding="utf-8")
    write_status(run, status="queued", stage="Preparing simulation", error="")
    with (run / "launcher.log").open("a", encoding="utf-8") as log:
        try:
            subprocess.Popen(command, cwd=root, stdout=log, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as exc:
            write_status(run, status="failed", error=str(exc))
            raise


def show_run_progress(run: Path, key: str):
    state = read_status(run)
    status = state.get("status", "prepared")
    previous = st.session_state.get(key + "observed")
    st.session_state[key + "observed"] = status
    if previous in ACTIVE_STATUSES and status not in ACTIVE_STATUSES:
        st.rerun(scope="app")
    st.metric("Run status", status)
    runtime = run / "runtime.json"
    if status == "completed" and runtime.exists():
        steps = json.loads(runtime.read_text(encoding="utf-8")).get("transport_steps")
        if steps:
            st.caption(f"Simulated {steps['total_years']:,g} years in {steps['count']:,} transport steps. "
                       f"Longest step {steps['longest_years']:,g} years.")
            if "inlet_solid_m3_by_class" in steps:
                solid = sum(steps["inlet_solid_m3_by_class"])
                st.caption(f"River inputs over the accepted steps: {solid:,.4g} m³ of solid sediment and {steps['inlet_water_m3']:,.4g} m³ of water.")
    if (run / "river_supply_budget.csv").exists():
        st.download_button("Download river supply by sequence and class", (run / "river_supply_budget.csv").read_bytes(),
                           "river_supply_budget.csv", mime="text/csv", key=key+"river_budget")
    if state.get("stage"):
        st.caption(state["stage"])
    if state.get("error"):
        st.error(state["error"])
    if status in ACTIVE_STATUSES:
        st.status(state.get("stage", "Simulation in progress"), state="running", expanded=False)
    if st.button("Stop simulation", icon=":material/stop:", key=key + "stop", disabled=status not in ACTIVE_STATUSES):
        (run / "cancel.request").touch()
        st.info("Stopping after the current setup transaction, if one is in progress.")
    with st.expander("Run logs", expanded=status == "failed"):
        for name in ("launcher.log", "setup.log", "badlands.log"):
            if (run / name).exists():
                with (run / name).open("rb") as handle:
                    handle.seek(max(0, (run / name).stat().st_size - 12000))
                    content = handle.read().decode("utf-8", errors="replace")
                if content:
                    st.text(name)
                    st.code(content, language="text")


def export_controls(source_dir: Path, key: str, defaults: dict | None = None) -> dict:
    defaults = defaults or {}
    datum = st.number_input("Depth datum elevation (m)", value=float(defaults.get("datum_elevation_m", 0)), key=key + "datum",
                            help="GRDECL Z = datum elevation minus Badlands elevation. No seismic stretch/squeeze is inferred.")
    shallow = st.number_input("Shallow-marine maximum palaeowater depth (m)", min_value=0.1, value=float(defaults.get("shallow_depth_m", 30)), key=key + "shallow")
    minimum = st.number_input("Minimum active mean cell thickness (m)", min_value=0.0, value=float(defaults.get("min_thickness_m", 1e-6)), format="%.6g", key=key + "minimum")
    path = source_dir / "facies_config.json"
    names = json.loads(path.read_text(encoding="utf-8")).get("facies_names", {}) if path.exists() else {}
    codes = []
    for label, default in zip(("Terrestrial", "Shallow marine", "Offshore"), defaults.get("facies_codes", [8, 4, 1]), strict=True):
        if names:
            options = sorted(map(int, names))
            code = st.selectbox(f"{label} facies code", options, index=options.index(default) if default in options else 0,
                                format_func=lambda c: f"{c}: {names[str(c)]}", key=key + label)
        else:
            code = st.number_input(f"{label} facies code", min_value=1, value=default, key=key + label)
        codes.append(int(code))
    return {"datum_elevation_m": datum, "shallow_depth_m": shallow, "min_thickness_m": minimum, "facies_codes": codes}


def render_badlands_tab(project_dir, source_dir, root, load_dataframe, visualize, max_rows):
    key = f"badlands::{project_dir.name}::"
    st.subheader("FSM · pyBadlands")
    st.warning("Facies are environmental proxies. Calibrate the facies mapping and absolute depth datum before T>Map.")
    runs_root = project_dir / "FSM pyBadlands" / "runs"
    runs = sorted((p for p in runs_root.glob("*") if (p / "model.xml").exists()), reverse=True)
    busy = any(read_status(p).get("status") in ACTIVE_STATUSES for p in runs)
    installed = bool(cached_runtime())
    if not installed and any(read_status(p).get("needs_windows_support") for p in runs) and st.button("Enable Windows simulation support", icon=":material/admin_panel_settings:", key=key + "enable_wsl", disabled=busy):
        try:
            request_windows_support()
            st.info("Approve the Windows administrator prompt. Restart Windows if requested, then run the simulation again. No terminal commands are needed.")
        except (OSError, RuntimeError) as exc:
            st.error(str(exc))
    with st.expander("Advanced solver settings"):
        mode = st.selectbox("Solver environment", ["Managed (automatic)", "External Python", "External WSL"], key=key + "mode")
        external = None
        if mode != "Managed (automatic)":
            python = st.text_input("Badlands Python interpreter", "python3", key=key + "python")
            distro = st.text_input("WSL distribution", "Ubuntu-24.04", key=key + "distribution") if mode == "External WSL" else ""
            external = {"backend": "wsl" if mode == "External WSL" else "python", "python": python, "distribution": distro}
        allow_repair = st.checkbox("Allow managed runtime repair downloads", key=key + "repair") if installed else False

    model_tab, risk_tab = st.tabs(["Model setup and results", "Uncertainty and risk analysis"], key=key+"workspace")
    with risk_tab:
        from badlands_study_panel import study_panel
        study_panel(project_dir, root, runs, external, allow_repair, installed, key+"study::")
    with model_tab:
        _model_workspace(project_dir, source_dir, root, load_dataframe, visualize, max_rows,
                         key, runs_root, busy, installed, allow_repair, external)


def _model_workspace(project_dir, source_dir, root, load_dataframe, visualize, max_rows,
                     key, runs_root, busy, installed, allow_repair, external):
    from badlands_builder import model_builder
    try:
        run_name, cfg, dem, design, options = model_builder(key, lambda: export_controls(source_dir, key))
        valid = True
    except (ValueError, TypeError, OSError) as exc:
        st.error(str(exc))
        valid = False
    consent = st.checkbox("Allow the one-time solver download and managed Linux installation (internet and several GB of disk space required)", key=key + "consent") if not installed and external is None else False
    with st.form(key + "setup", border=False):
        execute = st.form_submit_button("Run simulation", icon=":material/play_arrow:", type="primary", disabled=busy or not valid)
        prepare = st.form_submit_button("Prepare run", icon=":material/save:", disabled=busy or not valid)
    if execute or prepare:
        try:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_name):
                raise ValueError("Run name must start with a letter/number and contain only letters, numbers, underscores or hyphens.")
            if execute and external is None and not installed and not consent:
                raise ValueError("Approve the one-time solver setup checkbox before starting the first simulation.")
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S_%fZ")
            run = runs_root / f"{run_name}_{stamp}"
            prepare_run(run, cfg, dem, design=design)
            (run / "export_settings.json").write_text(json.dumps({"filename": run_name + ".grdecl", **options}, indent=2), encoding="utf-8")
            st.session_state[key + "run"] = str(run)
            st.session_state[key + "study::pending_base"] = run
            if execute:
                launch_pipeline(run, root, consent or allow_repair, external)
            st.rerun()
        except (OSError, ValueError) as exc:
            st.error(str(exc))

    runs = sorted((p for p in runs_root.glob("*") if (p / "model.xml").exists()), reverse=True)
    if not runs:
        return
    if key + "pending_run_copy" in st.session_state:
        st.session_state[key+"run"]=st.session_state.pop(key+"pending_run_copy")
    run = Path(st.selectbox("Run", [str(p) for p in runs], format_func=lambda p: Path(p).name, key=key + "run"))
    if st.toggle("Inspect or copy selected model inputs", key=key + "inspect_inputs"):
        import tempfile
        from badlands_geological_setup import saved_inlet_totals
        from badlands_study import FACTORS, available_factors, copy_inputs, prepare_case

        totals = saved_inlet_totals(run)
        if totals:
            st.dataframe(totals, hide_index=True)
            st.caption(
                "Totals across native Badlands inlet locations in each active interval. Distributed supply is tracked separately."
            )
        settings = json.loads((run / "settings.json").read_text(encoding="utf-8"))
        model = settings.get("model_builder", {})
        if model.get("river_intervals"):
            st.caption("Authored source intervals before scenario multipliers")
            st.dataframe(model["river_intervals"], hide_index=True)
        for ref in model.get("depth_grids", []):
            path = (run / ref["asset"]).resolve()
            if path.is_relative_to(run.resolve()) and path.is_file():
                st.download_button(
                    f"{ref['marker']} · present-day depth",
                    path.read_bytes(),
                    path.name,
                    key=key + str(path),
                )
        factors = st.multiselect(
            "Vary inputs in the copy",
            available_factors(run),
            format_func=lambda f: FACTORS[f][0],
            key=key + str(run) + "copyfactors",
        )
        changes = {
            f: st.number_input(
                FACTORS[f][0] + " (% of selected run)",
                min_value=0.01,
                value=100.0,
                key=key + str(run) + "copy" + f,
            )
            / 100
            for f in factors
        }
        if st.button("Prepare model copy", key=key + "copyinputs"):
            target = runs_root / (
                "variant_" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S_%fZ")
            )
            with tempfile.TemporaryDirectory(dir=runs_root) as tmp:
                stage = Path(tmp)
                copy_inputs(run.resolve(), stage / "baseline")
                prepare_case(
                    stage, dict(case=target.name, **changes), stage / "variant"
                )
                if not (stage / "variant/export_settings.json").exists():
                    (stage / "variant/export_settings.json").write_text(
                        json.dumps(
                            {"filename": "badlands.grdecl", "facies_codes": [8, 4, 1]}
                        )
                    )
                (stage / "variant").rename(target)
            st.session_state[key + "pending_run_copy"] = str(target)
            st.rerun()
    interval = 2 if read_status(run).get("status") in ACTIVE_STATUSES else None
    st.fragment(run_every=interval)(show_run_progress)(run, key + str(run))
    if (run / "export_settings.json").is_file() and read_status(run).get("status", "prepared") == "prepared" and not any(run.glob("output*")):
        if st.button("Run this prepared model", key=key+"execute_prepared", disabled=busy,
                     help="Uses the inputs, output properties and calculations saved for the selected run."):
            if external is None and not installed and not consent:
                st.error("Approve solver setup or select an installed external solver before launching.")
            else:
                launch_pipeline(run, root, consent or allow_repair, external)
                st.rerun()
    retryable = read_status(run).get("status") == "failed" and (run / "execution_settings.json").exists() and not any(run.glob("output*")) and not (run / "model_pid.json").exists()
    if retryable and st.button("Retry simulation", icon=":material/replay:", key=key + "retry", disabled=busy):
        try:
            execution = json.loads((run / "execution_settings.json").read_text(encoding="utf-8"))
            launch_pipeline(run, root, execution.get("allow_setup", False) or allow_repair, execution.get("external"))
            st.rerun()
        except (OSError, ValueError) as exc:
            st.error(str(exc))
    with st.expander("Saved model settings"):
        st.json(json.loads((run / "settings.json").read_text(encoding="utf-8")))
        st.download_button("Download model XML", (run / "model.xml").read_bytes(), "model.xml", mime="application/xml", icon=":material/download:", key=key + "xml")
    with st.expander("Manual stratigraphy import or export"):
        files = stratal_files(run)
        snapshot_key = key + str(run) + "::snapshot"
        if files and st.session_state.get(snapshot_key) not in files:
            st.session_state[snapshot_key] = files[-1]
        snapshot = st.selectbox("Regular stratigraphy snapshot", files, index=len(files) - 1 if files else None, format_func=lambda p: p.name, key=snapshot_key)
        path = st.text_input("External sed.timeN.hdf5 file (optional)", key=key + "external")
        source = Path(path.strip()) if path.strip() else snapshot
        filename = st.text_input("GRDECL filename", "badlands_fsm.grdecl", key=key + "filename")
        saved_options = json.loads((run / "export_settings.json").read_text(encoding="utf-8")) if (run / "export_settings.json").exists() else {}
        manual_options = export_controls(source_dir, key + str(run) + "::manual::", saved_options)
        manual_options["calculation_script"] = st.text_area("Post-export property calculations",
            saved_options.get("calculation_script", ""), key=key+str(run)+"manual_script",
            help="Use one uppercase NAME = arithmetic formula per line. Calculations run on the selected snapshot before writing the new grid.")
        if st.button("Export GRDECL", icon=":material/file_export:", key=key + "manual_export", disabled=source is None or busy):
            try:
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*\.grdecl", filename):
                    raise ValueError("Use a simple .grdecl filename.")
                export_grdecl(source, run / "grdecl" / filename, **manual_options)
                st.rerun()
            except (OSError, ValueError, ImportError) as exc:
                st.error(str(exc))
    with st.expander("Compare model with seismic and wells"):
        if source is None or not source.is_file():
            st.caption("Select a regular stratigraphy snapshot above to compare observations.")
        elif st.checkbox("Open result comparison", key=key+"compare"):
            from badlands_comparison import compare_snapshot
            try:
                settings = json.loads((run / "settings.json").read_text(encoding="utf-8")) if source in files else {}
                compare_snapshot(source, key+str(source), saved_options, settings, source_dir / "facies_config.json")
            except (OSError, ValueError, KeyError) as exc:
                st.error(str(exc))
    exports = sorted((run / "grdecl").glob("*.grdecl"))
    if exports:
        pending = st.session_state.pop(key+"prepared_selection", None)
        if pending in exports:
            st.session_state[key+"result"] = pending
        selected = st.selectbox("Exported GRDECL", exports, format_func=lambda p: p.name, key=key + "result")
        if st.toggle("Inspect facies and prepare for FDM", key=key+"workbench"):
            from badlands_result_panel import result_workbench
            try:
                prepared = result_workbench(selected, source_dir, key)
                if prepared:
                    st.session_state[key+"prepared_selection"] = prepared
                    st.rerun()
            except (ValueError, KeyError, OSError) as exc:
                st.error(str(exc))
        st.caption("Add the selected grid to the project's source GRDECLs to use it in the FDM workflow.")
        st.download_button("Download GRDECL", selected.read_bytes(), selected.name, icon=":material/download:", key=key + "download")
        if st.button("Add to source GRDECLs", icon=":material/arrow_forward:", key=key + "adopt"):
            try:
                install_export(selected, source_dir)
                st.rerun()
            except (OSError, ValueError) as exc:
                st.error(str(exc))
        with st.expander("Export provenance"):
            st.json(json.loads(selected.with_suffix(".badlands.json").read_text(encoding="utf-8")))
        if load_dataframe is None:
            if st.button("Open grid in PyVista", key=key + "open_pyvista"):
                visualize(selected)
            return
        with st.expander("Model preview"):
            if st.checkbox("Show model", key=key + "preview"):
                df = load_dataframe(str(selected), max_rows)
                if "ACTNUM" in df:
                    df = df.loc[df["ACTNUM"].astype(float) > 0].copy()
                visualize(df, key + "viewer", "Facies", is_grdecl=True, grdecl_path=str(selected))
