"""Quick-win regression tests for the multi-realization workflows and synthetic generator.

Covers: union realization manifest (SCI-01), synthetic/real safeguards (SCI-02,
SCI-22, SCI-G22), interpolator sentinels / duplicate Z / boundary precision
(SCI-03, SCI-G08), spacing <= 0 and zero-thickness guards (SCI-17, SCI-G18).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest
from conftest import generate_mini_grdecl_text

from scripts import append_multi_realizations_control_tmap_to_grdecls as control_app
from scripts import append_multi_realizations_uber_tmap_to_grdecls as uber_app
from scripts import append_multi_realizations_union_tmap_to_grdecls as union_app
from scripts import build_multi_realizations_grdecls_to_uber_pointsets as uber_builder
from scripts import build_multi_realizations_grdecls_to_union_pointsets as union_builder
from scripts import generate_synthetic_tmap_data as synth
from scripts.build_multi_realizations_grdecls_to_control_pointsets import control_levels
from scripts.grdecl_utils import tokenize_grdecl

N_CELLS = 18  # conftest mini grid: 3 x 3 x 2


# ---------------------------------------------------------------- helpers


def write_grdecls(directory: Path, names: list[str], **grid_kwargs) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in names:
        path = directory / name
        path.write_text(generate_mini_grdecl_text(**grid_kwargs), encoding="utf-8")
        paths.append(path)
    return paths


def write_union_pointset(path: Path, rows: list[tuple[int, int, str]], synthetic: bool = False) -> Path:
    """rows: (realization, cell_index, total_porosity_p50)."""
    comment = "# Synthetic T>Map-style properties\n" if synthetic else "# Returned T>Map point set\n"
    lines = [comment, "VERSION 1\nBEGIN HEADER\nX\nY\nZ\nINT,Facies\nINT,Realization\nINT,CellIndex\nFLOAT,total_porosity_p50\nEND HEADER\n"]
    lines.extend(f"50.00 250.00 -1025.00 1 {realization} {cell} {value}\n" for realization, cell, value in rows)
    path.write_text("".join(lines), encoding="utf-8")
    return path


def write_manifest(path: Path, mapping: dict[int, str]) -> Path:
    payload = {"realizations": [{"id": rid, "order": rid, "grdecl": name} for rid, name in mapping.items()]}
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def write_xyz_pointset(path: Path, rows: list[tuple[float, float, float, int, float]], synthetic: bool = False, control: bool = False) -> Path:
    """Uber-style (or control-style, with ControlColumn) pointset; rows: (x, y, z, facies, value)."""
    comment = "# Synthetic T>Map-style properties\n" if synthetic else "# Returned T>Map point set\n"
    extra_header = "INT,ControlColumn\n" if control else ""
    extra_value = " 6" if control else ""
    header = f"VERSION 1\nBEGIN HEADER\nX\nY\nZ\nINT,Facies\n{extra_header}FLOAT,total_porosity_p50\nEND HEADER\n"
    body = "".join(f"{x:.2f} {y:.2f} {z:.2f} {facies}{extra_value} {value}\n" for x, y, z, facies, value in rows)
    path.write_text(comment + header + body, encoding="utf-8")
    return path


def first_value(grdecl_path: Path, keyword: str = "PORO50") -> str:
    return tokenize_grdecl(grdecl_path, {keyword})[keyword][0]


def run_main(monkeypatch, module, argv: list[str]) -> None:
    monkeypatch.setattr(sys, "argv", [module.__name__, *argv])
    module.main()


# ------------------------------------------------- union manifest (SCI-01)


def test_union_builder_writes_manifest_round_trip(tmp_path: Path, monkeypatch, mini_facies_config_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["b_model.grdecl", "a_model.grdecl"])
    out_dir = tmp_path / "01"
    run_main(monkeypatch, union_builder, ["--grdecl-dir", str(grdecl_dir), "--output-dir", str(out_dir), "--property", "FACIES", "--facies-config", str(mini_facies_config_path)])

    pointsets = sorted(path for path in out_dir.iterdir() if not path.name.endswith(".manifest.json"))
    assert pointsets, "union builder wrote no point sets"
    for pointset in pointsets:
        manifest_path = union_builder.manifest_path_for(pointset)
        assert manifest_path.is_file()
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert payload["realizations"] == [
            {"id": 1, "order": 1, "grdecl": "a_model.grdecl"},
            {"id": 2, "order": 2, "grdecl": "b_model.grdecl"},
        ]
    assert union_app.load_union_manifest(out_dir) == {1: "a_model.grdecl", 2: "b_model.grdecl"}
    # Manifests are never mistaken for point sets by the appender.
    assert all(not path.name.endswith(".json") for path in union_app.tmap_pointset_files(out_dir))


def test_union_builder_rejects_duplicate_grdecl_names(tmp_path: Path, monkeypatch, mini_facies_config_path: Path):
    first = write_grdecls(tmp_path / "x", ["model.grdecl"])[0]
    second = write_grdecls(tmp_path / "y", ["model.grdecl"])[0]
    with pytest.raises(ValueError, match="unique filenames"):
        run_main(monkeypatch, union_builder, ["--grdecl", str(first), "--grdecl", str(second), "--output-dir", str(tmp_path / "01"), "--property", "FACIES", "--facies-config", str(mini_facies_config_path)])


def test_union_appender_resolves_realizations_via_manifest(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl", "b_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    pointset = write_union_pointset(pointset_dir / "union_facies_01_tmap_return.txt", [(1, 0, "11.5"), (2, 0, "22.5")])
    # Realization 1 was exported from b_model, i.e. NOT the sorted position.
    write_manifest(pointset_dir / f"{pointset.name}.manifest.json", {1: "b_model.grdecl", 2: "a_model.grdecl"})
    out_dir = tmp_path / "03"

    union_app.append_to_grdecls(grdecl_dir, pointset_dir, out_dir)

    assert first_value(out_dir / "a_model_with_union_tmap_properties.grdecl") == "22.5"
    assert first_value(out_dir / "b_model_with_union_tmap_properties.grdecl") == "11.5"


def test_union_appender_explicit_manifest_and_grdecl_subset(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    _a_path, b_path = write_grdecls(grdecl_dir, ["a_model.grdecl", "b_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    write_union_pointset(pointset_dir / "union_facies_01_tmap_return.txt", [(1, 0, "11.5"), (2, 0, "22.5")])
    manifest = write_manifest(tmp_path / "elsewhere.manifest.json", {1: "b_model.grdecl", 2: "a_model.grdecl"})
    out_dir = tmp_path / "03"

    union_app.append_to_grdecls(grdecl_dir, pointset_dir, out_dir, grdecls=[b_path], manifest_path=manifest)

    assert first_value(out_dir / "b_model_with_union_tmap_properties.grdecl") == "11.5"
    assert not (out_dir / "a_model_with_union_tmap_properties.grdecl").exists()


def test_union_appender_raises_on_manifest_mismatch(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl", "b_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    pointset = write_union_pointset(pointset_dir / "union_facies_01_tmap_return.txt", [(1, 0, "11.5"), (2, 0, "22.5")])
    manifest = pointset_dir / f"{pointset.name}.manifest.json"

    write_manifest(manifest, {1: "a_model.grdecl", 2: "c_model.grdecl"})
    with pytest.raises(ValueError, match="not listed in the union realization manifest"):
        union_app.append_to_grdecls(grdecl_dir, pointset_dir, tmp_path / "03")

    write_manifest(manifest, {1: "a_model.grdecl"})
    with pytest.raises(ValueError, match="not in the realization manifest"):
        union_app.append_to_grdecls(grdecl_dir, pointset_dir, tmp_path / "03")


def test_union_appender_rejects_conflicting_manifests(tmp_path: Path):
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    write_manifest(pointset_dir / "one.manifest.json", {1: "a_model.grdecl"})
    write_manifest(pointset_dir / "two.manifest.json", {1: "b_model.grdecl"})
    with pytest.raises(ValueError, match="disagree"):
        union_app.load_union_manifest(pointset_dir)


def test_union_appender_without_manifest_rejects_unresolvable_realizations(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl", "b_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    write_union_pointset(pointset_dir / "union_facies_01_tmap_return.txt", [(1, 0, "11.5"), (3, 0, "33.5")])
    with pytest.raises(ValueError, match="Realization ids \\[3\\]"):
        union_app.append_to_grdecls(grdecl_dir, pointset_dir, tmp_path / "03")


def test_union_appender_without_manifest_keeps_positional_fallback(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl", "b_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    write_union_pointset(pointset_dir / "union_facies_01_tmap_return.txt", [(1, 0, "11.5"), (2, 0, "22.5")])
    out_dir = tmp_path / "03"
    union_app.append_to_grdecls(grdecl_dir, pointset_dir, out_dir)
    assert first_value(out_dir / "a_model_with_union_tmap_properties.grdecl") == "11.5"
    assert first_value(out_dir / "b_model_with_union_tmap_properties.grdecl") == "22.5"


def test_union_appender_rejects_out_of_range_cellindex(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    write_union_pointset(pointset_dir / "union_facies_01_tmap_return.txt", [(1, N_CELLS + 5, "11.5")])
    with pytest.raises(ValueError, match="CellIndex values outside"):
        union_app.append_to_grdecls(grdecl_dir, pointset_dir, tmp_path / "03")


# ------------------------------------- synthetic generator (SCI-02, SCI-G22)


def write_source_pointset(path: Path) -> Path:
    path.write_text(
        "# T>Map 3D point set\nVERSION 1\nBEGIN HEADER\nX\nY\nZ\nINT,Facies\nINT,Realization\nINT,CellIndex\nEND HEADER\n"
        "50.00 250.00 -1025.00 1 1 0\n150.00 250.00 -1025.00 4 1 1\n",
        encoding="utf-8",
    )
    return path


def test_generate_synthetic_refuses_dir_with_real_pointsets(tmp_path: Path, monkeypatch):
    source_dir = tmp_path / "01"
    source_dir.mkdir()
    write_source_pointset(source_dir / "union_facies_01_Sand")
    out_dir = tmp_path / "02"
    out_dir.mkdir()
    real = out_dir / "gassum_base_tmap.txt"
    real.write_text("# Geocosm return\nVERSION 1\nBEGIN HEADER\nX\nY\nZ\nEND HEADER\n1 2 3\n", encoding="utf-8")
    argv = ["--source-dir", str(source_dir), "--output-dir", str(out_dir), "--glob", "union_facies_*"]

    with pytest.raises(SystemExit, match="real \\(non-synthetic\\)"):
        run_main(monkeypatch, synth, argv)
    assert not (out_dir / "union_facies_01_Sand_tmap_synthetic").exists()

    run_main(monkeypatch, synth, [*argv, "--force-overwrite-real"])
    assert (out_dir / "union_facies_01_Sand_tmap_synthetic").is_file()
    assert real.read_text(encoding="utf-8").startswith("# Geocosm return")


def test_generate_synthetic_allows_dir_with_only_synthetic_pointsets(tmp_path: Path, monkeypatch):
    source_dir = tmp_path / "01"
    source_dir.mkdir()
    write_source_pointset(source_dir / "union_facies_01_Sand")
    out_dir = tmp_path / "02"
    argv = ["--source-dir", str(source_dir), "--output-dir", str(out_dir), "--glob", "union_facies_*"]
    run_main(monkeypatch, synth, argv)
    run_main(monkeypatch, synth, argv)  # re-running over its own synthetic output is fine
    assert synth.existing_real_pointsets(out_dir) == []


def test_generate_synthetic_copies_manifest_and_skips_it_as_source(tmp_path: Path, monkeypatch):
    source_dir = tmp_path / "01"
    source_dir.mkdir()
    source = write_source_pointset(source_dir / "union_facies_01_Sand")
    write_manifest(source_dir / f"{source.name}.manifest.json", {1: "a_model.grdecl"})
    out_dir = tmp_path / "02"
    run_main(monkeypatch, synth, ["--source-dir", str(source_dir), "--output-dir", str(out_dir), "--glob", "union_facies_*"])

    copied = out_dir / "union_facies_01_Sand_tmap_synthetic.manifest.json"
    assert copied.is_file()
    assert union_app.load_union_manifest(out_dir) == {1: "a_model.grdecl"}
    assert not any("manifest.json_tmap_synthetic" in path.name for path in out_dir.iterdir())


def test_stat_value_stdev_not_clamped_to_variable_lower_bound():
    # grain_sorting: spread 0.18 with variable bounds [0.4, 4.0]
    assert synth.stat_value(1.5, 0.18, "stdev", 0.4, 4.0) == pytest.approx(0.18)
    # Percentiles remain clamped to the variable range.
    assert synth.stat_value(0.45, 0.18, "p10", 0.4, 4.0) == pytest.approx(0.4)
    assert synth.stat_value(1.5, 0.18, "p50", 0.4, 4.0) == pytest.approx(1.5)


def test_write_pointset_filters_identity_columns(tmp_path: Path):
    source = write_source_pointset(tmp_path / "model_3d_pointset")
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    # The built-in template contains INT, Facies and INT, CellIndex identity columns.
    synth.write_pointset(source, synth.DEFAULT_TMAP_HEADER_COLUMNS, out_dir)
    lines = (out_dir / "model_3d_pointset_tmap_synthetic").read_text(encoding="utf-8").splitlines()
    header = lines[lines.index("BEGIN HEADER") + 1 : lines.index("END HEADER")]
    rows = [line.split() for line in lines[lines.index("END HEADER") + 1 :] if line.strip()]
    assert rows
    assert all(len(row) == len(header) for row in rows)
    assert sum(1 for column in header if synth.tmap_column_key(column) == "cellindex") == 1


# -------------------------------- provenance in appenders (SCI-02, SCI-22)


def uber_rows(value: float) -> list[tuple[float, float, float, int, float]]:
    return [(50.0, 250.0, -1000.0, 1, value), (50.0, 250.0, -1100.0, 1, value)]


def test_uber_appender_refuses_mixed_provenance_unless_allowed(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    write_xyz_pointset(pointset_dir / "uber_facies_01_tmap_synthetic", uber_rows(10.0), synthetic=True)
    write_xyz_pointset(pointset_dir / "uber_facies_02_return.txt", uber_rows(20.0))
    out_dir = tmp_path / "03"

    with pytest.raises(ValueError, match="mix real and synthetic"):
        uber_app.append_to_grdecls(grdecl_dir, pointset_dir, out_dir, False, "FACIES")
    uber_app.append_to_grdecls(grdecl_dir, pointset_dir, out_dir, False, "FACIES", allow_mixed=True)
    output = out_dir / "a_model_with_mixed_uber_tmap_properties.grdecl"
    assert output.is_file()
    assert "-- Point-set provenance: mixed" in output.read_text(encoding="utf-8")


def test_uber_appender_marks_synthetic_and_real_outputs(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl"])
    synthetic_dir = tmp_path / "synthetic"
    synthetic_dir.mkdir()
    write_xyz_pointset(synthetic_dir / "uber_facies_01_tmap_synthetic", uber_rows(10.0), synthetic=True)
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    write_xyz_pointset(real_dir / "uber_facies_01_return.txt", uber_rows(10.0))

    uber_app.append_to_grdecls(grdecl_dir, synthetic_dir, tmp_path / "out_s", False, "FACIES")
    uber_app.append_to_grdecls(grdecl_dir, real_dir, tmp_path / "out_r", False, "FACIES")
    assert (tmp_path / "out_s" / "a_model_with_synthetic_uber_tmap_properties.grdecl").is_file()
    assert (tmp_path / "out_r" / "a_model_with_uber_tmap_properties.grdecl").is_file()
    assert first_value(tmp_path / "out_r" / "a_model_with_uber_tmap_properties.grdecl") == "10"


def test_control_appender_refuses_mixed_and_marks_synthetic(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    write_xyz_pointset(pointset_dir / "control_facies_01_tmap_synthetic", uber_rows(10.0), synthetic=True, control=True)
    out_dir = tmp_path / "03"
    control_app.append_to_grdecls(grdecl_dir, pointset_dir, out_dir, "FACIES")
    output = out_dir / "a_model_with_synthetic_control_interpolated_tmap_properties.grdecl"
    assert output.is_file()
    assert "-- Point-set provenance: synthetic" in output.read_text(encoding="utf-8")

    write_xyz_pointset(pointset_dir / "control_facies_02_return.txt", uber_rows(20.0), control=True)
    with pytest.raises(ValueError, match="mix real and synthetic"):
        control_app.append_to_grdecls(grdecl_dir, pointset_dir, out_dir, "FACIES")
    control_app.append_to_grdecls(grdecl_dir, pointset_dir, out_dir, "FACIES", allow_mixed=True)
    assert (out_dir / "a_model_with_mixed_control_interpolated_tmap_properties.grdecl").is_file()


def test_union_appender_refuses_mixed_provenance_unless_allowed(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    write_union_pointset(pointset_dir / "union_facies_01_tmap_synthetic", [(1, 0, "11.5")], synthetic=True)
    write_union_pointset(pointset_dir / "union_facies_02_return.txt", [(1, 1, "12.5")])
    with pytest.raises(ValueError, match="mix real and synthetic"):
        union_app.append_to_grdecls(grdecl_dir, pointset_dir, tmp_path / "03")
    union_app.append_to_grdecls(grdecl_dir, pointset_dir, tmp_path / "03", allow_mixed=True)
    assert (tmp_path / "03" / "a_model_with_mixed_union_tmap_properties.grdecl").is_file()


# ------------------------------- interpolators (SCI-03, SCI-G08, ARCH-07)

INTERPOLATORS = [pytest.param(control_app.interpolate, id="control"), pytest.param(uber_app.interpolate, id="uber")]


def series_of(*items: tuple[float, str]) -> list[tuple[float, dict[str, str]]]:
    return sorted(((z, {"p": value}) for z, value in items), key=lambda item: item[0])


@pytest.mark.parametrize("interpolate", INTERPOLATORS)
def test_interpolate_skips_sentinels_and_non_finite(interpolate):
    series = series_of(
        (-1000.0, "-77777"),
        (-1010.0, "10"),
        (-1020.0, "nan"),
        (-1030.0, "20"),
        (-1040.0, "-999"),
        (-1050.0, "inf"),
    )
    assert interpolate(series, -1020.0, "p", False) == "15"
    # Extrapolation uses the nearest *valid* sample, never a sentinel.
    assert interpolate(series, -995.0, "p", False) == "10"
    assert interpolate(series, -1060.0, "p", False) == "20"
    assert interpolate(series_of((-1000.0, "-77777"), (-1010.0, "NaN")), -1005.0, "p", False) == "-77777"


@pytest.mark.parametrize("interpolate", INTERPOLATORS)
def test_interpolate_valid_inputs_unchanged(interpolate):
    series = series_of((-1000.0, "10"), (-1100.0, "30"))
    assert interpolate(series, -1050.0, "p", False) == "20"
    assert interpolate(series, -1000.0, "p", True) == "10"
    assert interpolate(series, -900.0, "p", False) == "10"
    assert interpolate(series, -900.0, "p", True) == "-77777"


@pytest.mark.parametrize("interpolate", INTERPOLATORS)
def test_interpolate_duplicate_z_does_not_divide_by_zero(interpolate):
    series = series_of((-1010.0, "10"), (-1010.0, "30"), (-1000.0, "50"))
    result = interpolate(series, -1005.0, "p", False)
    assert math.isfinite(float(result))
    assert interpolate(series, -1010.0, "p", True) in {"10", "30"}


@pytest.mark.parametrize("interpolate", INTERPOLATORS)
def test_interpolate_no_extrapolate_boundary_tolerance(interpolate):
    # Z exported with 2 decimals: the true top cell centre can be 0.005 m outside.
    series = series_of((-1000.00, "10"), (-1100.00, "30"))
    assert interpolate(series, -999.996, "p", True) == "10"
    assert interpolate(series, -999.99, "p", True) == "10"
    assert interpolate(series, -1100.004, "p", True) == "30"
    assert interpolate(series, -999.98, "p", True) == "-77777"
    assert interpolate(series, -1100.02, "p", True) == "-77777"


def test_uber_appender_ignores_sentinel_samples(tmp_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["a_model.grdecl"])
    pointset_dir = tmp_path / "02"
    pointset_dir.mkdir()
    # The first mini-grid cell centre is (50, 250, -1025).
    write_xyz_pointset(
        pointset_dir / "uber_facies_01_return.txt",
        [(50.0, 250.0, -1000.0, 1, 10.0), (50.0, 250.0, -1025.0, 1, -77777), (50.0, 250.0, -1050.0, 1, 30.0)],
    )
    uber_app.append_to_grdecls(grdecl_dir, pointset_dir, tmp_path / "03", False, "FACIES")
    assert first_value(tmp_path / "03" / "a_model_with_uber_tmap_properties.grdecl") == "20"


# ------------------------------------ spacing / thickness (SCI-17, SCI-G18)


@pytest.mark.parametrize("spacing", [0.0, -5.0, float("nan"), float("inf")])
def test_control_levels_rejects_non_positive_spacing(spacing):
    with pytest.raises(ValueError, match="spacing"):
        control_levels(bottom_z=-1200.0, top_z=-1000.0, max_spacing=spacing)


@pytest.mark.parametrize("spacing", [0.0, -5.0, float("nan"), float("inf")])
def test_z_levels_rejects_non_positive_spacing(spacing):
    with pytest.raises(ValueError, match="spacing"):
        uber_builder.z_levels(-1200.0, -1000.0, spacing)


def test_choose_spacing_rejects_bad_choices():
    with pytest.raises(ValueError, match="spacing"):
        uber_builder.choose_spacing([(-1100.0, -1000.0)], 1, [10.0, 0.0], 1000)
    with pytest.raises(ValueError, match="choice"):
        uber_builder.choose_spacing([(-1100.0, -1000.0)], 1, [], 1000)


def test_z_levels_zero_thickness_column():
    assert uber_builder.z_levels(-1000.0, -1000.0, 25.0) == [-1000.0]
    assert uber_builder.z_levels(-1000.0, -1000.0 + 1e-12, 25.0) == [-1000.0 + 1e-12]
    # Regular columns are unchanged.
    assert uber_builder.z_levels(-1100.0, -1000.0, 25.0) == [-1000.0, -1025.0, -1050.0, -1075.0, -1100.0]


def test_uber_builder_handles_zero_thickness_grid(tmp_path: Path, monkeypatch, mini_facies_config_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["flat.grdecl"], dz=0.0)
    out_dir = tmp_path / "01"
    run_main(monkeypatch, uber_builder, ["--grdecl-dir", str(grdecl_dir), "--output-dir", str(out_dir), "--property", "FACIES", "--facies-config", str(mini_facies_config_path), "--vertical-spacing", "10"])
    files = sorted(out_dir.iterdir())
    assert files
    rows = [line for line in files[0].read_text(encoding="utf-8").splitlines() if line and line[0].isdigit()]
    assert len(rows) == 9  # one level per I/J column


def test_uber_builder_rejects_zero_vertical_spacing(tmp_path: Path, monkeypatch, mini_facies_config_path: Path):
    grdecl_dir = tmp_path / "grdecl"
    write_grdecls(grdecl_dir, ["model.grdecl"])
    with pytest.raises(ValueError, match="spacing"):
        run_main(monkeypatch, uber_builder, ["--grdecl-dir", str(grdecl_dir), "--output-dir", str(tmp_path / "01"), "--property", "FACIES", "--facies-config", str(mini_facies_config_path), "--vertical-spacing", "0"])
