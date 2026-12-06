"""Exercise the new profile tab with a real Streamlit session and HDF5 input."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import h5py
import numpy as np
import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture
def dashboard_workspace(tmp_path, mini_grdecl_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("GO_FORWARD_DATA_ROOT", str(data))
    monkeypatch.setenv("GO_FORWARD_RUNTIME_HOME", str(tmp_path / "runtime"))

    def create(profile, suffix):
        project = data / ("Smoke_" + suffix)
        source = project / "original_grdecl"
        source.mkdir(parents=True)
        shutil.copyfile(mini_grdecl_path, source / "mini.grdecl")
        (source / "facies_config.json").write_text(json.dumps({
            "facies_property": "FACIES", "facies_names": {"1": "Offshore", "4": "Shallow", "8": "Land"},
            "facies_colors": {"1": "#4477aa", "4": "#ddcc77", "8": "#228833"},
        }))
        (project / "project_config.json").write_text(json.dumps({"workflow_profile": profile}))
        return project

    return create


@pytest.mark.parametrize("profile,suffix,first_tab", [
    ("Siliciclastics", "siliciclastics", "FSM · pyBadlands"),
    ("MVP", "mvp", "FSM → FDM (GRDECL → 3D points)"),
    ("Carbonates", "carbonates", "FSM GRDECL → Mesh"),
    ("Crystalline rocks", "crystalline", "GRDECL Inspect"),
])
def test_profile_navigation(dashboard_workspace, profile, suffix, first_tab):
    dashboard_workspace(profile, suffix)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard" / "streamlit_app.py"), default_timeout=60).run()
    assert not app.exception
    assert app.tabs[0].label == ("Pre-processing" if profile != "Crystalline rocks" else first_tab)
    assert first_tab in [t.label for t in app.tabs]
    if profile != "Siliciclastics":
        assert "FSM · pyBadlands" not in [t.label for t in app.tabs]


def test_first_run_requires_setup_consent(dashboard_workspace):
    project = dashboard_workspace("Siliciclastics", "siliciclastics")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard" / "streamlit_app.py"), default_timeout=60).run()
    next(b for b in app.button if b.label == "Run simulation").click().run()
    assert not app.exception
    assert not (project / "FSM pyBadlands").exists()
    assert any("Approve" in item.value for item in app.error)
    assert not any(field.label == "Badlands Python interpreter" for field in app.text_input)


def test_one_click_prepares_simulates_and_exports(dashboard_workspace, stratal_snapshot, monkeypatch):
    import run_badlands_pipeline as pipeline

    project = dashboard_workspace("Siliciclastics", "siliciclastics")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard" / "streamlit_app.py"), default_timeout=60).run()
    monkeypatch.setattr(pipeline, "ensure_managed_runtime", lambda **k: {"backend": "python", "python": "managed"})

    def simulate(run, *args, **kwargs):
        output = run / "output" / "h5"
        output.mkdir(parents=True)
        shutil.copyfile(stratal_snapshot, output / "sed.time2.hdf5")
        return 0

    monkeypatch.setattr(pipeline, "run_model", simulate)

    def start(command, **kwargs):
        run = Path(command[command.index("--run-dir") + 1])
        assert "--allow-setup" in command
        assert pipeline.run_pipeline(run, allow_setup=True) == 0

    monkeypatch.setattr("badlands_tab.subprocess.Popen", start)
    app.checkbox(key="badlands::Smoke_siliciclastics::consent").check()
    app.number_input(key="badlands::Smoke_siliciclastics::datum").set_value(1000.0)
    next(b for b in app.button if b.label == "Run simulation").click().run()
    assert not app.exception
    run = next((project / "FSM pyBadlands" / "runs").iterdir())
    assert (run / "grdecl" / "badlands_fsm.grdecl").exists()
    manifest = json.loads((run / "grdecl" / "badlands_fsm.badlands.json").read_text())
    assert manifest["datum_elevation_m"] == 1000


def test_retry_after_windows_setup_preserves_inputs(dashboard_workspace, monkeypatch):
    from badlands_fsm import prepare_run
    from run_badlands_fsm import read_status, write_status

    project = dashboard_workspace("Siliciclastics", "siliciclastics")
    run = project / "FSM pyBadlands" / "runs" / "saved_run"
    prepare_run(run, {"nx": 7, "ny": 7})
    saved = (run / "settings.json").read_bytes()
    (run / "export_settings.json").write_text('{"filename":"saved.grdecl"}')
    (run / "execution_settings.json").write_text('{"allow_setup":true,"external":null}')
    write_status(run, status="failed", needs_windows_support=True)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard" / "streamlit_app.py"), default_timeout=60).run()
    requests = []
    monkeypatch.setattr("badlands_tab.request_windows_support", lambda: requests.append("UAC"))
    next(b for b in app.button if b.label == "Enable Windows simulation support").click().run()
    assert requests == ["UAC"]

    def start(command, **kwargs):
        assert Path(command[command.index("--run-dir") + 1]) == run
        assert "--allow-setup" in command
        write_status(run, status="completed", stage="GRDECL ready")

    monkeypatch.setattr("badlands_tab.subprocess.Popen", start)
    next(b for b in app.button if b.label == "Retry simulation").click().run()
    assert not app.exception
    assert read_status(run)["status"] == "completed"
    assert (run / "settings.json").read_bytes() == saved


def test_prepare_export_and_handoff(dashboard_workspace, tmp_path):
    project = dashboard_workspace("Siliciclastics", "siliciclastics")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard" / "streamlit_app.py"), default_timeout=60).run()
    next(button for button in app.button if button.label == "Prepare run").click().run()
    assert not app.exception
    run = next((project / "FSM pyBadlands" / "runs").iterdir())
    assert (run / "model.xml").exists()
    snapshot = tmp_path / "sed.time1.hdf5"
    with h5py.File(snapshot, "w") as h:
        xx, yy = np.meshgrid(np.arange(3) * 100.0, np.arange(3) * 100.0)
        h["coords"] = np.column_stack((xx.ravel(), yy.ravel()))
        h["layDepth"] = np.tile([-10.0, 0.0], (9, 1))
        h["layThick"] = np.tile([10.0, 0.0], (9, 1))
        h["layElev"] = np.tile([-5.0, 0.0], (9, 1))
    key = "badlands::Smoke_siliciclastics::external"
    app.text_input(key=key).set_value(str(snapshot)).run()
    next(button for button in app.button if button.label == "Export GRDECL").click().run()
    assert not app.exception
    assert (run / "grdecl" / "badlands_fsm.grdecl").exists()
    next(button for button in app.button if button.label == "Add to source GRDECLs").click().run()
    assert not app.exception
    assert (project / "original_grdecl" / "badlands_fsm.grdecl").exists()
    assert (project / "original_grdecl" / "mini.grdecl").exists()
    app.checkbox(key="badlands::Smoke_siliciclastics::preview").check().run()
    assert not app.exception

def test_builder_and_calibration_workflow(dashboard_workspace, stratal_snapshot):
    project = dashboard_workspace("Siliciclastics", "siliciclastics")
    key = "badlands::Smoke_siliciclastics::"
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard/streamlit_app.py"),
                            default_timeout=60).run()
    assert app.checkbox(key=key+"track").value is True
    app.selectbox(key=key+"ref").select("User-defined table").run()
    next(b for b in app.button if b.label == "Prepare run").click().run()
    assert not app.exception
    run = next((project / "FSM pyBadlands" / "runs").iterdir())
    assert len(json.loads((run/"settings.json").read_text())["model_builder"]["classes"]) == 2
    app.text_input(key=key+"external").set_value(str(stratal_snapshot)).run()
    app.checkbox(key=key+"compare").check().run()
    compare = key+str(stratal_snapshot)
    app.file_uploader(key=compare+"isopach").upload("survey.csv",b"x,y,thickness\n50,75,30\n250,250,10").run()
    las = b"""~Version
