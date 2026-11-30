"""RESQML identity, unit, ordering, horizon and batch handoff checks."""

import itertools
import json
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from xml.etree import ElementTree as ET

import h5py
import numpy as np
import pytest
from compress_grdecl import compress
from convert_resqml_to_grdecl import convert
from depth_preprocessing import (
    catalogue,
    default_grid_indices,
    discover_packages,
    export_batch,
    export_names,
    fit_depth,
    horizon_depth_order,
    install_batch,
    prepare_batch,
    read_horizon,
    read_resqml,
    sample_horizon,
    simulation_number,
    validate_companions,
)
from grdecl_mesh import load_grid, load_property
from streamlit.testing.v1 import AppTest


@pytest.fixture
def package(tmp_path):
    ns = "urn:test"

    def element(parent, name, value=None):
        e = ET.SubElement(parent, "{" + ns + "}" + name)
        if value is not None:
            e.text = str(value)
        return e

    def obj(kind, uuid):
        return ET.Element("{" + ns + "}" + kind, uuid=uuid)

    crs = obj("LocalDepth3dCrs", "crs")
    for name, value in {
        "ProjectedUom": "ft",
        "VerticalUom": "ft",
        "XOffset": 0,
        "YOffset": 0,
        "ZOffset": 0,
        "ArealRotation": 0,
        "ProjectedAxisOrder": "easting northing",
        "ZIncreasingDownward": "true",
    }.items():
        element(crs, name, value)
    proxy = obj("EpcExternalPartReference", "proxy")
    grid = obj("IjkGridRepresentation", "grid")
    element(element(grid, "Citation"), "Title", "Grid 2 layers")
    for n, v in [("Ni", 2), ("Nj", 2), ("Nk", 2)]:
        element(grid, n, v)
    geo = element(grid, "Geometry")
    element(element(geo, "LocalCrs"), "UUID", "crs")
    element(element(geo, "PillarGeometryIsDefined"), "Value", "true")
    element(element(geo, "CellGeometryIsDefined"), "Value", "true")
    coords = element(element(geo, "Points"), "Coordinates")
    element(coords, "PathInHdfFile", "/points")
    element(element(coords, "HdfProxy"), "UUID", "proxy")
    props = []
    for title, uuid in [("Facies", "facies"), ("Porosity", "poro")]:
        r = obj("DiscreteProperty" if title == "Facies" else "ContinuousProperty", uuid)
        element(element(r, "Citation"), "Title", title)
        element(r, "IndexableElement", "cells")
        element(r, "Count", 1)
        element(element(r, "SupportingRepresentation"), "UUID", "grid")
        v = element(element(r, "PatchOfValues"), "Values")
        element(v, "NullValue", 2147483646)
        v = element(v, "Values")
        element(v, "PathInHdfFile", "/" + uuid)
        element(element(v, "HdfProxy"), "UUID", "proxy")
        props.append(r)
    epc = tmp_path / "model.epc"
    with zipfile.ZipFile(epc, "w") as z:
        for r in [crs, proxy, grid, *props]:
            z.writestr(
                "obj_" + r.tag.split("}")[-1] + "_" + r.attrib["uuid"] + ".xml",
                ET.tostring(r),
            )
        z.writestr(
            "_rels/obj_EpcExternalPartReference_proxy.xml.rels",
            '<Relationships><Relationship Target="model.h5" TargetMode="External"/></Relationships>',
        )
    points = np.zeros((3, 3, 3, 3))
    x, y = np.meshgrid([0.0, 100, 200], [0.0, 100, 200])
    for k, depth in enumerate([1100.0, 1025.0, 1000.0]):
        points[k, ..., 0] = x / 0.3048
        points[k, ..., 1] = y / 0.3048
        points[k, ..., 2] = depth / 0.3048
    with h5py.File(tmp_path / "model.h5", "w") as h:
        h["points"] = points.reshape(3, 9, 3)
        h["facies"] = np.arange(1, 9, dtype=np.int32)
        h["poro"] = np.arange(8) / 100 + 0.1
    return epc


@pytest.fixture
def horizons(tmp_path):
    top = tmp_path / "top.xyz"
    base = tmp_path / "base.xyz"
    np.savetxt(top, [[0, 0, 2000], [200, 0, 2100], [0, 200, 2200], [200, 200, 2300]])
    np.savetxt(base, [[0, 0, 2100], [200, 0, 2300], [0, 200, 2400], [200, 200, 2600]])
    return top, base


