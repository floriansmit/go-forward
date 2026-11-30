"""Regression tests for geomechanics, crop, demo, Petrel-uber and best-fit quick wins."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

from scripts import assign_geomechanical_properties as geomech
from scripts import crop_grdecl
from scripts.build_best_fit_grdecl_to_pointset import (
    is_discrete_novalue,
    reduced_indices,
    write_pointset,
)
from scripts.create_demo_grdecl_projects import write_model
from scripts.grdecl_utils import grdecl_cell_centers, tokenize_grdecl
from scripts.write_petrel_standard_uber_grdecls import (
    filtered_interpolate,
    region_numbers,
    resolve_petrel_columns,
    write_petrel_standard_grdecls,
)

N_CELLS = 18  # mini grid is 3 x 3 x 2


def append_block(path: Path, keyword: str, values: list[str]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"\n{keyword}\n {' '.join(values)} /\n")


def read_property(path: Path, keyword: str) -> list[float]:
    return [float(value) for value in tokenize_grdecl(path, {keyword})[keyword]]


# --------------------------------------------------------------------------
# assign_geomechanical_properties.py
# --------------------------------------------------------------------------


def run_geomech(monkeypatch, grdecl: Path, config: Path, out_dir: Path, *extra: str) -> Path:
    argv = [
        "assign_geomechanical_properties.py", "--input-grdecl", str(grdecl), "--output-dir", str(out_dir),
        "--facies-property", "FACIES", "--config", str(config), *extra,
    ]
    monkeypatch.setattr(sys, "argv", argv)
    geomech.main()
    return out_dir / f"{grdecl.stem}_with_geomechanical_properties.grdecl"


def test_valid_uses_isfinite():
    assert geomech.valid(0.2)
    assert not geomech.valid(float("inf"))
    assert not geomech.valid(float("-inf"))
    assert not geomech.valid(float("nan"))
    assert not geomech.valid(-77777.0)


def test_array_unit_detection_is_array_level():
    # One cell above 1.0 makes the whole array percent, including 0.8 vol %.
    assert geomech.array_is_percent([0.8, 25.0], "auto") is True
    assert geomech.array_is_percent([0.12, 0.25], "auto") is False
    # Sentinels and non-finite values never drive detection.
    assert geomech.array_is_percent([-77777.0, -999.0, float("inf"), float("nan"), 0.3], "auto") is False
    assert geomech.array_is_percent([], "auto") is False
    # Explicit units override detection (<= 1 vol % arrays need "percent").
    assert geomech.array_is_percent([0.5, 0.8], "percent") is True
    assert geomech.array_is_percent([30.0], "fraction") is False
    with pytest.raises(ValueError):
        geomech.array_is_percent([0.1], "permille")


def test_fraction_porosity_output_unchanged(monkeypatch, tmp_path, mini_grdecl_path, mini_geomechanics_config_path):
    output = run_geomech(monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "out", "--porosity-property", "PORO")
    assert read_property(output, "DFNPOROSITY") == pytest.approx([0.25] * 9 + [0.12] * 9)


def test_percent_array_with_sub_one_cell(monkeypatch, tmp_path, mini_grdecl_path, mini_geomechanics_config_path):
    # Previously the 0.8 vol % cell was mistaken for a fraction of 0.8.
    append_block(mini_grdecl_path, "PORPCT", ["0.8"] + ["25.0"] * (N_CELLS - 1))
    output = run_geomech(monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "out", "--porosity-property", "PORPCT")
    porosity = read_property(output, "DFNPOROSITY")
    assert porosity[0] == pytest.approx(0.008)
    assert porosity[1:] == pytest.approx([0.25] * (N_CELLS - 1))


def test_explicit_percent_unit_for_low_porosity_array(monkeypatch, tmp_path, mini_grdecl_path, mini_geomechanics_config_path):
    append_block(mini_grdecl_path, "PORLOW", ["0.5"] * 9 + ["0.8"] * 9)
    auto = run_geomech(monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "auto", "--porosity-property", "PORLOW")
    assert read_property(auto, "DFNPOROSITY") == pytest.approx([0.5] * 9 + [0.8] * 9)
    explicit = run_geomech(
        monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "pct",
        "--porosity-property", "PORLOW", "--porosity-unit", "percent",
    )
    assert read_property(explicit, "DFNPOROSITY") == pytest.approx([0.005] * 9 + [0.008] * 9)


def test_cement_unit_flag_changes_stiffness(monkeypatch, tmp_path, mini_grdecl_path, mini_geomechanics_config_path):
    append_block(mini_grdecl_path, "CEMLOW", ["0.5"] * N_CELLS)
    as_fraction = run_geomech(
        monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "frac",
        "--porosity-property", "PORO", "--cement-property", "CEMLOW",
    )
    as_percent = run_geomech(
        monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "pct",
        "--porosity-property", "PORO", "--cement-property", "CEMLOW", "--cement-unit", "percent",
    )
    young_fraction = read_property(as_fraction, "YOUNGSMODULUS_PA")
    young_percent = read_property(as_percent, "YOUNGSMODULUS_PA")
    # Sandstone facies (1): cement factor 1 + 2.0 * 0.5 vs 1 + 2.0 * 0.005.
    assert young_fraction[0] / young_percent[0] == pytest.approx(2.0 / 1.01)


def test_fallback_porosity_is_not_rescaled(monkeypatch, tmp_path, mini_grdecl_path, mini_geomechanics_config_path):
    append_block(mini_grdecl_path, "PORFB", ["-77777"] + ["25.0"] * (N_CELLS - 1))
    output = run_geomech(
        monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "out",
        "--porosity-property", "PORFB", "--shale-fallback",
    )
    porosity = read_property(output, "DFNPOROSITY")
    source = read_property(output, "GEOMECHSOURCE")
    assert source[0] == 2.0
    assert 0.1 < porosity[0] <= 0.55  # Athy fraction, not divided by 100
    assert porosity[1] == pytest.approx(0.25)


def test_negative_porosity_clamped(monkeypatch, tmp_path, mini_grdecl_path, mini_geomechanics_config_path):
    append_block(mini_grdecl_path, "PORNEG", ["-0.05"] + ["0.2"] * (N_CELLS - 1))
    output = run_geomech(monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "out", "--porosity-property", "PORNEG")
    assert read_property(output, "DFNPOROSITY")[0] == 0.0


def test_unknown_formula_rejected(monkeypatch, tmp_path, mini_grdecl_path, mini_geomechanics_config_path):
    with pytest.raises(ValueError, match="Unknown geomechanics formula"):
        geomech.validate_formulas({}, {"1": {"formula": "clean_sandstone_critcal_porosity"}})
    geomech.validate_formulas({"formula": "crystalline_compact_framework"}, {"2": {"formula": "shale_porosity_stress"}})
    config = json.loads(mini_geomechanics_config_path.read_text(encoding="utf-8"))
    config["facies"]["2"]["formula"] = "shale_typo"
    mini_geomechanics_config_path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="shale_typo"):
        run_geomech(monkeypatch, mini_grdecl_path, mini_geomechanics_config_path, tmp_path / "out", "--porosity-property", "PORO")


@pytest.mark.parametrize(("name", "value"), [("friction_coefficient", -0.1), ("fracture_energy_j_m2", 0.0), ("fracture_energy_j_m2", float("nan"))])
def test_invalid_mechanical_parameters_rejected(name, value):
    with pytest.raises(ValueError, match=name):
        geomech.validate_mechanical_parameters(1, {name: value})
    geomech.validate_mechanical_parameters(1, {"friction_coefficient": 0.0, "fracture_energy_j_m2": 1.0})


# --------------------------------------------------------------------------
# crop_grdecl.py
# --------------------------------------------------------------------------


def test_crop_expand_bare_default_repeats():
    expanded = crop_grdecl.expand(["2*", "3*7", "1"])
    assert expanded == ["1*", "1*", "7", "7", "7", "1"]
    assert "" not in expanded


def test_dipazimuth_conversion_keeps_sentinels():
    assert crop_grdecl.degrees_to_radians_token("-77777") == "-77777"
    assert crop_grdecl.degrees_to_radians_token("-999") == "-999"
    assert crop_grdecl.degrees_to_radians_token("1*") == "1*"
    assert crop_grdecl.degrees_to_radians_token("nan") == "nan"
    assert float(crop_grdecl.degrees_to_radians_token("90")) == pytest.approx(math.pi / 2)


def run_crop(monkeypatch, source: Path, target: Path, *extra: str) -> dict[str, list[str]]:
    monkeypatch.setattr(sys, "argv", ["crop_grdecl.py", str(source), str(target), "--i", "1", "2", "--j", "1", "3", *extra])
    crop_grdecl.main()
    return crop_grdecl.parse(target)


def test_crop_dfn_minimal_keeps_effective_stress_and_sentinels(monkeypatch, tmp_path, mini_grdecl_path):
    append_block(mini_grdecl_path, "DIPAZIMUTH", ["-77777"] + ["90"] * (N_CELLS - 1))
    append_block(mini_grdecl_path, "DFNEFFECTIVESTRESS", ["12.5"] * N_CELLS)
    append_block(mini_grdecl_path, "YOUNGSMODULUS_PA", ["2e10"] * N_CELLS)
    blocks = run_crop(
        monkeypatch, mini_grdecl_path, tmp_path / "crop.grdecl", "--k", "1", "2",
        "--dfn-minimal", "--dfn-petrel-style", "--dipazimuth-degrees-to-radians",
    )
    assert blocks["DFNEFFECTIVESTRESS"] == ["12.5"] * 12
    assert blocks["DIPAZIMUTH"][0] == "-77777"
    assert float(blocks["DIPAZIMUTH"][1]) == pytest.approx(math.pi / 2)
    assert "YOUNGSMODPA" in blocks
    assert blocks["COORDSYS"] == ["1", "2"]
    assert "FACIES" not in blocks


def test_crop_coordsys_uses_cropped_nz(monkeypatch, tmp_path, mini_grdecl_path):
    blocks = run_crop(monkeypatch, mini_grdecl_path, tmp_path / "crop.grdecl", "--k", "2", "2", "--dfn-petrel-style")
    assert blocks["COORDSYS"] == ["1", "1"]
    assert blocks["SPECGRID"][:3] == ["2", "3", "1"]


def test_crop_rewrites_existing_coordsys_k_range(monkeypatch, tmp_path, mini_grdecl_path):
    append_block(mini_grdecl_path, "COORDSYS", ["1", "2", "'INCOMP'", "'JOIN'", "1", "3", "1", "3"])
    blocks = run_crop(monkeypatch, mini_grdecl_path, tmp_path / "crop.grdecl", "--k", "2", "2")
    assert blocks["COORDSYS"] == ["1", "1", "'INCOMP'", "'JOIN'", "1", "3", "1", "3"]


def test_crop_preserves_keyword_casing_and_defaults(monkeypatch, tmp_path, mini_grdecl_path):
    append_block(mini_grdecl_path, "RockType", ["3"] * N_CELLS)
    append_block(mini_grdecl_path, "Fluxnum", [f"{N_CELLS}*"])
    blocks = run_crop(monkeypatch, mini_grdecl_path, tmp_path / "crop.grdecl", "--k", "1", "1")
    assert blocks["RockType"] == ["3"] * 6
    assert blocks["Fluxnum"] == ["1*"] * 6
    assert "ROCKTYPE" not in blocks


# --------------------------------------------------------------------------
# create_demo_grdecl_projects.py
# --------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["carbonate", "crystalline"])
def test_demo_zcorn_is_continuous(tmp_path, kind):
    path = tmp_path / f"{kind}.grdecl"
    write_model(path, kind)
    data = tokenize_grdecl(path, {"SPECGRID", "COORD", "ZCORN"})
    nx, ny, nz = (int(float(value)) for value in data["SPECGRID"][:3])
    zcorn = [float(value) for value in data["ZCORN"]]
    coord = [float(value) for value in data["COORD"]]
    for kk in range(2 * nz):
        layer = zcorn[kk * 4 * nx * ny : (kk + 1) * 4 * nx * ny]
        for jj in range(2 * ny):
            row = layer[jj * 2 * nx : (jj + 1) * 2 * nx]
            # Shared I faces: corner 2i+1 of cell i equals corner 2i+2 of cell i+1.
            for i in range(nx - 1):
                assert row[2 * i + 1] == row[2 * i + 2]
        for jj in range(1, 2 * ny - 1, 2):
            assert layer[jj * 2 * nx : (jj + 1) * 2 * nx] == layer[(jj + 1) * 2 * nx : (jj + 2) * 2 * nx]
    # The top corners sit on the COORD pillar tops.
    for jj in range(2 * ny):
        for ii in range(2 * nx):
            pillar = ((jj + 1) // 2) * (nx + 1) + (ii + 1) // 2
            assert zcorn[jj * 2 * nx + ii] == pytest.approx(coord[pillar * 6 + 2], abs=0.05)


# --------------------------------------------------------------------------
# write_petrel_standard_uber_grdecls.py
# --------------------------------------------------------------------------


def test_filtered_interpolate_ignores_sentinels():
    series = [(0.0, {"p": "20"}), (10.0, {"p": "-77777"}), (15.0, {"p": "nan"}), (20.0, {"p": "30"})]
    assert float(filtered_interpolate(series, 10.0, "p", False)) == pytest.approx(25.0)
    assert filtered_interpolate([(0.0, {"p": "-999"})], 0.0, "p", False) == "-77777"
    assert filtered_interpolate([(0.0, {"p": "inf"})], 0.0, "p", False) == "-77777"


def test_region_numbers_are_positive():
    assert region_numbers([1, 2, 3]) == (["1", "2", "3"], None)
    values, mapping = region_numbers([0, 1, 2, -77777])
    assert mapping == {-77777: 3, 0: 4}
    assert values == ["4", "1", "2", "3"]


def test_resolve_columns_falls_back_to_p50():
    specs = [("total_porosity_mean", "PORO", "total_porosity_mean"), ("total_porosity_stdev", "POROSTD", "total_porosity_stdev")]
    resolved, skipped = resolve_petrel_columns(specs, {"total_porosity_p50"})
    assert resolved == [("total_porosity_mean", "total_porosity_p50", "PORO", "total_porosity_p50")]
    assert skipped == ["total_porosity_stdev"]


def make_uber_inputs(tmp_path: Path, mini_grdecl_path: Path) -> tuple[Path, Path]:
    grdecl_dir = tmp_path / "grdecls"
    grdecl_dir.mkdir()
    grdecl = grdecl_dir / "model_1.grdecl"
    grdecl.write_text(mini_grdecl_path.read_text(encoding="utf-8"), encoding="utf-8")
    centers = grdecl_cell_centers(grdecl)
    facies = [1] * 9 + [2] * 9
    rows = []
    for index, ((x, y, z), code) in enumerate(zip(centers, facies)):
        if index == 0:
            # A -77777 sample between two valid levels must not be blended in.
            rows.append(f"{x:.2f} {y:.2f} {z - 10:.2f} {code} 20.0 100.0 15.0")
            rows.append(f"{x:.2f} {y:.2f} {z:.2f} {code} -77777 -77777 -77777")
            rows.append(f"{x:.2f} {y:.2f} {z + 10:.2f} {code} 30.0 300.0 25.0")
        else:
            rows.append(f"{x:.2f} {y:.2f} {z:.2f} {code} 24.5 100.0 20.0")
    pointset_dir = tmp_path / "pointsets"
    pointset_dir.mkdir()
    (pointset_dir / "uber_facies_all.txt").write_text(
        "VERSION 1\nBEGIN HEADER\nX\nY\nZ\nINT,Facies\nFLOAT,total_porosity_p50\nFLOAT,permeability_p50\nFLOAT,total_porosity_p10\nEND HEADER\n"
        + "\n".join(rows) + "\n",
        encoding="utf-8",
    )
    return grdecl_dir, pointset_dir


def test_petrel_uber_p50_fallback_fraction_poro_rocknum(tmp_path, mini_grdecl_path):
    grdecl_dir, pointset_dir = make_uber_inputs(tmp_path, mini_grdecl_path)
    out_dir = tmp_path / "petrel"
    write_petrel_standard_grdecls(grdecl_dir, pointset_dir, out_dir, False, None, "FACIES")
    output = out_dir / "model_1_with_uber_petrel_standard_properties.grdecl"
    blocks = crop_grdecl.parse(output)  # last PORO block wins (the Petrel one)
    poro = [float(value) for value in blocks["PORO"]]
    assert all(0.0 <= value <= 1.0 for value in poro)
    assert poro[0] == pytest.approx(0.25)  # (20 + 30) / 2 vol %, sentinel ignored
    assert poro[1:] == pytest.approx([0.245] * 17)
    assert [float(value) for value in blocks["PORO10"]][1] == pytest.approx(0.20)
    assert [float(value) for value in blocks["PERMX"]][1] == pytest.approx(100.0)
    assert blocks["ROCKNUM"] == ["1"] * 9 + ["2"] * 9
    assert blocks["SATNUM"] == blocks["ROCKNUM"]
    assert "ROCK" not in blocks
    assert "POROSTD" not in blocks
    assert "PERMSTD" not in blocks


def test_petrel_uber_explicit_fraction_unit_keeps_values(tmp_path, mini_grdecl_path):
    grdecl_dir, pointset_dir = make_uber_inputs(tmp_path, mini_grdecl_path)
    out_dir = tmp_path / "petrel"
    write_petrel_standard_grdecls(grdecl_dir, pointset_dir, out_dir, False, {"total_porosity_mean"}, "FACIES", "fraction")
    blocks = crop_grdecl.parse(out_dir / "model_1_with_uber_petrel_standard_properties.grdecl")
    assert float(blocks["PORO"][1]) == pytest.approx(24.5)
    assert "PERMX" not in blocks


def test_petrel_uber_missing_all_columns_raises(tmp_path, mini_grdecl_path):
    grdecl_dir, pointset_dir = make_uber_inputs(tmp_path, mini_grdecl_path)
    with pytest.raises(ValueError, match="none of the required"):
        write_petrel_standard_grdecls(grdecl_dir, pointset_dir, tmp_path / "petrel", False, {"permeability_stdev"}, "FACIES")


# --------------------------------------------------------------------------
# build_best_fit_grdecl_to_pointset.py
# --------------------------------------------------------------------------


def test_discrete_novalue_numeric_comparison():
    assert is_discrete_novalue("0", "0.0")
    assert is_discrete_novalue("0.0", "0")
    assert not is_discrete_novalue("1", "0")
    assert not is_discrete_novalue("0", None)


def test_write_pointset_skips_numeric_novalue(tmp_path, mini_grdecl_path):
    stats = write_pointset(mini_grdecl_path, tmp_path / "points.txt", "FACIES", "1.0", None, None)
    assert stats == {"cells": 18, "written": 9, "skipped": 9}


def test_write_pointset_length_mismatch_raises(tmp_path, mini_grdecl_path):
    append_block(mini_grdecl_path, "SHORTPROP", ["1"] * 5)
    with pytest.raises(ValueError, match="5 SHORTPROP"):
        write_pointset(mini_grdecl_path, tmp_path / "points.txt", "SHORTPROP", None, None, None)
    with pytest.raises(ValueError):
        reduced_indices([(0.0, 0.0, 0.0)] * 3, ["1"] * 2, 1, 1, 1.0)
