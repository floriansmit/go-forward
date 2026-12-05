import xml.etree.ElementTree as ET

import h5py
import pandas as pd
import pytest

from badlands_calibration import strat_axes
from badlands_fsm import prepare_run
from badlands_markers import correlate, marker_ages


def test_marker_depths_and_unresolved_picks(stratal_snapshot):
    with h5py.File(stratal_snapshot, "r+") as h:
        h["layThick"][0, 0] = 0
        ages = marker_ages(
            [
                {"marker": "M", "age_Ma": 1.5},
                {"marker": "N", "age_Ma": 1.4},
                {"marker": "Y", "age_Ma": 0.5},
            ],
            2,
            0,
        )
        cols = ["well", "marker", "x_m", "y_m", "depth_m"]
        picks = pd.DataFrame(
            [
                ["a", "M", 150, 150, 108],
                ["b", "M", 20, 20, 105],
                ["c", "M", 310, 20, 90],
                ["d", "N", 150, 150, 108],
                ["e", "Y", 150, 150, 108],
            ],
            columns=cols,
        )
        table = correlate(h, strat_axes(h), ages, picks, 2, 500000, 100)
        assert table.status.tolist() == [
            "Matched",
            "No preserved layer",
            "Outside grid",
            "Between recorded boundaries",
            "Outside snapshot age range",
        ]
        assert table.residual_m[0] == 2
        snapped = correlate(
            h, strat_axes(h), ages, picks.iloc[[3]], 2, 500000, 100, True
        )
        assert snapped.boundary_Ma[0] == 1.5
        assert snapped.age_Ma[0] == 1.4


def test_bulk_supply_and_mixed_wave_climate(tmp_path):
    settings = dict(
        nx=11,
        ny=11,
        duration_years=100,
        output_interval_years=50,
        layer_interval_years=25,
    )
    wave = dict(
        start_yr=0, end_yr=100, height_m=1.0, direction_deg=0, activity_pct=60.0
    )
    design = dict(
        metadata={"dem_source": "generated"},
        classes=[],
        curve=[[0, 0], [100, 0]],
        events=[],
        sources=[
            dict(
                inlet="Delta",
                x_m=1500,
                y_m=1500,
                start_yr=0,
                end_yr=100,
                water_m3_yr=100000,
                load_Mt_yr=0.0001,
            )
        ],
        waves=dict(
            interval=25.0,
            spacing=500.0,
            d50_mm=0.1,
            base_m=20.0,
            events=[wave, {**wave, "activity_pct": 40.0, "direction_deg": 90}],
        ),
    )
    xml = ET.parse(prepare_run(tmp_path / "ok", settings, design=design))
    assert xml.findtext("waveglobal/events") == "1"
    assert xml.findtext("wave/climNb") == "2"
    assert list(map(float, [n.text for n in xml.findall("wave/climate/perc")])) == [
        0.6,
        0.4,
    ]
    assert (
        xml.findtext("rivers/river/rck") == "0"
        and float(xml.findtext("rivers/river/rhoS")) == 2650
    )
    design["waves"]["events"][0]["activity_pct"] = 65
    with pytest.raises(ValueError, match="100%"):
        prepare_run(tmp_path / "invalid", settings, design=design)
