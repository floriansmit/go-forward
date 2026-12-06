"""Qt workflow navigation, project assets and editors for existing run definitions."""

import json
import math
import hashlib
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from run_badlands_fsm import read_status

ROLE = C.Qt.ItemDataRole.UserRole
EDITOR_PAGES = {
    "Model domain": 0,
    "Simulation parameters": 1,
    "Transport": 2,
    "Sediment classes": 3,
    "Property calculator": 4,
    "Age framework": 5,
    "Structural evolution": 6,
    "Eustasy": 7,
    "Sediment supply": 8,
}
SETUP = [
    "Model domain",
    "Age framework",
    "Sediment classes",
    "Structural evolution",
    "Eustasy",
    "Sediment supply",
    "Transport",
    "Uncertainty and risk",
    "Simulation parameters",
    "Run model",
]
POST = ["Open results", "Calibration", "3D viewer", "Property calculator"]
ICONS = {
    "Model domain": '<path d="m3 7 6-3 6 3 6-3v13l-6 3-6-3-6 3z M9 4v13m6-10v13"/>',
    "Simulation parameters": '<circle cx="12" cy="12" r="8"/><path d="M12 7v5l4 2"/>',
    "Transport": '<path d="M2 9q3-5 7 0t7 0 6 0M2 15q3-5 7 0t7 0 6 0"/>',
    "Sediment classes": '<path d="m3 8 9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5"/>',
    "Property calculator": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8m-8 5h2m4 0h2m-8 4h2m4 0h2"/>',
    "Uncertainty and risk": '<path d="M3 19h18M5 16v-5m5 5V6m5 10V9m5 7V4"/>',
    "Age framework": '<path d="M5 3v18m0-14h14M5 12h10M5 17h13"/>',
    "Structural evolution": '<path d="M3 4h18v16z M8 4v5m6-5v10"/>',
    "Eustasy": '<path d="M2 14q4-14 8-3t8 0l4-5"/>',
    "Sediment supply": '<path d="m3 4 7 8 11 7M14 3l-4 9m11 7-6 1m6-1-2-5"/>',
    "Run model": '<path d="m7 4 13 8-13 8z"/>',
    "Open results": '<path d="M3 18V5h6l2 3h10v3M3 19l3-8h16l-3 8z"/>',
    "Calibration": '<path d="M5 3v18m6-18v18m4-17 4 4-5 4 6 3-4 5"/>',
    "3D viewer": '<path d="m3 7 9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5m-9 5v10"/>',
}
SECTIONS = [
    {"grid"},
    {"time", "strata"},
    {
        "precipitation",
        "creep",
        "sp_law",
        "wave",
        "waveglobal",
        "flexure",
        "sedfluxfunction",
    },
    {"erocoeff", "rocktype", "erocoeffs"},
]
# Scalar controls that can be changed directly without regenerating input maps or budgets.
EDITABLE = {
    "mindt": (0, None),
    "maxdt": (0, None),
    "poro0": (0, 1),
    "poroC": (0, None),
    "rval": (0, None),
    "caerial": (0, None),
    "cmarine": (0, None),
    "erodibility": (0, None),
    "m": (0, None),
    "n": (0, None),
    "position": (None, None),
    "hs": (0, None),
    "dir": (0, 360),
}


LABELS = {
    "grid": "Grid geometry",
    "demfile": "Elevation map",
    "resfactor": "Resolution factor",
    "boundary": "Boundary condition",
    "time": "Simulation schedule",
    "mindt": "Minimum time step (yr)",
    "maxdt": "Maximum time step (yr)",
    "display": "Snapshot interval (yr)",
    "start": "Start time (yr)",
    "end": "End time (yr)",
    "strata": "Stratigraphic layers",
    "stratdx": "Layer grid spacing (m)",
    "laytime": "Layer interval (yr)",
    "poro0": "Initial porosity",
    "poroC": "Compaction coefficient",
    "sea": "Sea level",
    "position": "Datum offset (m)",
    "curve": "Curve file",
    "precipitation": "Rainfall schedule",
    "rain": "Rainfall interval",
    "rval": "Rainfall (m/yr)",
    "tectonic": "Structural evolution",
    "creep": "Diffusive transport",
    "caerial": "Land diffusion",
    "cmarine": "Marine diffusion",
    "sp_law": "Fluvial transport",
    "erodibility": "Stream-power erodibility",
    "rivers": "River sediment supply",
    "rQw": "River discharge",
    "rQs": "Sediment supply",
    "wave": "Wave climate",
    "hs": "Wave height (m)",
    "dir": "Wave direction (°)",
}