def test_resqml_matches_properties_and_converts_feet(package):
    rows = catalogue(package)
    assert len(rows) == 1
    nodes, props, active, metadata = read_resqml(rows[0])
    np.testing.assert_allclose(nodes[:, 0, 0, 2], [1000, 1025, 1100])
    np.testing.assert_allclose(nodes[0, -1, -1, :2], [200, 200])
    np.testing.assert_array_equal(props["FACIES"][0], [[5, 6], [7, 8]])
    np.testing.assert_allclose(props["POROSITY"][0], [[0.14, 0.15], [0.16, 0.17]])
    assert active.all() and metadata["k_reversed"]


def test_fit_preserves_fractional_layer_thickness(package, horizons, tmp_path):
    row = catalogue(package)[0]
    nodes, _, _, _ = read_resqml(row)
    top, base = (
        sample_horizon(read_horizon(path), nodes[0, ..., :2]) for path in horizons
    )
    fitted = fit_depth(nodes, top, base)
    np.testing.assert_allclose(fitted[1, ..., 2], top + 0.25 * (base - top))
    np.testing.assert_array_equal(fitted[..., :2], nodes[..., :2])
    manifest = prepare_batch([row], *horizons, tmp_path / "batch")
    original = load_grid(manifest["models"][0]["original"])
    shifted = load_grid(manifest["models"][0]["fitted"])
    np.testing.assert_array_equal(
        load_property(manifest["models"][0]["original"], "FACIES", original.shape),
        load_property(manifest["models"][0]["fitted"], "FACIES", shifted.shape),
    )
    np.testing.assert_allclose(shifted.corners[0, 0, 0, 0], [0, 0, 2000])
    source = tmp_path / "source"
    paths = install_batch(manifest, source)
    assert len(paths) == 1 and Path(paths[0]).exists()
    with pytest.raises(ValueError, match="already exists"):
        install_batch(manifest, source)
    assert json.loads((tmp_path / "batch/manifest.json").read_text())["models"][0][
        "shape"
    ] == [2, 2, 2]


def test_zmap_north_to_south_column_order_and_holes(tmp_path):
    path = tmp_path / "top.dat"
    path.write_text(
        "!test\n@Test,GRID,2\n12,1e30,,7,1\n2,2,0,100,0,100\n0,0,0\n@\n"
        + "".join(f"{v:12.3f}" for v in [1000, 1100, 1200, 1300])
        + "\n"
    )
    h = read_horizon(path)
    np.testing.assert_allclose(
        sample_horizon(h, np.array([[0, 100], [100, 0], [50, 50]])), [1000, 1300, 1150]
    )
    h["z"][0, 0] = np.nan
    with pytest.raises(ValueError, match="missing depth"):
        sample_horizon(h, np.array([[0, 0]]))


def test_missing_companion_and_bad_coverage_fail_without_install(
    package, horizons, tmp_path
):
    row = catalogue(package)[0]
    top, base = horizons
    np.savetxt(top, [[0, 0, 1], [1, 0, 1], [0, 1, 1]])
    with pytest.raises(ValueError, match="missing depth"):
        prepare_batch([row], top, base, tmp_path / "failed")
    assert not (tmp_path / "failed/manifest.json").exists()
    (package.parent / "model.h5").rename(package.parent / "elsewhere.h5")
    with pytest.raises(ValueError, match="missing matching HDF"):
        read_resqml(row)


def test_bulk_packages_install_together(package, horizons, tmp_path):
    second = package.with_name("second.epc")
    second.write_bytes(package.read_bytes())
    rows = catalogue(package) + catalogue(second)
    updates = []
    manifest = prepare_batch(
        rows,
        *horizons,
        tmp_path / "bulk",
        progress=lambda value, message: updates.append((value, message)),
    )
    assert updates[0][0] == 0 and updates[-1][0] == 1
    assert all(a[0] <= b[0] for a, b in itertools.pairwise(updates))
    assert any("reading HDF" in message for _, message in updates)
    assert manifest["models"][0]["source_depth_unit"] == "ft"
    assert manifest["models"][0]["geometry_unit"] == "m"
    assert len(manifest["models"]) == 2
    source = tmp_path / "source"
    paths = install_batch(manifest, source)
    assert len(paths) == 2
    assert len(list(source.glob("*.GRDECL"))) == 2


