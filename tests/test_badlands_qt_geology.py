"""Run preparation through the native geological editors."""

import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets as W


def test_geological_variant_retains_interval_forcing(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "standalone"))
    from badlands_native_setup import ModelEditor
    from badlands_run_geology import RunGeology
    from badlands_supply import SECONDS_PER_YEAR

    app = W.QApplication.instance() or W.QApplication([])
    editor = ModelEditor()
    geology = editor.geology
    for key, value in dict(nx=5, ny=5, origin_x=5000, origin_y=2500).items():
        editor.fields[key].setValue(value)
    x, y = geology.axes()
    xx, yy = np.meshgrid(x[::2], y[::2])
    old = editor.age.value()
    geology.markers.add(["MFS", old - 2])
    geology.picks.add(["A-1", "MFS", x[2], y[2], 780])
    for years, depth in [(2, 20), (5, 12)]:
        path = tmp_path / f"subsidence_{years}.xyz"
        np.savetxt(path, np.c_[xx.ravel(), yy.ravel(), np.full(xx.size, depth)])
        geology.maps.add([old - years, str(path)])
    geology.bath.setText(str(path))
    geology.depths.add(["MFS", str(path)])
    for start, end, water, sand in [(0, 2, 100, 75), (2, 5, 50, 20)]:
        geology.supply.add(
            ["A", old - start, old - end, x[2], y[2], water, 0.5, sand, 100 - sand]
        )
    base = editor.save(tmp_path)
    assert np.allclose(np.loadtxt(base / "dem.csv")[:, 2], -12)
    assert np.allclose(np.loadtxt(base / "displacement_1.csv"), -20)
    assert np.allclose(np.loadtxt(base / "displacement_2.csv"), 8)
    xml = ET.parse(base / "model.xml")
    rivers = xml.findall("rivers/river")
    for group, water, load in [(rivers[:2], 100, 0.375), (rivers[2:], 50, 0.1)]:
        assert sum(float(r.findtext("rQw")) for r in group) == pytest.approx(
            water * SECONDS_PER_YEAR
        )
        assert float(group[0].findtext("rQs")) == pytest.approx(load)
    # A study may scale compiled forcing after the recipe was archived.
    np.savetxt(base / "displacement_1.csv", np.full(25, -40))
    variant = RunGeology(base)
    assert variant.geology.picks.rows()[0][:2] == ["A-1", "MFS"]
    mapped = np.loadtxt(variant.geology.maps.rows()[0][1])
    assert np.allclose(mapped[:, 2], 40)
    variant.geology.maps.table.setItem(1, 1, W.QTableWidgetItem(str(path)))
    saved = variant.save(tmp_path)
    assert np.allclose(np.loadtxt(saved / "displacement_2.csv"), 28)
    assert np.allclose(np.loadtxt(base / "displacement_2.csv"), 8)
    assert (saved / "geology/recipe.json").exists()
    editor.close()
    variant.close()


@pytest.mark.parametrize("shape", ["Uniform line", "Triangular wedge", "Gaussian"])
def test_line_profile_is_symmetric_and_conservative(shape):
    from badlands_supply import inlet_footprint

    axis = np.arange(11) * 1000.0
    spec = dict(shape=shape, width_m=5000, bearing_deg=90, sigma_pct=20)
    pts = np.array(inlet_footprint(axis, axis, 5000, 5000, spec))
    weights = pts[:, 2]
    assert len(weights) == 5
    assert weights.sum() == pytest.approx(1)
    assert np.allclose(weights, weights[::-1])
    if shape == "Uniform line":
        assert np.allclose(weights, 0.2)
    else:
        assert weights[2] > weights[1] > weights[0]
    diagonal = np.array(
        inlet_footprint(axis, axis, 5000, 5000, dict(spec, bearing_deg=45))
    )
    assert np.allclose(diagonal[:, 0], diagonal[:, 1])
    assert diagonal[:, 2].sum() == pytest.approx(1)
    with pytest.raises(ValueError, match="outside"):
        inlet_footprint(axis, axis, 0, 5000, spec)


def test_profile_survives_run_copy_and_recompiles(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "standalone"))
    from badlands_native_setup import ModelEditor
    from badlands_run_geology import RunGeology
    from badlands_supply import SECONDS_PER_YEAR

    app = W.QApplication.instance() or W.QApplication([])
    editor = ModelEditor()
    g = editor.geology
    g.supply.add(
        ["A", editor.age.value(), editor.age.value() - 1, 4000, 4000, 12, 0.4, 25, 75]
    )
    g.profile_shape.setCurrentText("Gaussian")
    g.width.setValue(2500)
    base = editor.save(tmp_path)
    reopened = RunGeology(base)
    assert reopened.geology.profile(0)["shape"] == "Gaussian"
    reopened.geology.profile_shape.setCurrentText("Uniform line")
    variant = reopened.save(tmp_path)
    for folder in (base, variant):
        rivers = ET.parse(folder / "model.xml").findall("rivers/river")
        assert len(rivers) == 10
        assert sum(float(r.findtext("rQw")) for r in rivers) == pytest.approx(
            12 * SECONDS_PER_YEAR
        )
        assert sum(
            float(r.findtext("rQs")) for r in rivers if r.findtext("rck") == "0"
        ) == pytest.approx(0.1)
    assert np.allclose(
        [float(r.findtext("rQs")) for r in rivers if r.findtext("rck") == "0"], 0.02
    )
    editor.close()
    reopened.close()
