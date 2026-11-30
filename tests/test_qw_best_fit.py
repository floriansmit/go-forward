"""Targeted regression tests for the Best-fit append / GRDECL utility fixes."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

from scripts import append_best_fit_tmap_to_grdecls as bestfit
from scripts.grdecl_utils import (
    grdecl_cell_centers,
    mapaxes_transform,
    pointset_provenance,
    require_consistent_provenance,
    tokenize_grdecl,
)
from scripts.prepare_geocosm_cellindex_handoff import match_cell_indices

POINTSET_HEADER = "VERSION 1\nBEGIN HEADER\nX\nY\nZ\n{extra}END HEADER\n"


def write_pointset(path: Path, columns: list[str], rows: list[list[object]], comments: str = "") -> Path:
    extra = "".join(f"{column}\n" for column in columns)
    body = "".join(" ".join(str(value) for value in row) + "\n" for row in rows)
    path.write_text(comments + POINTSET_HEADER.format(extra=extra) + body, encoding="utf-8")
    return path


def read_keyword(path: Path, keyword: str) -> list[str]:
    return tokenize_grdecl(path, {keyword})[keyword]


# --- (a) provenance -----------------------------------------------------------


def test_pointset_provenance_by_name_and_header(tmp_path: Path):
    real = write_pointset(tmp_path / "gassum_base_tmap.txt", [], [], "# T>Map 3.6.0\n")
    by_name = write_pointset(tmp_path / "gassum_base_3d_pointset_tmap_SYNTHETIC", [], [])
    by_header = write_pointset(tmp_path / "gassum_base_other_tmap.txt", [], [], "# Synthetic T>Map-style properties\n")
    assert pointset_provenance(real) == "real"
    assert pointset_provenance(by_name) == "synthetic"
    assert pointset_provenance(by_header) == "synthetic"
    assert pointset_provenance(tmp_path / "missing_synthetic.txt") == "synthetic"
    assert pointset_provenance(tmp_path / "missing.txt") == "real"


def test_require_consistent_provenance(tmp_path: Path):
    real = write_pointset(tmp_path / "a_tmap.txt", [], [])
    synthetic = write_pointset(tmp_path / "b_3d_pointset_tmap_synthetic", [], [])
    assert require_consistent_provenance([real]) == "real"
    assert require_consistent_provenance([synthetic]) == "synthetic"
    with pytest.raises(ValueError, match="mix real and synthetic"):
        require_consistent_provenance([real, synthetic])
    assert require_consistent_provenance([real, synthetic], allow_mixed=True) == "mixed"
    with pytest.raises(ValueError):
        require_consistent_provenance([])


def test_find_pointset_prefers_arbitrarily_named_real_return(tmp_path: Path):
    synthetic = write_pointset(tmp_path / "gassum_base_3d_pointset_tmap_synthetic", [], [])
    real = write_pointset(tmp_path / "gassum_base_tmap.txt", [], [], "# T>Map 3.6.0\n")
    assert bestfit.find_pointset_for_grdecl(Path("gassum_base.grdecl"), tmp_path) == real
    real.unlink()
    assert bestfit.find_pointset_for_grdecl(Path("gassum_base.grdecl"), tmp_path) == synthetic


def test_find_pointset_uses_exact_scenario_tokens(tmp_path: Path):
    one = write_pointset(tmp_path / "model_1_3d_pointset_tmap_synthetic", [], [])
    ten = write_pointset(tmp_path / "model_10_3d_pointset_tmap_synthetic", [], [])
    assert bestfit.find_pointset_for_grdecl(Path("model_1.grdecl"), tmp_path) == one
    assert bestfit.find_pointset_for_grdecl(Path("model_10.grdecl"), tmp_path) == ten


def _write_cellindex_pointset(path: Path, centers, comments: str = "") -> Path:
    rows = [[f"{x:.2f}", f"{y:.2f}", f"{z:.2f}", 1, index, 0.2] for index, (x, y, z) in enumerate(centers)]
    return write_pointset(path, ["INT,Facies", "INT,CellIndex", "FLOAT,total_porosity_p50"], rows, comments)


def test_main_rejects_mixed_provenance_unless_allowed(tmp_path: Path, mini_grdecl_path: Path, monkeypatch):
    grdecl_dir, pointset_dir, output_dir = tmp_path / "grdecl", tmp_path / "points", tmp_path / "out"
    grdecl_dir.mkdir()
    pointset_dir.mkdir()
    text = mini_grdecl_path.read_text(encoding="utf-8")
    for name in ("alpha", "beta"):
        (grdecl_dir / f"{name}.grdecl").write_text(text, encoding="utf-8")
    centers = grdecl_cell_centers(mini_grdecl_path)
    _write_cellindex_pointset(pointset_dir / "alpha_3d_pointset_tmap_synthetic", centers)
    _write_cellindex_pointset(pointset_dir / "beta_tmap.txt", centers)
    argv = ["append", "--grdecl-dir", str(grdecl_dir), "--pointset-dir", str(pointset_dir), "--output-dir", str(output_dir)]

    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit, match="mix real and synthetic"):
        bestfit.main()
    assert not output_dir.exists()

    monkeypatch.setattr(sys, "argv", [*argv, "--allow-mixed"])
    bestfit.main()
    synthetic_out = output_dir / "alpha_with_synthetic_tmap_properties.grdecl"
    real_out = output_dir / "beta_with_tmap_properties.grdecl"
    assert "-- Synthetic T>Map-style properties" in synthetic_out.read_text(encoding="utf-8")
    assert "-- Real T>Map-style properties" in real_out.read_text(encoding="utf-8")


# --- (b) interpolators -------------------------------------------------------


@pytest.mark.parametrize("raw", ["-77777", "-999", "nan", "NaN", "inf", "-inf", "abc"])
def test_valid_tmap_number_rejects_sentinels_and_non_finite(raw: str):
    assert bestfit.valid_tmap_number(raw) is None


def test_valid_tmap_number_accepts_finite():
    assert bestfit.valid_tmap_number("24.5") == 24.5


def test_column_interpolation_skips_sentinels_and_non_finite(tmp_path: Path, mini_grdecl_path: Path):
    centers = grdecl_cell_centers(mini_grdecl_path)
    x, y, _ = centers[0]
    rows = [
        [x, y, -1100.0, 10.0],
        [x, y, -1050.0, -77777],
        [x, y, -1040.0, "nan"],
        [x, y, -1030.0, "inf"],
        [x, y, -1000.0, 30.0],
    ]
    pointset = write_pointset(tmp_path / "col_tmap.txt", ["FLOAT,total_porosity_p50"], rows)
    output = tmp_path / "out.grdecl"
    bestfit.append_column_interpolated_properties(mini_grdecl_path, pointset, output)
    values = read_keyword(output, "PORO50")
    # Cell (0,0,0) at z=-1025 and (0,0,1) at z=-1075 interpolate between 10 @ -1100 and 30 @ -1000.
    assert float(values[0]) == pytest.approx(25.0)
    assert float(values[9]) == pytest.approx(15.0)
    assert values[1] == bestfit.NO_VALUE
    assert "-- Sparse real T>Map properties" in output.read_text(encoding="utf-8")


def test_reduced_interpolation_skips_sentinels_and_guards_equal_depths(tmp_path: Path, mini_grdecl_path: Path):
    centers = grdecl_cell_centers(mini_grdecl_path)
    x0, y0, _ = centers[0]  # facies 1 column (0, 0)
    x1, y1, _ = centers[1]  # facies 1 column (1, 0)
    near = math.nextafter(-1025.0, -math.inf)  # z0 and z1 closer than 1e-12 m around the cell centre
    rows = [
        [f"{x0:.2f}", f"{y0:.2f}", -1100.0, 1, 0, "10.0"],
        [f"{x0:.2f}", f"{y0:.2f}", -1050.0, 1, 0, "-77777"],
        [f"{x0:.2f}", f"{y0:.2f}", -1000.0, 1, 0, "30.0"],
        [f"{x1:.2f}", f"{y1:.2f}", repr(near), 1, 1, "11.0"],
        [f"{x1:.2f}", f"{y1:.2f}", -1025.0, 1, 1, "13.0"],
        [f"{x0:.2f}", f"{y0:.2f}", -1075.0, 2, 9, "12.50"],
        [f"{x1:.2f}", f"{y1:.2f}", -1075.0, 2, 10, "-999"],
    ]
    pointset = write_pointset(
        tmp_path / "red_3d_pointset_control_100m_tmap_real.txt",
        ["INT,Facies", "INT,CellIndex", "FLOAT,total_porosity_p50"],
        rows,
    )
    output = tmp_path / "out.grdecl"
    bestfit.append_interpolated_properties(mini_grdecl_path, pointset, output, "FACIES")
    values = read_keyword(output, "PORO50")
    assert float(values[0]) == pytest.approx(25.0)  # -77777 not used as a sample
    assert values[1] == "11.0"  # |z1 - z0| < 1e-12 -> lower sample, no blow-up
    assert values[9] == "12.50"  # boundary value kept verbatim
    assert values[10] == bestfit.NO_VALUE  # only sentinel samples


# --- (c) aliases --------------------------------------------------------------


def test_keyword_aliases_keep_intended_mapping():
    assert bestfit.grdecl_keyword("total_porosity_p50") == "PORO50"
    assert bestfit.grdecl_keyword("permeability_p50") == "PERM50"
    assert bestfit.grdecl_keyword("effective_stress_mpa") == "EFFSTRESS"
    assert bestfit.grdecl_keyword("Effective stress (MPa)") == "EFFSTRESS"


# --- (d) MAPAXES --------------------------------------------------------------


def test_mapaxes_6000m_reference_axes_are_normalized():
    transform = mapaxes_transform([0.0, 6000.0, 0.0, 0.0, 6000.0, 0.0])
    assert transform(100.0, 200.0) == pytest.approx((100.0, 200.0))
    rotated = mapaxes_transform([-6000.0, 0.0, 0.0, 0.0, 0.0, 6000.0])
    assert rotated(100.0, 0.0) == pytest.approx((0.0, 100.0), abs=1e-9)
    assert rotated(0.0, 50.0) == pytest.approx((-50.0, 0.0), abs=1e-9)


def test_mapaxes_gassum_1000m_axes_match_legacy_scaling():
    mapaxes = [621769.72, 6186800.8, 621769.72, 6187800.8, 622769.72, 6187800.8]
    transform = mapaxes_transform(mapaxes)
    for local_x, local_y in ((0.0, 0.0), (1234.5, 678.9), (15000.0, 22000.0)):
        legacy = (
            mapaxes[2] + local_x * (mapaxes[4] - mapaxes[2]) / 1000.0 + local_y * (mapaxes[0] - mapaxes[2]) / 1000.0,
            mapaxes[3] + local_x * (mapaxes[5] - mapaxes[3]) / 1000.0 + local_y * (mapaxes[1] - mapaxes[3]) / 1000.0,
        )
        assert transform(local_x, local_y) == pytest.approx(legacy, abs=1e-6)


def test_mapaxes_zero_length_axis_raises():
    with pytest.raises(ValueError, match="zero-length"):
        mapaxes_transform([0.0, 0.0, 0.0, 0.0, 1000.0, 0.0])


def test_mapaxes_missing_or_gridunit_map_is_identity():
    assert mapaxes_transform([])(12.0, 34.0) == (12.0, 34.0)
    assert mapaxes_transform(None)(12.0, 34.0) == (12.0, 34.0)
    assert mapaxes_transform([0.0, 6000.0, 0.0, 0.0, 6000.0, 0.0], "METRES MAP")(12.0, 34.0) == (12.0, 34.0)


def test_cell_centers_without_mapaxes_or_with_gridunit_map(tmp_path: Path, mini_grdecl_path: Path):
    text = mini_grdecl_path.read_text(encoding="utf-8")
    no_mapaxes = tmp_path / "no_mapaxes.grdecl"
    no_mapaxes.write_text(text.replace("MAPAXES\n0 0 0 300.0 300.0 300.0 /\n", ""), encoding="utf-8")
    assert "MAPAXES" not in no_mapaxes.read_text(encoding="utf-8")
    map_unit = tmp_path / "map_unit.grdecl"
    map_unit.write_text(text.replace("GRIDUNIT\nMETRES /", "GRIDUNIT\nMETRES MAP /"), encoding="utf-8")
    for path in (no_mapaxes, map_unit):
        centers = grdecl_cell_centers(path)
        assert centers[0] == pytest.approx((50.0, 50.0, -1025.0))


# --- (e) tokenizer ------------------------------------------------------------


def test_tokenizer_ignores_tokens_after_slash_and_comments(tmp_path: Path):
    path = tmp_path / "tok.grdecl"
    path.write_text(
        "SPECGRID -- Generated : Petrel\n 3 3 2 1 F / 99 trailing junk\n"
        "MAPAXES 1 2 3 4 5 6 / -- comment\n"
        "PORO\n 0.1 0.2 -- inline comment\n 2*0.3 / 7 8\n"
        "PERM 5 / PORO 9\n",
        encoding="utf-8",
    )
    data = tokenize_grdecl(path, {"SPECGRID", "MAPAXES", "PORO"})
    assert data["SPECGRID"] == ["3", "3", "2", "1", "F"]
    assert data["MAPAXES"] == ["1", "2", "3", "4", "5", "6"]
    assert data["PORO"] == ["0.1", "0.2", "2*0.3"]


def test_tokenizer_optional_keywords(tmp_path: Path):
    path = tmp_path / "opt.grdecl"
    path.write_text("SPECGRID\n 1 1 1 1 F /\n", encoding="utf-8")
    data = tokenize_grdecl(path, {"SPECGRID"}, optional={"MAPAXES"})
    assert "MAPAXES" not in data
    with pytest.raises(ValueError, match="missing required"):
        tokenize_grdecl(path, {"SPECGRID", "MAPAXES"})


# --- (g) scenario_token -------------------------------------------------------


def test_scenario_token_minsubs_and_case():
    assert bestfit.scenario_token(Path("Gassum_MinSubs.grdecl")) == "gassum_minsubs"
    assert bestfit.scenario_token(Path("Gassum_MinSub.grdecl")) == "gassum_minsubs"
    assert bestfit.scenario_token(Path("Gassum_MaxSub.GRDECL")) == "gassum_maxsubs"
    assert bestfit.scenario_token(Path("Gassum_MinSupply.grdecl")) == "gassum_minsupply"
    assert bestfit.scenario_token(Path("gassum_minsubs_3d_pointset_tmap_synthetic")) == "gassum_minsubs_3d_pointset_tmap_synthetic"


# --- (h) CellIndex ------------------------------------------------------------


@pytest.mark.parametrize(
    ("cell_indices", "message"),
    [([0, 0], "duplicate CellIndex 0"), ([0, 18], "valid range"), ([-1], "valid range"), (["1.5"], "non-integer")],
)
def test_append_properties_rejects_bad_cellindex(tmp_path: Path, mini_grdecl_path: Path, cell_indices, message: str):
    rows = [[50.0, 50.0, -1025.0, 1, index, 0.2] for index in cell_indices]
    pointset = write_pointset(tmp_path / "bad_tmap.txt", ["INT,Facies", "INT,CellIndex", "FLOAT,total_porosity_p50"], rows)
    with pytest.raises(ValueError, match=message):
        bestfit.append_properties(mini_grdecl_path, pointset, tmp_path / "out.grdecl")


# --- (i) spatial hash tolerance ----------------------------------------------


def test_assign_points_to_cells_tolerance_above_bucket_default():
    centers = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]
    rows = [(0.3, 0.0, 0.0, ["a"]), (10.0, 0.4, 0.0, ["b"])]
    attrs, max_distance = bestfit.assign_points_to_cells(centers, rows, tolerance=0.5)
    assert attrs == [["a"], ["b"]]
    assert max_distance == pytest.approx(0.4)
    with pytest.raises(ValueError):
        bestfit.assign_points_to_cells(centers, rows, tolerance=0.05)


def test_geocosm_match_cell_indices_tolerance_above_bucket_default():
    centers = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]
    rows = [["0.3", "0", "0", "1"], ["10", "0.4", "0", "2"]]
    matched, max_distance, mismatches = match_cell_indices(centers, [1, 2], rows, 0, 1, 2, 3, 0.5, True)
    assert matched == [0, 1]
    assert max_distance == pytest.approx(0.4)
    assert mismatches == 0