def test_local_folder_discovers_pairs_without_copying(package):
    second = package.with_name("second.epc")
    second.write_bytes(package.read_bytes())
    before = set(package.parent.iterdir())
    updates = []
    assert discover_packages(
        package.parent, progress=lambda value, message: updates.append((value, message))
    ) == [
        str(package.resolve()),
        str(second.resolve()),
    ]
    assert updates[0][0] == 0 and updates[-1][0] == 1
    assert "2 EPC/HDF packages validated" in updates[-1][1]
    assert set(package.parent.iterdir()) == before
    (package.parent / "model.h5").unlink()
    with pytest.raises(ValueError, match="missing matching HDF"):
        discover_packages(package.parent)


def test_invalid_targets_inclined_and_pinched_layers(package):
    nodes, _, _, _ = read_resqml(catalogue(package)[0])
    with pytest.raises(ValueError, match="Base must"):
        fit_depth(nodes, np.ones((3, 3)) * 100, np.ones((3, 3)) * 90)
    inclined = nodes.copy()
    inclined[1, ..., 0] += 1
    with pytest.raises(ValueError, match="vertical pillars"):
        fit_depth(inclined, np.zeros((3, 3)), np.ones((3, 3)))
    nodes[1, ..., 2] = nodes[0, ..., 2]
    fitted = fit_depth(nodes, np.zeros((3, 3)), np.ones((3, 3)))
    np.testing.assert_array_equal(fitted[0, ..., 2], fitted[1, ..., 2])


