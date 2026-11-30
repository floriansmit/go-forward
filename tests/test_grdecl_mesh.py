"""Geometry and interaction regressions for unsampled cell displays."""

import json
import shutil
import sys
from pathlib import Path

import numpy as np
from conftest import generate_mini_grdecl_text
from grdecl_mesh import load_grid, load_property, mesh_figure, surface_mesh
from streamlit.testing.v1 import AppTest


def test_all_89_layers_without_mapaxes(tmp_path):
    path = tmp_path / "full.grdecl"
    source = generate_mini_grdecl_text(nx=29, ny=64, nz=89)
    start = source.index("MAPAXES")
    end = source.index("/", start) + 1
    path.write_text(source[:start] + source[end:], encoding="utf-8")
    grid = load_grid(path)
    values = load_property(path, "FACIES", grid.shape)
    quads, ids, count = surface_mesh(grid, values)
    assert count == 165184
    assert len(quads) == 2 * (29 * 64 + 29 * 89 + 64 * 89)
    assert ids.min() == 0 and ids.max() == 165183
    assert grid.shape == (89, 64, 29)


def test_full_grid_culls_shared_faces_and_keeps_properties(mini_grdecl_path):
    grid = load_grid(mini_grdecl_path)
    values = load_property(mini_grdecl_path, "FACIES", grid.shape)
    quads, ids, count = surface_mesh(grid, values)
    assert grid.shape == (2, 3, 3)
    assert count == 18
    assert len(quads) == 2 * (3 * 3 + 2 * 3 + 2 * 3) == 42
    np.testing.assert_array_equal(np.unique(ids), np.arange(18))
    fig, _, _ = mesh_figure(grid, values, palette={1: "#ffff00", 2: "#00ffff"})
    assert len(fig.data[0].i) == 84
    assert fig.data[0].type == "mesh3d"
    assert fig.layout.dragmode == "orbit"
    assert fig.data[0].customdata.shape == (168, 5)


def test_selection_exposes_internal_faces_and_inactive_cells(mini_grdecl_path):
    grid = load_grid(mini_grdecl_path)
    values = np.ones(grid.shape)
    mask = np.zeros(grid.shape, dtype=bool)
    mask[0, 1, 1] = True
    assert len(surface_mesh(grid, values, mask)[0]) == 6
    grid.active[0, 1, 1] = False
    assert surface_mesh(grid, values, mask)[2] == 0
    assert (
        len(surface_mesh(grid, values)[0]) == 46
    )  # surface cavity adds 5, removes 1 outer face
    assert len(surface_mesh(grid, values, top_only=True)[0]) == 9


def test_fault_faces_not_culled(mini_grdecl_path):
    grid = load_grid(mini_grdecl_path)
    before = len(surface_mesh(grid, np.ones(grid.shape))[0])
    grid.corners[:, :, 1:, :, 2] += 10
    after = len(surface_mesh(grid, np.ones(grid.shape))[0])
    assert after == before + 2 * 2 * 3


def test_inclined_pillars_and_mapaxes(tmp_path):
    p = tmp_path / "inclined.grdecl"
    p.write_text(
        "SPECGRID\n1 1 1 1 F /\nMAPAXES\n100 201 100 200 101 200 /\nCOORD\n"
        "0 0 0 10 0 100  1 0 0 11 0 100  0 1 0 10 1 100  1 1 0 11 1 100 /\n"
        "ZCORN\n4*25 4*75 /\nFACIES\n1 /\n"
    )
    grid = load_grid(p)
    np.testing.assert_allclose(grid.corners[0, 0, 0, 0], [102.5, 200, 25])
    np.testing.assert_allclose(grid.corners[0, 0, 0, 4], [107.5, 200, 75])


def test_continuous_values_constant_per_triangle_and_camera(mini_grdecl_path):
    grid = load_grid(mini_grdecl_path)
    values = load_property(mini_grdecl_path, "PORO", grid.shape)
    fig, _, _ = mesh_figure(
        grid, values, limits=(0, 0.4), exaggeration=20, revision="same-grid"
    )
    mesh = fig.data[0]
    assert mesh.intensitymode == "cell"
    assert mesh.cmin == 0 and mesh.cmax == 0.4
    assert len(mesh.intensity) == len(mesh.i)
    assert fig.layout.scene.uirevision == "same-grid"
    fig, _, _ = mesh_figure(grid, values, top_only=True)
    assert fig.layout.scene.camera.projection.type == "orthographic"


def test_section_camera_perpendicular_to_rotated_grid(mini_grdecl_path):
    grid = load_grid(mini_grdecl_path)
    angle = np.radians(32)
    rotation = np.array(
        [[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]]
    )
    grid.corners[..., :2] = grid.corners[..., :2] @ rotation.T
    centres = grid.corners.mean(axis=-2)
    for axis in ("I", "J"):
        fig, _, _ = mesh_figure(grid, np.ones(grid.shape), section_axis=axis)
        eye = fig.layout.scene.camera.eye
        normal = np.array([eye.x, eye.y])
        tangent = (
            (centres[:, -1] - centres[:, 0]).mean(axis=(0, 1))
            if axis == "I"
            else (centres[:, :, -1] - centres[:, :, 0]).mean(axis=(0, 1))
        )
        assert abs(np.dot(normal, tangent[:2])) < 1e-8
        assert eye.z == 0
        assert fig.layout.scene.camera.projection.type == "perspective"


def test_dashboard_cells_default_and_controls(tmp_path, mini_grdecl_path, monkeypatch):
    # AppTest creates a fresh component registry per simulated runtime; Python
    # imports from preceding AppTests can still reference the previous registry.
    monkeypatch.delitem(sys.modules, "grid_plot", raising=False)
    data = tmp_path / "data"
    source = data / "Viewer_crystalline" / "original_grdecl"
    source.mkdir(parents=True)
    shutil.copyfile(mini_grdecl_path, source / "mini.grdecl")
    (source.parent / "project_config.json").write_text(
        json.dumps({"workflow_profile": "Crystalline rocks"})
    )
    monkeypatch.setenv("GO_FORWARD_DATA_ROOT", str(data))
    monkeypatch.setenv("GO_FORWARD_RUNTIME_HOME", str(tmp_path / "runtime"))
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "dashboard/streamlit_app.py"),
        default_timeout=60,
    ).run()
    assert not app.exception
    assert not any("experimental" in c.label for c in app.checkbox)
    view = next(r for r in app.radio if r.label == "View")
    view.set_value("3D viewer").run()
    assert not app.exception
    mode = next(s for s in app.selectbox if s.label == "Grid display")
    mode.set_value("Cutaway").run()
    assert not app.exception
    assert not app.error
    assert any("selected active cells" in c.value for c in app.caption)
    next(r for r in app.radio if r.label == "View").set_value("Cross-plot").run()
    assert not app.exception
    assert any(s.label == "X property" for s in app.selectbox)
    assert any("available active cells" in c.value for c in app.caption)
    next(r for r in app.radio if r.label == "View").set_value("3D viewer").run()
    app.multiselect(
        key=next(s.key for s in app.multiselect if s.label == "Visible facies")
    ).set_value([]).run()
    assert not app.exception
    assert any("No active cells" in item.value for item in app.info)