VERS. 2.0 :
WRAP. NO :
~Well
NULL. -999.25 :
~Curve
DEPT.M : Vertical depth
PHI.V/V : Porosity
~Ascii
5 0.30
15 0.20
"""
    app.file_uploader(key=compare+"log").upload("well.las",las).run()
    assert not app.exception
    assert not app.error
    assert any("1 of 2 observations" in c.value for c in app.caption)
    assert any("2 of 2 observations" in c.value for c in app.caption)
    assert [float(m.value) for m in app.metric if m.label == "RMSE"] == [0,0]

def test_age_framework_through_dashboard(dashboard_workspace,stratal_snapshot):
    project=dashboard_workspace("Siliciclastics","siliciclastics")
    key="badlands::Smoke_siliciclastics::"
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"dashboard/streamlit_app.py"),default_timeout=60).run()
    app.number_input(key=key+"start").set_value(0.1).run()
    app.file_uploader(key=key+"markerfile").upload("ages.csv",b"marker,age_Ma\nM,0.0975").run()
    app.checkbox(key=key+"align").check().run()
    app.checkbox(key=key+"usewaves").check().run()
    app.radio(key=key+"waveeventsunits").set_value("Geological age (Ma)").run()
    assert not app.exception and not app.error
    next(b for b in app.button if b.label=="Prepare run").click().run()
    run=next((project/"FSM pyBadlands"/"runs").iterdir())
    assert json.loads((run/"settings.json").read_text())["layer_interval_years"]==2500
    source=run/"output"/"h5"/"sed.time1.hdf5"
    source.parent.mkdir(parents=True)
    shutil.copyfile(stratal_snapshot,source)
    app.run()
    app.checkbox(key=key+"compare").check().run()
    mk=key+str(source)+"markers"
    app.checkbox(key=mk+"enable").check().run()
    app.file_uploader(key=mk+"csv").upload("picks.csv",b"well,marker,x_m,y_m,depth_m\nA,M,100,100,9").run()
    assert not app.exception and not app.error
    assert any("1 of 1 picks matched" in c.value and "1.00 m" in c.value for c in app.caption)


def test_sensitivity_workspace_runs_and_displays_risk(dashboard_workspace, monkeypatch):
    from badlands_fsm import prepare_run
    from run_badlands_fsm import write_status

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "dashboard"))
    project = dashboard_workspace("Siliciclastics", "siliciclastics")
    baseline = project / "FSM pyBadlands" / "runs" / "prepared"
    prepare_run(baseline, {"nx": 7, "ny": 7})
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard" / "streamlit_app.py"), default_timeout=60).run()
    monkeypatch.setattr("badlands_study_panel.existing_solver", lambda: {"backend":"python", "python":"test"})

    def finish(study, root):
        for case in json.loads((study/"design.json").read_text())["cases"]:
            folder=study/case["case"]/"attempt_test"
            folder.mkdir(parents=True)
            shutil.copyfile(study/"baseline/model.xml",folder/"model.xml")
            response=10*case["rain"]
            np.savez(folder/"thickness_map.npz",x=[0,1],y=[0,1],thickness=np.full((2,2),response))
            (folder.parent/"result.json").write_text(json.dumps({"thickness_m":response,"folder":folder.name}))
        write_status(study,status="completed")

    monkeypatch.setattr("badlands_study_panel.launch",finish)
    assert "Uncertainty and risk analysis" in [t.label for t in app.tabs]
    app.run()
    assert not app.exception
    next(r for r in app.radio if r.label=="Study design").set_value("Latin hypercube").run()
    next(i for i in app.number_input if i.label=="Total models to run").set_value(10).run()
    assert any(e.label=="Preview 10 simulations" for e in app.expander)
    next(b for b in app.button if b.label=="Run sensitivity study").click().run()
    plan_path, = project.rglob("design.json")
    assert len(json.loads(plan_path.read_text())["cases"]) == 10
    assert not app.exception
    assert any(m.label=="Estimated risk" for m in app.metric)
    next(c for c in app.checkbox if c.label=="Show spatial probability").check().run()
    next(c for c in app.checkbox if c.label=="Explore input settings").check().run()
    assert not app.exception
    assert any(m.label=="Response surface estimate" for m in app.metric)

def test_prepare_episodic_mixture_from_dashboard(dashboard_workspace):
    project = dashboard_workspace("Siliciclastics", "siliciclastics")
    key = "badlands::Smoke_siliciclastics::"
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard/streamlit_app.py"), default_timeout=60).run()
    app.radio(key=key+"riverpreset").set_value("River mixtures").run()
    app.radio(key=key+"transport_timing").set_value("Background flow and flood episodes").run()
    app.toggle(key=key+"floodplain").set_value(True).run()
    next(b for b in app.button if b.label == "Prepare run").click().run()
    assert not app.exception
    run = next((project / "FSM pyBadlands/runs").iterdir())
    assert (run/"river_supply_budget.csv").is_file()
    assert json.loads((run/"settings.json").read_text())["model_builder"]["transport_regime"]["event_fraction"] == .2
    assert any("river supply by sequence" in b.label for b in app.get("download_button"))

def test_plan_histories_script_and_uncertainty(dashboard_workspace):
    project=dashboard_workspace("Siliciclastics","siliciclastics")
    key="badlands::Smoke_siliciclastics::"
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"dashboard/streamlit_app.py"),default_timeout=60).run()
    app.multiselect(key=key+"historyfields").set_value(["BDLQMAX"]).run()
    app.toggle(key=key+"scriptuse").set_value(True).run()
    app.selectbox(key=key+"scriptexample").select("Peak-to-mean river flow").run()
    app.toggle(key=key+"uncertainenabled").set_value(True).run()
    app.multiselect(key=key+"uncertainchosen").set_value(["rain"]).run()
    app.slider(key=key+"uncertainrain").set_range(50,150).run()
    next(b for b in app.button if b.label=="Prepare run").click().run()
    assert not app.exception
    p=next((project/"FSM pyBadlands/runs").iterdir())
    metadata=json.loads((p/"settings.json").read_text())["model_builder"]
    assert metadata["history_fields"]==["BDLQMAX"]
    assert metadata["uncertainty_ranges_pct"]=={"rain":[50,150]}
    assert json.loads((p/"export_settings.json").read_text())["calculation_script"]=="FLOWPEAK = BDLQMAX / BDLQW"
    assert app.multiselect(key=key+"study::"+str(p.resolve())+"factors").value==["rain"]
    assert any(b.label=="Run this prepared model" for b in app.button)