@pytest.mark.parametrize(
    "profile,suffix",
    [
        ("Siliciclastics", "siliciclastics"),
        ("Carbonates", "carbonates"),
        ("MVP", "mvp"),
    ],
)
def test_preprocessing_workflow_fit_preview_and_install(
    package, horizons, tmp_path, monkeypatch, profile, suffix
):
    import tkinter
    from tkinter import filedialog

    roots = []

    def fake_window():
        window = MagicMock()
        roots.append(window)
        return window

    monkeypatch.setattr(tkinter, "Tk", fake_window)
    picker = MagicMock(side_effect=[str(package.parent), ""])
    monkeypatch.setattr(filedialog, "askdirectory", picker)
    horizon_picker = MagicMock(side_effect=[tuple(str(p) for p in horizons), ()])
    monkeypatch.setattr(filedialog, "askopenfilenames", horizon_picker)
    monkeypatch.delitem(sys.modules, "grid_plot", raising=False)
    data = tmp_path / "workspace"
    project = data / ("Depth_" + suffix)
    work = project / "Pre-processing"
    work.mkdir(parents=True)
    (project / "project_config.json").write_text(
        json.dumps({"workflow_profile": profile}), encoding="utf-8"
    )
    (work / "inputs.json").write_text(
        json.dumps({"epc": [str(package)], "horizons": [str(p) for p in horizons]}),
        encoding="utf-8",
    )
    if profile == "MVP":
        failed = tmp_path / "failed_upload" / "incomplete.epc"
        failed.parent.mkdir()
        failed.write_bytes(package.read_bytes())
        registry = json.loads((work / "inputs.json").read_text())
        registry["epc"].insert(0, str(failed))
        (work / "inputs.json").write_text(json.dumps(registry), encoding="utf-8")
    monkeypatch.setenv("GO_FORWARD_DATA_ROOT", str(data))
    monkeypatch.setenv("GO_FORWARD_RUNTIME_HOME", str(tmp_path / "runtime"))
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "dashboard/streamlit_app.py"),
        default_timeout=90,
    ).run()
    assert not app.exception
    assert app.tabs[0].label == "Pre-processing"
    assert not app.error, [e.value for e in app.error]
    next(c for c in app.checkbox if c.label == "Show property cross-plot").check().run()
    assert not app.exception and not app.error
    assert any(s.label == "X property" for s in app.selectbox)
    assert any("available active cells" in c.value for c in app.caption)
    next(c for c in app.checkbox if c.label == "Show property cross-plot").uncheck().run()
    if profile == "MVP":
        assert any(
            "1 incomplete or unreadable packages skipped" in w.value
            for w in app.warning
        )
    browse = next(b for b in app.button if b.label == "Browse...")
    browse.click().run()
    assert not app.exception
    assert next(
        t for t in app.text_input if t.label == "Local RESQML folder"
    ).value == str(package.parent)
    assert not next(b for b in app.button if b.label == "Load RESQML folder").disabled
    next(b for b in app.button if b.label == "Browse...").click().run()
    assert next(
        t for t in app.text_input if t.label == "Local RESQML folder"
    ).value == str(package.parent)
    assert picker.call_args.kwargs["mustexist"]
    next(b for b in app.button if b.label == "Browse horizon files...").click().run()
    assert not app.exception
    assert not next(
        b for b in app.button if b.label == "Add selected horizons"
    ).disabled
    next(b for b in app.button if b.label == "Add selected horizons").click().run()
    assert not app.exception and not app.error
    saved = json.loads((work / "inputs.json").read_text())
    assert saved["horizons"] == [str(p) for p in horizons]
    assert horizon_picker.call_args.kwargs["filetypes"][0][0] == "Depth horizons"
    next(b for b in app.button if b.label == "Browse horizon files...").click().run()
    assert not next(
        b for b in app.button if b.label == "Add selected horizons"
    ).disabled
    for window in roots:
        window.destroy.assert_called_once()
    top_selector = next(
        s for s in app.selectbox if s.label == "Present-day top horizon"
    )
    base_selector = next(
        s for s in app.selectbox if s.label == "Present-day base horizon"
    )
    assert top_selector.value == str(horizons[0]) and top_selector.disabled
    assert base_selector.value == str(horizons[1]) and base_selector.disabled
    next(
        b for b in app.button if b.label == "Fit selected grids and preview"
    ).click().run()
    assert not app.exception and not app.error
    assert any(
        s.value == "Depositional and present-day comparison" for s in app.subheader
    )
    assert not list((project / "original_grdecl").glob("*present_day.GRDECL"))
    next(t for t in app.text_input if t.label == "Grid base name").set_value(
        "Gassum"
    ).run()
    assert not app.exception and not app.error
    destination = tmp_path / "portal"
    destination.mkdir()
    picker.side_effect = [str(destination)]
    next(b for b in app.button if b.label == "Browse export folder...").click().run()
    assert next(
        t for t in app.text_input if t.label == "Export destination folder"
    ).value == str(destination)
    next(
        b for b in app.button if b.label == "Export present-day grids to folder"
    ).click().run()
    assert not app.exception and not app.error
    archive_path = next(destination.glob("*/Gassum.zip"))
    with zipfile.ZipFile(archive_path) as archive:
        assert archive.namelist() == ["Gassum_sim_1.GRDECL"]
        expected_bytes = archive.read("Gassum_sim_1.GRDECL")
    next(r for r in app.radio if r.label == "Export format").set_value(
        "GRDECL files (uncompressed)"
    ).run()
    next(
        b for b in app.button if b.label == "Export present-day grids to folder"
    ).click().run()
    assert not app.exception and not app.error
    plain_path = next(destination.glob("*/Gassum_sim_1.GRDECL"))
    assert plain_path.read_bytes() == expected_bytes
    assert not list(plain_path.parent.glob("*.zip"))
    assert json.loads((plain_path.parent / "export_manifest.json").read_text())[
        "export"
    ]["archive_format"] == "none"
    assert not list((project / "original_grdecl").glob("Gassum_sim_*.GRDECL"))
    next(
        b for b in app.button if b.label == "Use present-day grids in workflow"
    ).click().run()
    assert not app.exception and not app.error
    installed = list((project / "original_grdecl").glob("Gassum_sim_*.GRDECL"))
    assert len(installed) == 1
    grid = load_grid(installed[0])
    np.testing.assert_allclose(grid.corners[0, 0, 0, 0, 2], 2000)
    # New imports select the fullest grid in each package instead of retaining
    # indices from the previous inventory.
    second = package.with_name("second.epc")
    second.write_bytes(package.read_bytes())
    saved["epc"] = [str(package), str(second)]
    (work / "inputs.json").write_text(json.dumps(saved), encoding="utf-8")
    app.run()
    assert not app.exception and not app.error
    assert len(next(m for m in app.multiselect if m.label == "Grids to fit").value) == 2


