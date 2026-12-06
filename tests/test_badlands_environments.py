import json
from pathlib import Path

import h5py
import numpy as np
from badlands_class_transport import scale_transport
from badlands_environments import environments, expression
from badlands_fsm import export_grdecl, install_export
from badlands_results import read_result
from build_best_fit_grdecl_to_pointset import write_pointset
from streamlit.testing.v1 import AppTest


def tracked_snapshot(path):
    with h5py.File(path, "r+") as h:
        group = h.create_group("classDeposits")
        group.attrs["classes"] = json.dumps([{"name": "Sand"}, {"name": "Mud"}])
        group.attrs["layer_years"] = 5000.0
        amount = np.array(h["layThick"])
        share = np.linspace(0, 1, len(amount))[:, None]
        group["0"] = amount * share
        group["1"] = amount * (1 - share)
        # One unsupported pillar makes only its adjacent cell unknown.
        group["0"][0, 0] = group["1"][0, 0] = 0


def test_composition_and_environment_handoff(stratal_snapshot, tmp_path, monkeypatch):
    tracked_snapshot(stratal_snapshot)
    raw = tmp_path / "raw.grdecl"
    summary = export_grdecl(stratal_snapshot, raw)
    assert summary["sediment_properties"] == {"BDLP1": "Sand", "BDLP2": "Mud"}
    _, active, props, _ = read_result(raw)
    valid = props["BDLP1"] >= 0
    assert valid.sum() == active.sum() - 1
    np.testing.assert_allclose(props["BDLP1"][valid] + props["BDLP2"][valid], 100)
    assert props["BDLP1"][0, 0, 0] == 25 and props["BDLCOV"][1, 0, 0] == 75
    np.testing.assert_allclose(props["BDLRATE"], props["BDLTHICK"] * 200)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "dashboard"))

    def open_grid(grid):
        script = f"from pathlib import Path\nfrom badlands_result_panel import result_workbench\nresult_workbench(Path({str(grid)!r}),Path({str(tmp_path)!r}),'qa')"
        return AppTest.from_string(script, default_timeout=30).run()

    app = open_grid(raw)
    next(t for t in app.toggle if t.label == "Define discrete facies").set_value(
        True
    ).run()
    next(t for t in app.radio if t.label == "Classification method").set_value(
        "Environment calculator"
    ).run()
    next(t for t in app.number_input if t.label == "Calculated properties").set_value(
        1
    ).run()
    next(t for t in app.text_input if t.label == "Formula").set_value(
        "BDLP1 + BDLP2"
    ).run()
    next(t for t in app.number_input if t.label == "Environment rules").set_value(
        3
    ).run()
    assert not app.exception
    next(t for t in app.button if t.label == "Save prepared grid").click().run()
    assert not app.exception
    result = tmp_path / "raw_prepared.grdecl"
    _, _, classified, meta = read_result(result)
    assert (
        meta["environment_calculator"]["rules"][0]["conditions"][-1]["field"] == "BDLP1"
    )
    np.testing.assert_allclose(classified["CALC1"][valid], 100)
    assert (
        classified["Facies"] == meta["facies_codes"]["Sand-rich shallow marine"]
    ).sum() == 2
    reopened = open_grid(result)
    next(t for t in reopened.toggle if t.label == "Define discrete facies").set_value(
        True
    ).run()
    assert not reopened.exception
    assert (
        next(t for t in reopened.number_input if t.label == "Environment rules").value
        == 3
    )
    installed = install_export(result, tmp_path / "source")
    assert (
        write_pointset(installed, tmp_path / "fdm", "Facies", None, None, None)[
            "written"
        ]
        == 8
    )


def test_priority_any_missing_and_division():
    fields = {
        "A": np.array([np.nan, 1.0, 2.0, 4.0]),
        "B": np.array([1.0, 0.0, 1.0, 1.0]),
    }
    calculated = expression("A / B", fields, (4,))
    assert np.isnan(calculated[:2]).all()
    rules = [
        dict(
            name="First",
            code=1,
            color="#777777",
            match="Any",
            conditions=[
                dict(field="A", operator="above", value=3),
                dict(field="B", operator="below", value=1),
            ],
        ),
        dict(
            name="Second",
            code=2,
            color="#aaaaaa",
            match="All",
            conditions=[dict(field="A", operator="at least", value=2)],
        ),
    ]
    result, _ = environments(
        fields, np.ones(4, bool), rules, dict(name="Other", code=3, color="#333333")
    )
    np.testing.assert_array_equal(result, [3, 1, 2, 1])


def test_class_diffusion_across_shoreline():
    # Two equal-area transfers cross the shoreline in opposite directions.
    def native(elevation, amount):
        erosion = -amount
        deposition = amount[::-1].copy()
        return (erosion + deposition).sum(axis=1), erosion, deposition

    move = scale_transport(
        native, np.array([1.0, 0.5]), np.array([0.25, 1.0]), lambda: 0
    )
    total, ero, dep = move(np.array([1.0, -1.0]), np.array([[2.0, 2.0], [4.0, 4.0]]))
    np.testing.assert_allclose(-ero, [[2, 1], [1, 4]])
    np.testing.assert_allclose((ero + dep).sum(axis=0), 0)
    np.testing.assert_allclose(total, [2, -2])

def test_calculation_script_export_and_missing_data(stratal_snapshot, tmp_path):
    import pytest
    from badlands_environments import MISSING
    tracked_snapshot(stratal_snapshot)
    target=tmp_path/"scripted.grdecl"
    manifest=export_grdecl(stratal_snapshot,target,calculation_script="FRAC = BDLP1 / 100\nNET = BDLTHICK * FRAC")
    assert manifest["calculated_properties"]==["FRAC","NET"]
    _,active,props,_=read_result(target)
    ok=active & (props["BDLP1"]>=0)
    np.testing.assert_allclose(props["NET"][ok],(props["BDLTHICK"]*props["BDLP1"]/100)[ok])
    np.testing.assert_allclose(props["NET"][~ok],MISSING)
    assert np.isclose(manifest["calculated_volume_weighted_means"]["NET"],
                      np.average(props["NET"][ok],weights=props["BDLTHICK"][ok]))
    with pytest.raises(ValueError,match="line 1"):
        export_grdecl(stratal_snapshot,tmp_path/"bad.grdecl",calculation_script="X = NONEXIST")
    assert not (tmp_path/"bad.grdecl").exists()