def section_icon(label):
    pix = G.QPixmap()
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><g fill="none" stroke="#52aaa5" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICONS[label]}</g></svg>'
    pix.loadFromData(svg.encode(), "SVG")
    return G.QIcon(pix)


def workflow_list(labels):
    widget = W.QListWidget()
    widget.setFrameShape(W.QFrame.Shape.NoFrame)
    widget.setIconSize(C.QSize(22, 22))
    widget.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    for label in labels:
        item = W.QListWidgetItem(section_icon(label), label)
        item.setSizeHint(C.QSize(0, 39))
        widget.addItem(item)
    return widget


def node(parent, label, kind, path=None, expand=False):
    item = W.QTreeWidgetItem(parent, [label])
    item.setData(0, ROLE, (kind, str(path or "")))
    if path:
        item.setToolTip(0, str(path))
    tree = item.treeWidget()
    glyph = {
        "file": "SP_FileIcon",
        "run": "SP_ComputerIcon",
        "study": "SP_FileDialogDetailedView",
    }.get(kind, "SP_DirIcon")
    item.setIcon(0, tree.style().standardIcon(getattr(W.QStyle.StandardPixmap, glyph)))
    if expand:
        item.setChildIndicatorPolicy(
            W.QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator
        )
    return item


def populate_directory(item):
    if item.childCount():
        return
    kind, value = item.data(0, ROLE) or ("", "")
    if kind not in {"dir", "data", "inputs"}:
        return
    folder = Path(value)
    if not folder.is_dir():
        return
    for entry in sorted(
        folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold())
    ):
        if (
            entry.name.startswith(".")
            or entry.name == "__pycache__"
            or entry.is_symlink()
        ):
            continue
        if kind == "data" and (
            entry.name.startswith("FSM ") or entry.name.endswith(".log")
        ):
            continue
        if kind == "inputs" and (
            entry.is_dir()
            or entry.suffix.lower() not in {".xml", ".csv", ".npz", ".json", ".txt"}
        ):
            continue
        node(
            item, entry.name, "dir" if entry.is_dir() else "file", entry, entry.is_dir()
        )
    if not item.childCount():
        item.setChildIndicatorPolicy(
            W.QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicator
        )


def editable(folder):
    return not (
        any(folder.glob("output*"))
        or any(
            (folder / f).exists()
            for f in ("pipeline.lock", "runner.lock", "model_pid.json")
        )
        or read_status(folder).get("status", "prepared") != "prepared"
    )


