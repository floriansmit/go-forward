import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest


def test_dashboard_geological_inputs_compile_and_travel_with_run(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "dashboard"))
    script = """
from pathlib import Path
from badlands_builder import model_builder
from badlands_fsm import prepare_run
import streamlit as st
name,cfg,dem,design,options=model_builder("web",lambda:{})
if st.button("Save"):
    prepare_run(Path(DEST),cfg,dem,design=design)
"""
    folder = tmp_path / "model"
    app = AppTest.from_string(
        script.replace("DEST", repr(str(folder))), default_timeout=45
    ).run()
    app.file_uploader(key="webmarkerfile").upload("ages.csv", b"marker,age_Ma\nMFS,3\n")
    app.file_uploader(key="websetuppicksfile").upload(
        "picks.csv", b"well,marker,x_m,y_m,depth_m\nA,MFS,2000,3000,54\n"
    )
    app.file_uploader(key="webwells").upload(
        "wells.csv", b"well,x_m,y_m\nA,2000,3000\n"
    )
    app.radio(key="webstructmode").set_value("Dated cumulative maps").run()
    assert not app.exception
    xyz = b"0 0 15\n15000 0 15\n0 15000 15\n15000 15000 15\n"
    app.file_uploader(key="webcumulative").upload("sub.xyz", xyz)
    app.file_uploader(key="webdepthrefs").upload("depth.xyz", xyz)
    app.radio(key="webriverpreset").set_value("River mixtures").run()
    assert not app.exception
    app.selectbox(key="webfootprint0shape").select("Gaussian").run()
    assert not app.exception
    app.toggle(key="webpickriver").set_value(True)
    app.toggle(key="webplace_origin").set_value(True).run()
    assert not app.exception
    next(b for b in app.button if b.label == "Save").click().run()
    assert not app.exception
    meta = json.loads((folder / "settings.json").read_text())["model_builder"]
    assert meta["picks"][0]["marker"] == "MFS"
    assert (folder / meta["depth_grids"][0]["asset"]).read_bytes() == xyz
    assert (folder / "geology/domain_wells.csv").exists()
    assert np.allclose(np.loadtxt(folder / "displacement_1.csv"), -15)
    assert meta["river_intervals"][0]["profile"]["shape"] == "Gaussian"
    rivers = ET.parse(folder / "model.xml").findall("rivers/river")
    assert len({r.findtext("rposX") for r in rivers}) > 1
    assert sum(float(r.findtext("rQw")) for r in rivers) == pytest.approx(31557600.0)