def test_renamed_companion_verified_and_wrong_pair_rejected(package):
    renamed = package.with_name("36.epc")
    package.rename(renamed)
    package.with_suffix(".h5").rename(renamed.with_suffix(".h5"))
    rows = catalogue(renamed)
    validate_companions(rows)
    assert rows[0]["proxies"]["proxy"] == str(renamed.with_suffix(".h5"))
    assert rows[0]["hdf_reference_fixes"]["proxy"]["declared"].endswith("model.h5")
    validate_companions(rows)
    assert rows[0]["declared_proxies"]["proxy"].endswith("model.h5")
    assert read_resqml(rows[0])[0].shape == (3, 3, 3, 3)
    with h5py.File(renamed.with_suffix(".h5"), "a") as hdf:
        del hdf["poro"]
    with pytest.raises(ValueError, match="No unique"):
        validate_companions(rows)


def test_horizon_order_uses_positive_down_depth(package, horizons, tmp_path):
    xy = read_resqml(catalogue(package)[0])[0][0, ..., :2]
    top, base, stats = horizon_depth_order(list(reversed(horizons)), xy=xy)
    assert (top, base) == tuple(map(str, horizons))
    assert stats[0]["Median depth (m)"] < stats[1]["Median depth (m)"]
    elevations = []
    for index, path in enumerate(horizons):
        values = np.loadtxt(path)
        values[:, 2] *= -1
        target = tmp_path / f"elevation{index}.xyz"
        np.savetxt(target, values)
        elevations.append(target)
    assert horizon_depth_order(elevations[::-1], positive_down=False, xy=xy)[
        :2
    ] == tuple(map(str, elevations))
    crossing = np.loadtxt(horizons[1])
    crossing[0, 2] = 1900
    np.savetxt(horizons[1], crossing)
    with pytest.raises(ValueError, match="cross or touch"):
        horizon_depth_order(horizons, xy=xy)


def test_named_install_preserves_simulation_numbers(package, horizons, tmp_path):
    manifest = prepare_batch(catalogue(package), *horizons, tmp_path / "batch")
    manifest["models"][0]["source_epc"] = "36.epc"
    assert export_names(manifest, "name") == ["name_sim_36.GRDECL"]
    paths = install_batch(manifest, tmp_path / "source", name_prefix="name")
    assert Path(paths[0]).name == "name_sim_36.GRDECL"
    with pytest.raises(ValueError, match="invalid filename"):
        export_names(manifest, "../escape")


def test_all_references_validated_before_writing(package, horizons, tmp_path):
    rows = catalogue(package)
    rows.append({**rows[0], "path": "/absent"})
    output = tmp_path / "batch"
    with pytest.raises(ValueError, match="required dataset"):
        prepare_batch(rows, *horizons, output)
    assert not output.exists()


def test_renamed_pair_resolves_by_all_dataset_ids(package):
    renamed = package.with_name("36.epc")
    package.rename(renamed)
    companion = package.with_suffix(".h5")
    resolved = companion.with_name("36.h5")
    companion.rename(resolved)
    # A different file can exist at the stale stored reference.
    with h5py.File(companion, "w") as hdf:
        hdf["unrelated"] = [1]
    rows = catalogue(renamed)
    validate_companions(rows)
    assert rows[0]["proxies"]["proxy"] == str(resolved)
    assert rows[0]["hdf_reference_fixes"]["proxy"]["declared"] == str(companion)
    read_resqml(rows[0])
    assert rows[0]["hdf_reference_fixes"]["proxy"]["declared"] == str(companion)
    # Matching geometry alone is insufficient if a property is missing.
    with h5py.File(resolved, "a") as hdf:
        del hdf["poro"]
    with pytest.raises(ValueError, match="No unique"):
        validate_companions(catalogue(renamed))


@pytest.mark.parametrize(
    "title, expected",
    [
        ("StratGrid_Simu_36_88", 36),
        ("Simulation 007", 7),
        ("model_SIM-2", 2),
        ("simulation3_snapshot", 3),
        ("simple_99", 999),
    ],
)
def test_title_simulation_number_takes_precedence(title, expected):
    assert simulation_number({"title": title, "source_epc": "999.epc"}) == expected


