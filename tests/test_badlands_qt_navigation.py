"""Native Qt regression tests for editing prepared run objects across workflow sections."""
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from PySide6 import QtWidgets as W
from badlands_fsm import prepare_run


def test_prepared_run_drafts_survive_section_navigation(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "standalone"))
    from badlands_navigation import PreparedInputs, editable

    app = W.QApplication.instance() or W.QApplication([])
    folder = tmp_path / "draft"
    prepare_run(folder, {"nx": 5, "ny": 5})
    editor = PreparedInputs()
    editor.load(folder, 1, True)
    def field(name):
        return next(widget for element, widget in editor.fields if element.tag == name)
    field("maxdt").setText("10")
    editor.load(folder, 2, True)
    field("rval").setText("0.75")
    editor.commit()
    editor.load(folder, 1, True)
    assert field("maxdt").text() == "10"
    editor.commit()
    tree = ET.parse(folder / "model.xml")
    assert float(tree.findtext("time/maxdt")) == 10
    assert float(tree.findtext("precipitation/rain/rval")) == 0.75
    (folder/"output").mkdir()
    assert not editable(folder)
    with pytest.raises(ValueError,match="started"):
        editor.commit()
    editor.close()
