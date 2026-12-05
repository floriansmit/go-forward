import json

import numpy as np
import pytest
from badlands_fsm import export_grdecl, install_export
from badlands_results import (
    classify,
    read_result,
    save_result,
    section_figure,
    seismic_fit,
)
from build_best_fit_grdecl_to_pointset import write_pointset
from depth_preprocessing import grid_from_nodes


def surfaces(nodes):
    x, y = nodes[0, ..., 0], nodes[0, ..., 1]
    return [
        dict(x=x, y=y, z=z, shape=x.shape, path="seismic")
        for z in [1000 + x * 0.1, 1060 + x * 0.1]
    ]


def test_seismic_facies_to_fdm(tmp_path, stratal_snapshot):
    raw = tmp_path / "raw.grdecl"
    export_grdecl(stratal_snapshot, raw)
    nodes, active, props, manifest = read_result(raw)
    top, base = surfaces(nodes)
    fitted, mask, thick, summary = seismic_fit(nodes, active, top, base)
    np.testing.assert_allclose(fitted[1, ..., 2], top["z"] + 20)
    np.testing.assert_allclose(fitted[-1, ..., 2], base["z"])
    np.testing.assert_allclose(thick, 2 * props["BDLTHICK"])
    assert summary["median_factor"] == 2
    rows = [
        dict(From=None, Code=10, Name="Muddy", Colour="#555555"),
        dict(From=0.3, Code=11, Name="Sandy", Colour="#dddd66"),
    ]
    props["Facies"], defs = classify(props["PORO"], mask, rows)
    props["FITTHICK"] = thick
    np.testing.assert_array_equal(props["Facies"][:, 0, 0], [11, 10])
    grid = grid_from_nodes(fitted, mask)
    for direction in ["East–west", "North–south"]:
        fig = section_figure(grid, props["Facies"], direction, 0, defs)
        assert [trace.name for trace in fig.data] == ["Muddy", "Sandy"]
    target = tmp_path / "fitted.grdecl"
    save_result(
        target,
        fitted,
        mask,
        props,
        dict(
            manifest, facies_definitions=defs, facies_codes={"Muddy": 10, "Sandy": 11}
        ),
    )
    dest = tmp_path / "project"
    install_export(raw, dest)
    installed = install_export(target, dest)
    config = json.loads((dest / "facies_config.json").read_text())
    assert config["facies_names"]["11"] == "Sandy" and "1" in config["facies_names"]
    stats = write_pointset(installed, tmp_path / "points", "Facies", None, None, {11})
    assert stats["written"] == 4
    np.testing.assert_allclose(read_result(installed)[0], fitted)
    with pytest.raises(FileExistsError):
        save_result(target, nodes, mask, props, manifest)
    with pytest.raises(ValueError, match="deeper"):
        seismic_fit(nodes, active, base, top)
    nodes[:, 0, 0, 2] = 0
    _, retained, _, info = seismic_fit(nodes, active, top, base)
    assert not retained[:, 0, 0].any() and info["excluded_cells"] == 2


def test_result_controls(tmp_path, stratal_snapshot, monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "dashboard"))
    raw = tmp_path / "model.grdecl"
    export_grdecl(stratal_snapshot, raw)
    script = f"from pathlib import Path\nfrom badlands_result_panel import result_workbench\nresult_workbench(Path({str(raw)!r}),Path({str(tmp_path)!r}),'test')"
    app = AppTest.from_string(script, default_timeout=30).run()
    assert not app.exception
    next(t for t in app.toggle if t.label.startswith("Stretch or squeeze")).set_value(
        True
    ).run()
    for upload, z in zip(app.file_uploader, [1000, 1060], strict=True):
        points = "".join(f"{x} {y} {z}\n" for x in [0, 200] for y in [0, 200])
        upload.upload("surface.xyz", points.encode())
    app.run()
    assert not app.exception and app.metric[0].value == "2.00×"
    next(t for t in app.toggle if t.label == "Define discrete facies").set_value(
        True
    ).run()
    for view in ["Fence diagram", "3D model", "2D section"]:
        next(r for r in app.radio if r.label == "View").set_value(view).run()
        assert not app.exception and len(app.get("plotly_chart")) == 1
    next(b for b in app.button if b.label == "Save prepared grid").click().run()
    assert not app.exception and (tmp_path / "model_prepared.grdecl").exists()