def test_default_selection_includes_all_bulk_simulations():
    rows = [
        {
            "epc": "bulk.epc",
            "title": f"StratGrid_Simu_{sim}_{k - 1}",
            "shape": [k, 2, 2],
        }
        for sim, k in [(2, 4), (1, 89), (2, 89), (1, 4)]
    ]
    assert default_grid_indices(rows) == [2, 1]
    models = [{**rows[i], "source_epc": "999.epc"} for i in default_grid_indices(rows)]
    assert export_names({"models": models}, "name") == [
        "name_sim_2.GRDECL",
        "name_sim_1.GRDECL",
    ]
    models[0]["title"] = "unnumbered grid"
    models[0]["source_epc"] = models[1]["source_epc"] = "bulk.epc"
    with pytest.raises(ValueError, match="Cannot identify simulation"):
        export_names({"models": models}, "name")


def test_bulk_epc_reads_and_fits_multiple_simulations(package, horizons, tmp_path):
    bulk = tmp_path / "bulk.epc"
    with zipfile.ZipFile(package) as source, zipfile.ZipFile(bulk, "w") as target:
        for name in source.namelist():
            payload = source.read(name)
            if name.endswith(".rels"):
                target.writestr(name, payload.replace(b"model.h5", b"bulk.h5"))
                continue
            root = ET.fromstring(payload)
            if not root.tag.endswith(
                ("}IjkGridRepresentation", "}DiscreteProperty", "}ContinuousProperty")
            ):
                target.writestr(name, payload)
                continue
            for sim in (1, 2):
                copy = ET.fromstring(payload)
                copy.attrib["uuid"] += f"_sim{sim}"
                for element in copy.iter():
                    if element.tag.endswith("}PathInHdfFile"):
                        element.text = f"/sim{sim}" + element.text
                    elif element.tag.endswith("}UUID") and element.text == "grid":
                        element.text += f"_sim{sim}"
                if copy.tag.endswith("}IjkGridRepresentation"):
                    copy.find(".//{*}Title").text = f"StratGrid_Simu_{sim}_88"
                target.writestr(
                    name.replace(".xml", f"_sim{sim}.xml"), ET.tostring(copy)
                )
    with (
        h5py.File(package.with_suffix(".h5")) as source,
        h5py.File(bulk.with_suffix(".h5"), "w") as target,
    ):
        for sim in (1, 2):
            group = target.create_group(f"sim{sim}")
            for name in source:
                source.copy(name, group)
    rows = catalogue(bulk)
    assert len(rows) == 2 and len(default_grid_indices(rows)) == 2
    manifest = prepare_batch(rows, *horizons, tmp_path / "bulk-batch")
    assert export_names(manifest, "name") == ["name_sim_1.GRDECL", "name_sim_2.GRDECL"]
    for record in manifest["models"]:
        assert load_grid(record["fitted"]).shape == (2, 2, 2)


@pytest.mark.parametrize("method", ["none", "zip", "tar.xz"])
def test_folder_export_is_lossless_and_preserves_existing_files(
    package, horizons, tmp_path, method
):
    manifest = prepare_batch(catalogue(package), *horizons, tmp_path / "batch")
    original = Path(manifest["models"][0]["fitted"]).read_bytes()
    destination = tmp_path / "portal-export"
    updates = []
    result = export_batch(
        manifest,
        destination,
        "name",
        method,
        progress=lambda value, message: updates.append(value),
    )
    assert result["uncompressed_bytes"] == len(original)
    assert updates[0] == 0 and updates[-1] == 1
    name = "name_sim_1.GRDECL"
    if method == "none":
        actual = (destination / name).read_bytes()
    elif method == "zip":
        with zipfile.ZipFile(result["files"][0]) as archive:
            assert archive.namelist() == [name]
            actual = archive.read(name)
    else:
        with tarfile.open(result["files"][0], "r:xz") as archive:
            assert archive.getnames() == [name]
            actual = archive.extractfile(name).read()
    assert actual == original
    audit = json.loads(
        (destination / "export_manifest.json").read_text(encoding="utf-8")
    )
    assert audit["export"]["models"][0]["filename"] == name
    with pytest.raises(FileExistsError):
        export_batch(manifest, destination, "name", method)
    assert (destination / "export_manifest.json").exists()


def test_folder_export_rolls_back_partial_archive(
    package, horizons, tmp_path, monkeypatch
):
    manifest = prepare_batch(catalogue(package), *horizons, tmp_path / "batch")

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(zipfile.ZipFile, "write", fail)
    destination = tmp_path / "failed-export"
    with pytest.raises(OSError, match="disk full"):
        export_batch(manifest, destination, "name")
    assert not destination.exists()


