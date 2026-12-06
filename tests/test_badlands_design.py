import xml.etree.ElementTree as ET

import h5py
import numpy as np
import pytest

from badlands_calibration import sample_xy, strat_axes, well_trace
from badlands_design import composite_curve
from badlands_fsm import prepare_run


def test_geologic_age_curve_with_cycle():
    curve, baseline = composite_curve(
        12,
        2e6,
        3,
        np.array([[10, 0], [12, 20]]),
        [{"period_yr": 1e6, "amplitude_m": 2, "phase_deg": 90}],
    )
    np.testing.assert_allclose(curve[[0, -1]], [[0, 25], [2e6, 5]])
    np.testing.assert_allclose(baseline[[0, -1]], [23, 3])
    with pytest.raises(ValueError, match="covers"):
        composite_curve(13, 2e6, 0, np.array([[10, 0], [12, 20]]), [])


def test_native_forcing_alignment_and_atomic_validation(tmp_path):
    settings = dict(
        nx=3,
        ny=3,
        duration_years=100,
        output_interval_years=50,
        layer_interval_years=25,
    )
    design = dict(
        curve=[[0, 0], [100, 2]],
        events=[dict(start_yr=0, end_yr=100, rate=np.arange(9) / 100)],
        classes=[
            dict(name="Sand", density_kg_m3=2650, erodibility=1e-6, thickness_m=10)
        ],
        active_m=1.0,
        sources=[
            {
                "class": "Sand",
                "x_m": 500,
                "y_m": 500,
                "start_yr": 0,
                "end_yr": 100,
                "load_Mt_yr": 0.001,
                "water_m3_yr": 2000,
            }
        ],
        metadata={"dem_source": "generated"},
    )
    path = tmp_path / "good"
    xml = ET.parse(prepare_run(path, settings, design=design))
    np.testing.assert_allclose(
        np.loadtxt(path / xml.findtext("tectonic/disp/dfile")), -np.arange(9)
    )
    np.testing.assert_allclose(
        np.loadtxt(path / xml.findtext("sea/curve")), design["curve"]
    )
    assert xml.findtext("rivers/river/rck") == "0"
    assert xml.findtext("erocoeffs/rockero/erorock") == "1e-06"
    design["events"] *= 2
    with pytest.raises(ValueError, match="overlap"):
        prepare_run(tmp_path / "bad", settings, design=design)
    assert not (tmp_path / "bad").exists()


def test_calibration_spatial_ties_and_datum(stratal_snapshot):
    with h5py.File(stratal_snapshot) as h:
        axes = strat_axes(h)
        x, y, _ = axes
        xx, yy = np.meshgrid(x, y)
        np.testing.assert_allclose(
            sample_xy(x, y, xx + yy, [50, 200, 201], [25, 200, 0]), [75, 400, np.nan]
        )
        depth = np.array([95, 105, 115, 135])
        kwargs = dict(
            h=h,
            axes=axes,
            x=50,
            y=50,
            datum=100,
            depth=depth,
            shallow=30,
            responses=[8, 4, 1],
        )
        np.testing.assert_allclose(
            well_trace(**kwargs, property_name="Porosity"), [np.nan, 0.3, 0.2, np.nan]
        )
        np.testing.assert_allclose(
            well_trace(**kwargs, property_name="Environmental facies"),
            [np.nan, 4, 1, np.nan],
        )

def test_mixed_flood_forcing_survives_native_xml_and_sequence_split(tmp_path):
    import pandas as pd
    from badlands_supply import mixed_sources

    classes = [dict(name=name, density_kg_m3=density, erodibility=1e-6, thickness_m=1., grain_mm=.1)
               for name, density in [("Sand", 2500.), ("Mud", 2000.)]]
    row = {"inlet":"West", "start_yr":5., "end_yr":93., "x_m":500., "y_m":500.,
           "water_m3_s":1., "load_Mt_yr":.01, "Sand (%)":70., "Mud (%)":30.}
    with pytest.raises(ValueError, match="100%"):
        mixed_sources([{**row, "Mud (%)":40.}], classes)
    design = dict(curve=[[0.,0.],[100.,0.]], events=[], sources=mixed_sources([row],classes),
                  classes=classes, active_m=1., metadata={"dem_source":"generated"},
                  transport_regime=dict(period_yr=40.,event_fraction=.25,water_fraction=.5,load_fraction=.75,class_load_fractions={'Sand':.9,'Mud':.4}),
                  sequence_bounds=[(10.,"Middle")])
    settings = dict(nx=3, ny=3, duration_years=100., layer_interval_years=25., output_interval_years=50.,
                    stream_power_m=.75, stream_power_n=1.2, alluvial_slope=.001, alluvial_fill=.5)
    xml = ET.parse(prepare_run(tmp_path/"case", settings, design=design))
    assert xml.findtext("sp_law/m") == "0.75"
    assert xml.findtext("sp_law/slp_cr") == "0.001"
    assert xml.findtext("sp_law/perc_dep") == "0.5"
    r = xml.findall("rivers/river")
    assert len(r) == 12
    def integrate(column):
        return sum((float(a.findtext("rend"))-float(a.findtext("rstart")))*float(a.findtext(column)) for a in r)
    assert integrate("rQw") == pytest.approx(88*31557600.)
    assert integrate("rQs") == pytest.approx(.88)
    budget = pd.read_csv(tmp_path/"case/river_supply_budget.csv")
    assert budget.mass_Mt.sum() == pytest.approx(.88)
    assert budget.water_m3.sum() == pytest.approx(integrate("rQw"))
    assert budget[budget.interval=="Base → Middle"].mass_Mt.sum() == pytest.approx(.15)
    assert budget[budget.sediment=="Sand"].solid_km3.sum() == pytest.approx(.88*.7/2500)
    assert budget[(budget.sediment=="Mud") & (budget.phase=="Flood")].mass_Mt.sum() == pytest.approx(.88*.3*.4)
