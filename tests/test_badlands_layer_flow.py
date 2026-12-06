from pathlib import Path
from types import SimpleNamespace
import h5py
import numpy as np
from scipy.spatial import cKDTree
from streamlit.testing.v1 import AppTest

from badlands_composition import export_flow
from badlands_layer_flow import (
    FLOW_FIELDS,
    SECONDS_PER_YEAR,
    normalize_inlets,
    record_layer_flow,
)
from badlands_fsm import export_grdecl


def test_time_weighted_native_flow_and_missing_layer(tmp_path):
    xy = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], float)
    thickness = np.ones((4, 3))

    def write(step):
        with h5py.File(tmp_path / f"sed.time{step}.hdf5", "w") as h:
            h["layThick"] = thickness

    strata = SimpleNamespace(
        xyi=xy,
        ids=np.arange(4),
        tree=cKDTree(xy),
        searchpts=4,
        step=0,
        h5file="sed.time",
        folder=tmp_path,
        write_hdf5_stratal=write,
    )

    def compute(dt, ero):
        return dt, None, np.full((4, 2), -ero / 2), None, None

    flow = SimpleNamespace(spl=True, compute_sedflux=compute)
    with record_layer_flow(SimpleNamespace(strata=strata, flow=flow)):
        for dt, q, load, ero in [(1.0, 2.0, 6.0, 0.2), (3.0, 6.0, 2.0, 0.6)]:
            flow.discharge = np.full(4, q * SECONDS_PER_YEAR)
            flow.sedload = np.full(4, load)
            flow.compute_sedflux(dt, ero)
        strata.write_hdf5_stratal(0)
        strata.step = 1
        flow.discharge = np.zeros(4)
        flow.sedload = np.zeros(4)
        flow.compute_sedflux(2.0, 0.0)
        strata.write_hdf5_stratal(1)
    assert flow.compute_sedflux is compute
    props = {}
    export_flow(
        tmp_path / "sed.time1.hdf5", props, thickness, [2, 1, 0], np.arange(4), (2, 2)
    )
    np.testing.assert_allclose(props["BDLQW"], [-1, 0, 5])
    np.testing.assert_allclose(props["BDLQS"], [-1, 0, 3])
    np.testing.assert_allclose(props["BDLERO"], [-1, 0, 0.2])


def test_inlet_volume_independent_of_mesh_area():
    force = SimpleNamespace()

    def assign(t):
        force.rivQw = np.array([0.0, 100.0, 200.0])

    force.getRivers = assign
    area = np.array([0.0, 5.0, 20.0])
    force.rivTime = np.array([[0, 0.25], [0.25, 10]])
    timing = SimpleNamespace(minDT=1, maxDT=4)
    normalize_inlets(SimpleNamespace(force=force, input=timing, FVmesh=SimpleNamespace(control_volumes=area)))
    for t in (0, 1):
        force.getRivers(t)
        assert timing.maxDT == (0.25 if t == 0 else 4)
        assert timing.minDT == (0.25 if t == 0 else 1)
        np.testing.assert_allclose(force.rivQw * area, [0, 100, 200])


def test_dashboard_flow_map_and_rules(tmp_path, stratal_snapshot, monkeypatch):
    with h5py.File(stratal_snapshot, "r+") as h:
        g = h.create_group("fluvialHistory")
        for field in FLOW_FIELDS:
            g[field] = np.ones(h["layThick"].shape)
    grid = tmp_path / "test.grdecl"
    export_grdecl(stratal_snapshot, grid)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "dashboard"))
    script = f"from pathlib import Path\nfrom badlands_result_panel import result_workbench\np=Path({str(grid)!r})\nresult_workbench(p,p.parent,'river')"
    app = AppTest.from_string(script, default_timeout=30).run()
    next(t for t in app.toggle if t.label == "Explore river flow by layer").set_value(
        True
    ).run()
    assert len(app.get("plotly_chart")) == 2
    next(t for t in app.toggle if t.label == "Define discrete facies").set_value(
        True
    ).run()
    next(r for r in app.radio if r.label == "Classification method").set_value(
        "Environment calculator"
    ).run()
    prop = next(p for p in app.selectbox if p.label == "Property")
    assert set(FLOW_FIELDS.values()).issubset(prop.options)
    prop.set_value("BDLQW").run()
    assert not app.exception

def test_selected_histories_use_time_and_deposit_weights(tmp_path):
    xy = np.array([[0,0],[1,0],[0,1],[1,1]], float)
    def write(i):
        with h5py.File(tmp_path/f"sed.time{i}.hdf5","w") as h:
            h["layThick"] = np.ones((4,1))
    strata = SimpleNamespace(xyi=xy,ids=np.arange(4),tree=cKDTree(xy),searchpts=4,step=0,
                             h5file="sed.time",folder=tmp_path,write_hdf5_stratal=write)
    def compute(dt, gross):
        return dt,None,np.zeros((4,1)),np.array([[gross],[gross],[gross],[0.]]),None
    flow = SimpleNamespace(spl=True,compute_sedflux=compute,sedload=np.ones(4))
    model = SimpleNamespace(strata=strata,flow=flow,force=SimpleNamespace(sealevel=0.))
    from badlands_layer_flow import HISTORY_FIELDS
    with record_layer_flow(model, list(HISTORY_FIELDS), 10.):
        for years, z, q, gross in [(1.,-5.,8.,9.),(3.,1.,2.,1.)]:
            model.elevation=np.full(4,z)
            flow.discharge=np.full(4,q*SECONDS_PER_YEAR)
            flow.compute_sedflux(years,gross)
        strata.write_hdf5_stratal(1)
    with h5py.File(tmp_path/"sed.time1.hdf5") as h:
        g=h["fluvialHistory"]
        np.testing.assert_allclose(g["BDLEXPOS"][:],75)
        np.testing.assert_allclose(g["BDLSHAL"][:],25)
        np.testing.assert_allclose(g["BDLQMAX"][:],8)
        np.testing.assert_allclose(g["BDLDEPSH"][:,0],[90,90,90,-1])