def standalone_job(package, horizons, tmp_path):
    root = tmp_path / "job with spaces"
    (root / "simulations").mkdir(parents=True)
    (root / "horizons").mkdir()
    for path in [package, package.with_suffix(".h5")]:
        (root / "simulations" / path.name).write_bytes(path.read_bytes())
    for name, path in zip(["z_top.xyz", "a_base.xyz"], horizons):
        (root / "horizons" / name).write_bytes(path.read_bytes())
    return root


def test_standalone_conversion_publishes_only_fitted_grids(package, horizons, tmp_path):
    job = standalone_job(package, horizons, tmp_path)
    manifest = convert(job, "Gassum")
    output = job / "output/grdecl"
    assert {p.name for p in output.iterdir()} == {
        "Gassum_sim_1.GRDECL",
        "manifest.json",
    }
    grid = load_grid(output / "Gassum_sim_1.GRDECL")
    np.testing.assert_allclose(grid.corners[0, 0, 0, 0, 2], 2000)
    assert Path(manifest["models"][0]["fitted"]).is_file()
    assert manifest["models"][0]["original"] is None
    assert manifest["models"][0]["arrays"] is None
    assert Path(manifest["top"]["path"]).name == "z_top.xyz"
    assert not list(output.parent.glob(".depth-fit-*"))
    with pytest.raises(ValueError, match="already exists"):
        convert(job, "Other")


def test_standalone_failed_fit_does_not_publish_outputs(package, horizons, tmp_path):
    job = standalone_job(package, horizons, tmp_path)
    np.savetxt(
        job / "horizons/a_base.xyz",
        [[0, 0, 1000], [200, 0, 3000], [0, 200, 3000], [200, 200, 3000]],
    )
    with pytest.raises(ValueError, match="cross or touch"):
        convert(job, "Gassum")
    assert not (job / "output/grdecl").exists()


@pytest.mark.parametrize("method", ["zip", "tar.xz", "tar"])
def test_standalone_compression_roundtrip(package, horizons, tmp_path, method):
    job = standalone_job(package, horizons, tmp_path)
    convert(job, "Gassum")
    folder = job / "output/grdecl"
    result = compress(folder, method)
    if method == "zip":
        with zipfile.ZipFile(result["path"]) as archive:
            contents = {name: archive.read(name) for name in archive.namelist()}
    else:
        with tarfile.open(result["path"]) as archive:
            contents = {
                member.name: archive.extractfile(member).read()
                for member in archive.getmembers()
            }
    assert set(contents) == {"Gassum_sim_1.GRDECL", "manifest.json"}
    for name, content in contents.items():
        assert content == (folder / name).read_bytes()
    with pytest.raises(ValueError, match="already exists"):
        compress(folder, method)
    assert not list(folder.parent.glob(".compress-*"))


def test_standalone_compression_cleans_up_failed_archive(
    package, horizons, tmp_path, monkeypatch
):
    job = standalone_job(package, horizons, tmp_path)
    convert(job, "Gassum")

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(zipfile.ZipFile, "write", fail)
    with pytest.raises(OSError, match="disk full"):
        compress(job / "output/grdecl")
    assert not (job / "output/grdecl.zip").exists()
    assert not list((job / "output").glob(".compress-*"))


def test_distributed_scripts_run_without_dashboard_or_repository(
    package, horizons, tmp_path
):
    job = standalone_job(package, horizons, tmp_path)
    bundle = tmp_path / "standalone bundle"
    bundle.mkdir()
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    for name in [
        "convert_resqml_to_grdecl.py",
        "compress_grdecl.py",
        "depth_preprocessing.py",
    ]:
        (bundle / name).write_bytes((scripts / name).read_bytes())
    commands = [
        ["convert_resqml_to_grdecl.py", "--project", str(job), "--name", "Example"],
        ["compress_grdecl.py", str(job / "output/grdecl"), "--format", "zip"],
    ]
    for command in commands:
        result = subprocess.run(
            [sys.executable, *command],
            check=False,
            cwd=bundle,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stderr
        assert "Complete:" in result.stdout
    assert (job / "output/grdecl/Example_sim_1.GRDECL").exists()
    assert (job / "output/grdecl.zip").exists()
    result = subprocess.run(
        [
            sys.executable,
            "convert_resqml_to_grdecl.py",
            "--name",
            "Example",
            "--project",
            str(job),
        ],
        check=False,
        cwd=bundle,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 1 and "Output already exists" in result.stderr
