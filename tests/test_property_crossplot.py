"""Cross-plots must compare identical cells, with honest filters and counts."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from property_crossplot import cell_frame, filter_frame, linked_property


def test_active_identity_and_real_zero():
    active = np.array([[[True, False], [True, True]]])
    frame = cell_frame(
        active,
        {
            "WATER": np.array([[[0, 500], [-999, 100]]]),
            "BATHYMETRY": np.array([[[0, 50], [4, 10]]]),
        },
    )
    assert frame.CellIndex.tolist() == [0, 2, 3]
    assert frame.I.tolist() == [1, 1, 2]
    assert frame.J.tolist() == [1, 2, 2]
    clean = filter_frame(frame, "WATER", "BATHYMETRY", bounds={"BATHYMETRY": (0, 10)})
    assert clean.CellIndex.tolist() == [0, 3]
    assert filter_frame(
        frame, "WATER", "BATHYMETRY", log_axes=["WATER"]
    ).CellIndex.tolist() == [3]


def test_result_join_is_cell_index_not_row_order():
    table = pd.DataFrame(
        {"CellIndex": [3, 0, 3, 1.5, -1, 8], "PORO": [0.2, 0, 0.2, 99, 99, 99]}
    )
    result = linked_property(table, "PORO", (1, 2, 2)).ravel()
    assert result[0] == 0
    assert result[3] == 0.2
    assert np.isnan(result[1:3]).all()
    table.loc[2, "PORO"] = 0.4
    with pytest.raises(ValueError, match="conflicting"):
        linked_property(table, "PORO", (1, 2, 2))


def crossplot_app():
    import numpy as np
    from property_crossplot import cell_frame, render_crossplot

    props = {
        "FACIES": np.array([[[4, 5, 6, 6]]]),
        "WATER": np.array([[[0, 80, 150, 200]]]),
        "BATHYMETRY": np.array([[[2, 8, 5, 15]]]),
    }
    render_crossplot(
        list(props),
        lambda wanted: cell_frame(
            np.ones((1, 1, 4), dtype=bool), {n: props[n] for n in wanted}
        ),
        "test",
        palette_reader=dict,
        facies_label=lambda c: str(c),
        default_colour=lambda pos: ["red", "blue", "green"][pos],
    )


def test_crossplot_controls_filter_the_full_population():
    app = AppTest.from_function(crossplot_app).run()
    assert not app.exception
    assert any("4 of 4" in c.value for c in app.caption)
    app.checkbox(key="test_thresholds").check().run()
    assert not app.exception
    assert app.number_input(key="test_xline_WATER").value == 100.0
    app.selectbox(key="test_filter").set_value("BATHYMETRY").run()
    app.number_input(key="test_max_BATHYMETRY").set_value(10.0).run()
    assert not app.exception
    assert any("3 of 4" in c.value for c in app.caption)
    assert app.dataframe[0].value["Cells"].sum() == 3
    app.selectbox(key="test_xs").set_value("Logarithmic").run()
    assert any("2 of 4" in c.value for c in app.caption)
    app.selectbox(key="test_xs").set_value("Signed log").run()
    assert any("3 of 4" in c.value for c in app.caption)
    app.multiselect(key="test_facies").set_value([]).run()
    assert not app.exception
    assert any("No cells match" in c.value for c in app.info)