class PreparedInputs(W.QWidget):
    """Edit actual solver inputs of a prepared run, including old and externally built runs."""

    def __init__(self):
        super().__init__()
        layout = W.QVBoxLayout(self)
        self.note = W.QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.table = W.QTreeWidget()
        self.table.setHeaderLabels(["Input", "Value"])
        self.table.header().setSectionResizeMode(
            0, W.QHeaderView.ResizeMode.ResizeToContents
        )
        layout.addWidget(self.table)
        self.script = W.QPlainTextEdit()
        layout.addWidget(self.script)
        self.save = W.QPushButton("Save changes to run")
        layout.addWidget(self.save, 0, C.Qt.AlignmentFlag.AlignLeft)
        self.fields = []
        self.drafts = {}
        self.folder = None

    def remember(self):
        if self.folder is None or not self.allowed:
            return
        token = (self.folder, self.index)
        if self.index == 4:
            value = self.script.toPlainText()
            dirty = value != self.options.get("calculation_script", "")
        else:
            value = [field.text() for _, field in self.fields]
            dirty = any(
                text.strip() != (element.text or "").strip()
                for text, (element, _) in zip(value, self.fields)
            )
        if dirty:
            self.drafts[token] = (self.signature, value)
        else:
            self.drafts.pop(token, None)

    def load(self, folder, index, can_edit):
        self.remember()
        self.folder = folder
        self.index = index
        self.allowed = can_edit
        self.note.setText(
            folder.name
            + (
                "  ·  Prepared inputs"
                if can_edit
                else "  ·  Copy this run to edit its inputs."
            )
        )
        self.table.clear()
        self.fields = []
        self.table.setVisible(index != 4)
        self.script.setVisible(index == 4)
        self.save.setVisible(can_edit)
        self.path = folder / ("export_settings.json" if index == 4 else "model.xml")
        self.original = self.path.read_bytes() if self.path.is_file() else None
        if index != 4:
            self.xml = ET.ElementTree(ET.fromstring(self.original))
            groups = [
                g
                for g in self.xml.getroot()
                if g.tag in SECTIONS[index]
                or (index == 3 and any(token in g.tag for token in ("ero", "rock")))
            ]
            self.groups = groups
            section_bytes = b"".join(ET.tostring(g) for g in groups)
        else:
            section_bytes = self.original or b""
        self.signature = hashlib.sha256(section_bytes).digest()
        saved = self.drafts.get((folder, index))
        draft = saved[1] if saved and saved[0] == self.signature and can_edit else None
        if draft is not None:
            self.note.setText(folder.name + "  ·  Unsaved changes")
        if index == 4:
            self.options = (
                json.loads(self.original)
                if self.original
                else {"filename": "badlands.grdecl", "facies_codes": [8, 4, 1]}
            )
            self.script.setPlainText(
                draft
                if draft is not None
                else self.options.get("calculation_script", "")
            )
            self.script.setReadOnly(not can_edit)
            return

        def add(parent, element):
            item = W.QTreeWidgetItem(
                parent,
                [
                    LABELS.get(element.tag, element.tag),
                    (element.text or "").strip() if not len(element) else "",
                ],
            )
            item.setToolTip(0, element.tag)
            if can_edit and not len(element) and element.tag in EDITABLE:
                field = W.QLineEdit(item.text(1))
                self.table.setItemWidget(item, 1, field)
                self.fields.append((element, field))
            for child in element:
                add(item, child)

        for group in groups:
            add(self.table, group)
        self.table.expandToDepth(1)
        if draft is not None:
            for (_, field), val in zip(self.fields, draft):
                field.setText(val)
        if not self.table.topLevelItemCount():
            self.note.setText(
                folder.name + "  ·  This run has no inputs in this section."
            )

    def commit(self):
        if not self.allowed or not editable(self.folder):
            raise ValueError("This run has started. Copy it before editing.")
        current = self.path.read_bytes() if self.path.exists() else None
        if current != self.original:
            raise ValueError(
                "The inputs changed on disk. Reopen this section before saving."
            )
        if self.index == 4:
            options = {**self.options, "calculation_script": self.script.toPlainText()}
            payload = json.dumps(options, indent=2).encode()
        else:
            for element, field in self.fields:
                value = float(field.text())
                low, high = EDITABLE[element.tag]
                if (
                    not math.isfinite(value)
                    or (low is not None and value < low)
                    or (high is not None and value > high)
                ):
                    raise ValueError(f"Invalid value for {element.tag}.")
            time = self.xml.find("time")
            steps = {
                e.tag: float(f.text())
                for e, f in self.fields
                if e.tag in {"mindt", "maxdt"}
            }
            if time is not None and not 0 < steps.get(
                "mindt", float(time.findtext("mindt", "1"))
            ) <= steps.get("maxdt", float(time.findtext("maxdt", "1"))):
                raise ValueError(
                    "Minimum step must be positive and at most the maximum step."
                )
            for element, field in self.fields:
                element.text = field.text().strip()
            payload = ET.tostring(
                self.xml.getroot(), encoding="utf-8", xml_declaration=True
            )
        with tempfile.NamedTemporaryFile(dir=self.folder, delete=False) as tmp:
            tmp.write(payload)
        pending = Path(tmp.name)
        try:
            pending.replace(self.path)
        finally:
            pending.unlink(missing_ok=True)
        self.original = payload
        self.signature = hashlib.sha256(
            payload
            if self.index == 4
            else b"".join(ET.tostring(g) for g in self.groups)
        ).digest()
        self.drafts.pop((self.folder, self.index), None)
        if self.index == 4:
            self.options = options
        self.note.setText(self.folder.name + "  ·  Changes saved.")
