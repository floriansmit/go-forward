"""Native geologic time, map registration and sediment-supply editors."""

import csv
from hashlib import sha256
import xml.etree.ElementTree as ET
import json
import shutil
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6 import QtCore as C, QtWidgets as W
from scipy.interpolate import RegularGridInterpolator

from badlands_design import (
    bundled_curves,
    composite_curve,
    load_reference,
    read_numbers,
)
from badlands_fsm import regular_grid
from badlands_markers import marker_ages
from badlands_study import input_path
from badlands_supply import PROFILE_NAMES, inlet_footprint, mixed_sources


def forcing_signatures(folder):
    root = ET.parse(folder / "model.xml")
    result = {}
    for key, tag, files in (
        ("maps", "tectonic", "disp/dfile"),
        ("sea", "sea", "curve"),
        ("supply", "rivers", None),
    ):
        node = root.find(tag)
        digest = sha256()
        if node is not None:
            digest.update(
                ET.canonicalize(
                    ET.tostring(node, encoding="unicode"), strip_text=True
                ).encode()
            )
            if files:
                for file in node.findall(files):
                    digest.update(input_path(folder, file.text).read_bytes())
        result[key] = digest.hexdigest()
    return result


def xyz(path):
    return read_numbers(Path(path).read_bytes(), 3)


def on_grid(path, x, y):
    data = xyz(path)
    xs, ys, order = regular_grid(data)
    values = data[order, 2].reshape(len(ys), len(xs))
    grid = RegularGridInterpolator(
        (ys, xs), values, bounds_error=False, fill_value=np.nan
    )
    sampled = grid((y[:, None], x[None, :])).ravel()
    if not np.isfinite(sampled).all():
        raise ValueError(f"{Path(path).name} must cover the entire model domain.")
    return sampled


def elapsed(age, oldest, duration):
    t = round((oldest - float(age)) * 1e6, 6)
    if not 0 <= t <= duration:
        raise ValueError(f"Age {age} Ma lies outside the model.")
    return t


def cumulative_events(rows, x, y, oldest, duration):
    previous = np.zeros(len(x) * len(y))
    start = 0
    events = []
    for end, path in sorted(
        (elapsed(age, oldest, duration), path) for age, path in rows
    ):
        if end <= start:
            raise ValueError(
                "Each cumulative map needs a different age younger than the initial bathymetry."
            )
        current = on_grid(path, x, y)
        events.append(
            dict(start_yr=start, end_yr=end, rate=(current - previous) / (end - start))
        )
        previous, start = current, end
    return events


class MarkerDelegate(W.QStyledItemDelegate):
    def __init__(self, markers, parent):
        super().__init__(parent)
        self.markers = markers

    def createEditor(self, parent, option, index):
        box = W.QComboBox(parent)
        box.addItems([r[0] for r in self.markers.rows() if r[0]])
        return box

    def setEditorData(self, editor, index):
        editor.setCurrentText(index.data() or "")

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText())


class Rows(W.QWidget):
    def __init__(self, names, title, defaults=None):
        super().__init__()
        self.names = list(names)
        self.defaults = defaults or (lambda: [""] * len(self.names))
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.table = W.QTableWidget(0, len(names))
        self.table.setHorizontalHeaderLabels(names)
        self.table.setSelectionBehavior(
            W.QAbstractItemView.SelectionBehavior.SelectRows
        )
        layout.addWidget(self.table)
        self.bar = W.QHBoxLayout()
        layout.addLayout(self.bar)
        self.button("Add " + title, lambda: self.add(self.defaults()))
        self.button("Remove selected", self.remove)

    def button(self, label, action):
        button = W.QPushButton(label)
        button.clicked.connect(lambda: action())
        self.bar.addWidget(button)
        return button

    def add(self, values):
        i = self.table.rowCount()
        self.table.insertRow(i)
        for j, v in enumerate(values):
            self.table.setItem(i, j, W.QTableWidgetItem(str(v)))
        self.table.selectRow(i)

    def remove(self):
        for i in sorted({p.row() for p in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(i)

    def rows(self):
        return [
            [
                self.table.item(i, j).text().strip() if self.table.item(i, j) else ""
                for j in range(self.table.columnCount())
            ]
            for i in range(self.table.rowCount())
        ]


def canvas(layout):
    widget = FigureCanvasQTAgg(Figure(figsize=(6, 3), constrained_layout=True))
    layout.addWidget(widget, 1)
    return widget


def tab(tabs, title):
    page = W.QWidget()
    tabs.addTab(page, title)
    return W.QVBoxLayout(page)


class Geology:
    def __init__(self, editor, domain, structural_inputs):
        self.editor = editor
        self.overlays = []
        self.class_names = []
        self.loading = False
        self.timer = C.QTimer(editor)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.input_curve = None
        self.domain_plot = FigureCanvasQTAgg(
            Figure(figsize=(6, 2.8), constrained_layout=True)
        )
        domain.insertRow(0, self.domain_plot)
        self.map_tools = NavigationToolbar2QT(self.domain_plot, editor)
        domain.insertRow(1, self.map_tools)
        toolbar = W.QHBoxLayout()
        domain.addRow(toolbar)
        for label, kind in [
            ("Wells CSV", "Wells"),
            ("Horizon XYZ", "Horizon"),
            ("Cultural GeoJSON", "Culture"),
        ]:
            button = W.QPushButton(label + "…")
            button.clicked.connect(lambda _, k=kind: self.overlay(k))
            toolbar.addWidget(button)
        clear = W.QPushButton("Clear overlays")
        clear.clicked.connect(self.clear)
        toolbar.addWidget(clear)
        self.place_domain = W.QCheckBox("Click map to place the first grid node")
        domain.addRow(self.place_domain)
        self.domain_plot.mpl_connect("button_press_event", self.move_origin)
        self.status = W.QLabel(
            "All layers use the same XY system in metres. Wells CSV columns: well, x_m, y_m."
        )
        self.status.setWordWrap(True)
        domain.addRow(self.status)
        self.domain_plot.setSizePolicy(
            W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Expanding
        )
        age = tab(editor.tabs, "Age framework")
        age.addWidget(W.QLabel("Time markers"))
        self.markers = Rows(
            ["Marker", "Age (Ma)"], "marker", lambda: ["", editor.age.value()]
        )
        age.addWidget(self.markers)
        age.addWidget(
            W.QLabel("Well depth picks · model XY and depth below datum in metres")
        )
        self.picks = Rows(["Well", "Marker", "X (m)", "Y (m)", "Depth (m)"], "pick")
        age.addWidget(self.picks)
        self.picks.table.setItemDelegateForColumn(
            1, MarkerDelegate(self.markers, self.picks.table)
        )
        self.picks.button("Import picks CSV…", self.import_picks)
        self.age_plot = canvas(age)

        structural = tab(editor.tabs, "Structural evolution")
        structural.addWidget(
            W.QLabel("Initial surface uses the domain terrain (elevation positive up).")
        )
        options = W.QPushButton("Initial terrain and background subsidence")
        options.setCheckable(True)
        structural.addWidget(options)
        self.terrain_options = W.QWidget()
        self.terrain_options.setLayout(structural_inputs)
        self.terrain_options.hide()
        options.toggled.connect(self.terrain_options.setVisible)
        structural.addWidget(self.terrain_options)
        self.triangle = canvas(structural)
        self.triangle.mpl_connect("pick_event", self.select_structural_map)
        bath = W.QPushButton(
            "Import initial bathymetry XYZ (depth below starting sea level)…"
        )
        bath.clicked.connect(self.pick_bathymetry)
        structural.addWidget(bath)
        self.bath = W.QLineEdit()
        self.bath.setPlaceholderText("Use domain terrain when empty")
        structural.addWidget(self.bath)
        self.maps = Rows(
            ["Age (Ma)", "Cumulative subsidence XYZ (m, positive down)"], "dated map"
        )
        self.maps.button("Choose grid…", lambda: self.pick_grid(self.maps))
        structural.addWidget(self.maps)
        structural.addWidget(
            W.QLabel(
                "Between maps, movement is linear. After the last dated map, displacement is zero."
            )
        )
        self.depths = Rows(
            ["Marker", "Present-day depth XYZ (m, positive down)"], "depth grid"
        )
        self.depths.button("Choose grid…", lambda: self.pick_grid(self.depths))
        structural.addWidget(self.depths)
        self.depths.table.setItemDelegateForColumn(
            0, MarkerDelegate(self.markers, self.depths.table)
        )
        for group in (self.maps, self.depths):
            group.table.horizontalHeader().setStretchLastSection(True)
            group.button("Preview grid", lambda g=group: self.preview_map(g))

        curves = tab(editor.tabs, "Eustasy")
        controls = W.QFormLayout()
        curves.addLayout(controls)
        controls.addRow("Reference curve", editor.curve)
        age_controls = W.QFormLayout()
        age.insertLayout(0, age_controls)
        age_controls.addRow("Initial age (Ma)", editor.age)
        offset = editor.fields["sea_level_m"]
        forcing = editor.tabs.widget(2).layout()
        label = forcing.labelForField(offset)
        forcing.takeRow(offset)
        controls.addRow(label, offset)
        self.compare = W.QComboBox()
        self.compare.addItems(["None", *bundled_curves()])
        controls.addRow("Comparison curve", self.compare)
        self.compare.currentIndexChanged.connect(self.refresh)
        self.cycles = Rows(
            ["Period (yr)", "Amplitude (m)", "Phase (°)"],
            "cycle",
            lambda: [100000, 5, 0],
        )
        curves.addWidget(self.cycles)
        self.curve_plot = canvas(curves)

        supply = tab(editor.tabs, "Sediment supply")
        note = W.QLabel(
            "Set one row per river and time interval. Place the centre on the map, then choose its footprint. Water and sediment values are totals across the full width."
        )
        self.supply_note = note
        note.setWordWrap(True)
        supply.addWidget(note)
        supply.addLayout(editor.supply_import)
        self.supply = Rows(
            [
                "River",
                "Older (Ma)",
                "Younger (Ma)",
                "X (m)",
                "Y (m)",
                "Water (m³/s)",
                "Sediment (Mt/yr)",
            ],
            "interval",
            self.new_source,
        )
        self.summary_mode = W.QCheckBox("Show interval totals")
        self.summary_mode.toggled.connect(self.toggle_supply_summary)
        supply.addWidget(self.summary_mode)
        self.totals = W.QTableWidget(0, 5)
        self.totals.setHorizontalHeaderLabels(
            [
                "Older (Ma)",
                "Younger (Ma)",
                "Source centres",
                "Water (m³/s)",
                "Sediment (Mt/yr)",
            ]
        )
        self.totals.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.totals.horizontalHeader().setSectionResizeMode(
            W.QHeaderView.ResizeMode.Stretch
        )
        self.totals.hide()
        supply.addWidget(self.totals)
        supply.addWidget(self.supply)
        self.profile_box = W.QGroupBox("Selected source footprint")
        controls = W.QGridLayout(self.profile_box)
        self.profile_shape = W.QComboBox()
        self.profile_shape.addItems(PROFILE_NAMES)
        self.width = W.QDoubleSpinBox()
        self.width.setRange(0.01, 1e8)
        self.width.setSuffix(" m")
        self.bearing = W.QDoubleSpinBox()
        self.bearing.setRange(0, 180)
        self.bearing.setSuffix("°")
        self.sigma = W.QDoubleSpinBox()
        self.sigma.setRange(1, 100)
        self.sigma.setSuffix(" %")
        for col, (label, control, hint) in enumerate(
            (
                (
                    "Profile",
                    self.profile_shape,
                    "The same spatial weights divide the interval's water and sediment totals.",
                ),
                (
                    "Full width",
                    self.width,
                    "End-to-end length of the inlet line. Several grid spacings resolve the profile.",
                ),
                (
                    "Line bearing",
                    self.bearing,
                    "Clockwise from model north along the source line. 0° runs north–south and 90° east–west.",
                ),
                (
                    "Gaussian spread",
                    self.sigma,
                    "Standard deviation as a percentage of the full width. Smaller values concentrate supply near the centre.",
                ),
            )
        ):
            caption = W.QLabel(label)
            caption.setToolTip(hint)
            control.setToolTip(hint)
            controls.addWidget(caption, 0, col)
            controls.addWidget(control, 1, col)
        supply.addWidget(self.profile_box)
        for spin in (self.width, self.bearing, self.sigma):
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(self.edit_profile)
        self.profile_shape.currentTextChanged.connect(self.edit_profile)
        self.supply.table.itemSelectionChanged.connect(self.show_profile)
        self.show_profile()
        self.mix_title = W.QLabel("Selected interval · sediment mixture by mass (%)")
        supply.addWidget(self.mix_title)
        self.mixture = W.QTableWidget(1, 0)
        self.mixture.setMaximumHeight(65)
        self.mixture.verticalHeader().hide()
        self.mixture.itemChanged.connect(self.edit_mixture)
        self.supply.table.itemSelectionChanged.connect(self.show_mixture)
        supply.addWidget(self.mixture)
        self.supply_plot = canvas(supply)
        self.place_river = W.QCheckBox(
            "Click map to locate the selected river interval"
        )
        supply.addWidget(self.place_river)
        self.supply_plot.mpl_connect("button_press_event", self.move_river)
        self.supply.table.itemChanged.connect(self.refresh)
        self.supply.table.itemSelectionChanged.connect(self.refresh)
        self.supply.table.model().rowsRemoved.connect(self.refresh)
        self.sync_classes()
        editor.tabs.currentChanged.connect(self.refresh)
        for widget in (self.markers, self.maps, self.depths, self.cycles):
            widget.table.itemChanged.connect(self.refresh)
            widget.table.model().rowsRemoved.connect(self.refresh)
        for field in (
            "nx",
            "ny",
            "origin_x",
            "origin_y",
            "spacing_m",
            "duration_years",
            "sea_level_m",
        ):
            editor.fields[field].valueChanged.connect(self.refresh)
        editor.age.valueChanged.connect(self.refresh)
        editor.curve.currentIndexChanged.connect(self.refresh)
        editor.dem.editingFinished.connect(self.refresh)
        self.refresh()

    def toggle_supply_summary(self, checked):
        if checked:
            try:
                rows = [
                    (
                        float(r[1]),
                        float(r[2]),
                        (float(r[3]), float(r[4])),
                        float(r[5]),
                        float(r[6]),
                    )
                    for r in self.supply.rows()
                ]
            except ValueError:
                self.summary_mode.setChecked(False)
                W.QMessageBox.warning(
                    self.editor,
                    "Interval totals",
                    "Complete the ages, coordinates, discharge and load before viewing totals.",
                )
                return
            ages = sorted({age for row in rows for age in row[:2]}, reverse=True)
            self.totals.setRowCount(0)
            for older, younger in zip(ages, ages[1:]):
                active = [row for row in rows if row[0] >= older and row[1] <= younger]
                if not active:
                    continue
                i = self.totals.rowCount()
                self.totals.insertRow(i)
                for j, v in enumerate(
                    (
                        older,
                        younger,
                        len({r[2] for r in active}),
                        sum(r[3] for r in active),
                        sum(r[4] for r in active),
                    )
                ):
                    self.totals.setItem(i, j, W.QTableWidgetItem(f"{v:.10g}"))
        for widget in (
            self.supply,
            self.profile_box,
            self.mix_title,
            self.mixture,
            self.place_river,
        ):
            widget.setVisible(not checked)
        self.totals.setVisible(checked)
        self.refresh()

    def profile(self, row):
        item = self.supply.table.item(row, 0) if row >= 0 else None
        return item.data(C.Qt.ItemDataRole.UserRole) if item else None

    def show_profile(self):
        row = self.supply.table.currentRow()
        self.profile_box.setEnabled(row >= 0)
        profile = self.profile(row) or {}
        controls = (self.profile_shape, self.width, self.bearing, self.sigma)
        blockers = [C.QSignalBlocker(widget) for widget in controls]
        self.profile_shape.setCurrentText(profile.get("shape", "Point"))
        self.width.setValue(
            profile.get("width_m", 3 * self.editor.fields["spacing_m"].value())
        )
        self.bearing.setValue(profile.get("bearing_deg", 90))
        self.sigma.setValue(profile.get("sigma_pct", 20))
        self.enable_profile_fields()
        del blockers

    def enable_profile_fields(self):
        shape = self.profile_shape.currentText()
        self.width.setEnabled(shape != "Point")
        self.bearing.setEnabled(shape != "Point")
        self.sigma.setEnabled(shape == "Gaussian")

    def edit_profile(self, *_):
        self.enable_profile_fields()
        i = self.supply.table.currentRow()
        if i >= 0:
            shape = self.profile_shape.currentText()
            data = (
                None
                if shape == "Point"
                else dict(
                    shape=shape,
                    width_m=self.width.value(),
                    bearing_deg=self.bearing.value(),
                    sigma_pct=self.sigma.value(),
                )
            )
            self.supply.table.item(i, 0).setData(C.Qt.ItemDataRole.UserRole, data)
            self.refresh()

    def profiles(self):
        return [self.profile(i) for i in range(self.supply.table.rowCount())]

    def show_mixture(self):
        if self.loading:
            return
        i = self.supply.table.currentRow()
        self.mixture.blockSignals(True)
        self.mixture.setColumnCount(len(self.class_names))
        self.mixture.setHorizontalHeaderLabels(self.class_names)
        for j in range(len(self.class_names)):
            item = self.supply.table.item(i, 7 + j) if i >= 0 else None
            self.mixture.setItem(0, j, W.QTableWidgetItem(item.text() if item else ""))
        self.mixture.setEnabled(i >= 0)
        self.mixture.blockSignals(False)

    def edit_mixture(self, item):
        i = self.supply.table.currentRow()
        if i >= 0:
            self.supply.table.setItem(
                i, 7 + item.column(), W.QTableWidgetItem(item.text())
            )

    def move_origin(self, event):
        if (
            self.place_domain.isChecked()
            and not self.editor.dem.text()
            and event.inaxes
        ):
            for axis, v in (("x", event.xdata), ("y", event.ydata)):
                self.editor.fields["origin_" + axis].setValue(v)

    def move_river(self, event):
        i = self.supply.table.currentRow()
        if (
            event.inaxes
            and not self.summary_mode.isChecked()
            and self.place_river.isChecked()
            and i >= 0
        ):
            for col, v in ((3, event.xdata), (4, event.ydata)):
                self.supply.table.setItem(i, col, W.QTableWidgetItem(f"{v:.3f}"))

    def draw_supply(self, ax):
        self.draw_domain(ax)
        sites = {}
        for r in self.supply.rows():
            if r[3] and r[4]:
                sites[(float(r[3]), float(r[4]))] = r[0]
        if sites:
            points = np.array(list(sites))
            ax.scatter(*points.T, c="#bb641f", s=18)
        idx = self.supply.table.currentRow()
        if idx >= 0 and not self.summary_mode.isChecked():
            r = self.supply.rows()[idx]
            if r[3] and r[4]:
                px, py = float(r[3]), float(r[4])
                profile = self.profile(idx)
                if profile:
                    points = np.array(inlet_footprint(*self.axes(), px, py, profile))
                    angle = np.deg2rad(profile["bearing_deg"])
                    ends = np.array([-0.5, 0.5]) * profile["width_m"]
                    ax.plot(
                        px + ends * np.sin(angle),
                        py + ends * np.cos(angle),
                        color="#145774",
                    )
                    ax.scatter(
                        points[:, 0],
                        points[:, 1],
                        s=135 * points[:, 2] / points[:, 2].max(),
                        color="#007e91",
                        edgecolors="white",
                        linewidths=0.5,
                        zorder=4,
                    )
                    ax.set_title(
                        f"{profile['shape']} · {profile['width_m']:g} m · peak inlet share {points[:, 2].max():.1%}"
                    )
                    ax.annotate(
                        r[0], (px, py), xytext=(5, 6), textcoords="offset points"
                    )
                    return
                ax.annotate(r[0], (px, py), weight="bold")
        ax.set_title(f"{len(sites)} source centres")

    def pick_bathymetry(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self.editor, "Initial bathymetry", "", "XYZ (*.xyz *.csv *.txt)"
        )
        if path:
            self.bath.setText(path)

    def preview_map(self, group):
        i = group.table.currentRow()
        if i < 0:
            return
        label, path = group.rows()[i]
        dialog = W.QDialog(self.editor)
        dialog.setWindowTitle(f"{label} · {Path(path).name}")
        dialog.resize(640, 500)
        plot = canvas(W.QVBoxLayout(dialog))
        ax = plot.figure.subplots()
        try:
            self.raster(ax, path)
        except (ValueError, OSError) as exc:
            W.QMessageBox.warning(self.editor, "Grid preview", str(exc))
            return
        plot.figure.colorbar(ax.collections[-1], ax=ax, label="Metres, positive down")
        ax.set(aspect="equal", xlabel="X (m)", ylabel="Y (m)")
        dialog.exec()

    def new_source(self):
        x, y = self.axes()
        old = self.editor.age.value()
        return [
            "River 1",
            old,
            old - self.duration / 1e6,
            x[len(x) // 2],
            y[len(y) // 2],
            100,
            0.1,
            *([100] + [0] * (len(self.class_names) - 1) if self.class_names else []),
        ]

    @property
    def duration(self):
        return self.editor.fields["duration_years"].value()

    def sync_classes(self):
        c = self.editor.classes
        names = [c.item(i, 0).text() for i in range(c.rowCount())]
        if names == self.class_names:
            return
        table = self.supply.table
        old = self.class_names
        rows = self.supply.rows()
        table.setColumnCount(7 + len(names))
        for col in range(7, 7 + len(names)):
            table.setColumnHidden(col, True)
        table.setHorizontalHeaderLabels(self.supply.names + [f"{n} (%)" for n in names])
        self.class_names = names
        for i, row in enumerate(rows):
            for j, n in enumerate(names):
                table.setItem(
                    i,
                    j + 7,
                    W.QTableWidgetItem(row[7 + old.index(n)] if n in old else "0"),
                )
        self.class_names = names

    def axes(self):
        edit = self.editor
        if edit.dem.text().strip():
            return regular_grid(xyz(edit.dem.text()))[:2]
        v = lambda k: edit.fields[k].value()
        if v("nx") * v("ny") > 1000000:
            raise ValueError("The domain exceeds one million nodes.")
        return tuple(
            v("origin_" + axis) + np.arange(v("n" + axis)) * v("spacing_m")
            for axis in ("x", "y")
        )

    def overlay(self, kind):
        mask = {
            "Wells": "CSV (*.csv)",
            "Culture": "GeoJSON (*.geojson *.json)",
            "Horizon": "XYZ (*.xyz *.csv *.txt)",
        }[kind]
        path, _ = W.QFileDialog.getOpenFileName(self.editor, kind, "", mask)
        if path:
            self.overlays.append([kind, path])
            self.refresh()

    def clear(self):
        self.overlays.clear()
        self.refresh()

    def import_picks(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self.editor, "Well, marker, x_m, y_m, depth_m", "", "CSV (*.csv)"
        )
        if path:
            try:
                with open(path, encoding="utf-8-sig", newline="") as src:
                    records = [
                        [
                            r["well"],
                            r["marker"],
                            r.get("x_m", r.get("x")),
                            r.get("y_m", r.get("y")),
                            r.get("depth_m", r.get("observed_depth_m")),
                        ]
                        for r in csv.DictReader(src)
                    ]
                if any(None in r for r in records):
                    raise ValueError("Expected well, marker, x_m, y_m and depth_m.")
                for r in records:
                    self.picks.add(r)
            except (OSError, ValueError, KeyError) as exc:
                W.QMessageBox.warning(self.editor, "Well picks", str(exc))

    def pick_grid(self, group):
        path, _ = W.QFileDialog.getOpenFileName(
            self.editor, "Projected XYZ grid", "", "XYZ (*.xyz *.csv *.txt)"
        )
        if path:
            i = group.table.currentRow()
            if i < 0:
                group.add(["", path])
            else:
                group.table.setItem(i, 1, W.QTableWidgetItem(path))

    def sea(self):
        edit = self.editor
        if edit.curve.currentText() == "Run input curve":
            ref = self.input_curve
        else:
            ref = (
                load_reference(bundled_curves()[edit.curve.currentText()])
                if edit.curve.currentIndex()
                else None
            )
        cycles = [
            dict(zip(("period_yr", "amplitude_m", "phase_deg"), map(float, r)))
            for r in self.cycles.rows()
        ]
        return composite_curve(
            edit.age.value(),
            self.duration,
            edit.fields["sea_level_m"].value(),
            ref,
            cycles,
        )

    def draw_domain(self, ax):
        x, y = self.axes()
        for kind, path in self.overlays:
            if kind == "Culture":
                data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
                for f in data.get("features", [data]):
                    g = f.get("geometry", f)
                    geom = g["type"]
                    coords = g["coordinates"]
                    if geom == "MultiPolygon":
                        lines = [ring for poly in coords for ring in poly]
                    elif geom in ("MultiLineString", "Polygon"):
                        lines = coords
                    elif geom == "LineString":
                        lines = [coords]
                    else:
                        raise ValueError(
                            "Cultural overlays support lines and polygon boundaries."
                        )
                    for line in lines:
                        a = np.asarray(line)
                        ax.plot(a[:, 0], a[:, 1], color="#8c644b", lw=1)
            elif kind == "Wells":
                with open(path, encoding="utf-8-sig", newline="") as src:
                    well_rows = list(csv.DictReader(src))
                    for r in well_rows:
                        px, py = float(r["x_m"]), float(r["y_m"])
                        ax.plot(px, py, "k^")
                        if self.place_domain.isChecked() or len(well_rows) <= 5:
                            ax.annotate(r["well"], (px, py), fontsize=8)
            else:
                self.raster(ax, path)
        if self.editor.dem.text() and not any(k == "Horizon" for k, p in self.overlays):
            self.raster(ax, self.editor.dem.text())
        ax.vlines(
            x[:: max(1, len(x) // 30)], y[0], y[-1], colors="#397e82", lw=0.4, alpha=0.5
        )
        ax.hlines(
            y[:: max(1, len(y) // 30)], x[0], x[-1], colors="#397e82", lw=0.4, alpha=0.5
        )
        ax.plot(x[[0, -1, -1, 0, 0]], y[[0, 0, -1, -1, 0]], color="#17575e")
        ax.set(
            aspect="equal",
            xlabel="Model X (m)",
            ylabel="Model Y (m)",
            title=f"{len(x)} × {len(y)} nodes   ·   {x[1] - x[0]:g} m spacing",
        )

    @staticmethod
    def raster(ax, path):
        data = xyz(path)
        x, y, order = regular_grid(data)
        ax.pcolormesh(
            x,
            y,
            data[order, 2].reshape(len(y), len(x)),
            shading="auto",
            cmap="terrain",
            rasterized=True,
        )

    def draw_curve(self, ax):
        data, base = self.sea()
        old = self.editor.age.value()
        ages = old - data[:, 0] / 1e6
        ax.plot(ages, data[:, 1], color="#007b85", lw=2.5, label="Composite")
        ax.plot(
            ages,
            base,
            color="#b35725",
            ls="--",
            label=self.editor.curve.currentText() + " + offset",
        )
        if self.compare.currentIndex():
            name = self.compare.currentText()
            reference = load_reference(bundled_curves()[name])
            reference = reference[np.argsort(reference[:, 0])]
            inside = (ages >= reference[0, 0]) & (ages <= reference[-1, 0])
            sample = reference[
                (reference[:, 0] >= ages[-1]) & (reference[:, 0] <= ages[0])
            ]
            if len(sample) or inside.any():
                ab = np.unique(np.r_[sample[:, 0], ages[inside]])
                ax.plot(
                    ab,
                    np.interp(ab, reference[:, 0], reference[:, 1]),
                    color="#786692",
                    ls=":",
                    label=name,
                )
        for marker, age in self.markers.rows():
            ax.axvline(float(age), color="0.6", lw=0.8)
            ax.text(
                float(age),
                0.98,
                marker,
                rotation=90,
                va="top",
                transform=ax.get_xaxis_transform(),
                fontsize=8,
            )
        ax.set(
            xlim=(ages[0], ages[-1]),
            xlabel="Geological age (Ma)",
            ylabel="Sea level (m)",
        )
        ax.legend(loc="lower left", fontsize=8)

    def select_structural_map(self, event):
        kind, index = event.artist.get_gid()
        if kind == "bath":
            self.pick_bathymetry()
        elif kind == "depth":
            marker = self.markers.rows()[index][0]
            rows = self.depths.rows()
            match = next((i for i, r in enumerate(rows) if r[0] == marker), None)
            if match is None:
                self.depths.add([marker, ""])
                self.pick_grid(self.depths)
                if not self.depths.rows()[-1][1]:
                    self.depths.remove()
            else:
                self.depths.table.selectRow(match)
                self.preview_map(self.depths)
        else:
            self.maps.table.selectRow(index)
            self.preview_map(self.maps)

    def draw_triangle(self, ax):
        old = self.editor.age.value()
        end = old - self.duration / 1e6
        depth_names = {r[0] for r in self.depths.rows()}
        for idx, (name, age) in enumerate(self.markers.rows()):
            if not age:
                continue
            age = float(age)
            ax.plot(age, 0, "|", color="0.5")
            point = ax.scatter(
                end,
                (age - old) / (old - end),
                s=32,
                facecolor="#4976a6" if name in depth_names else "white",
                edgecolor="#4976a6",
                picker=5,
            )
            point.set_gid(("depth", idx))
            if len(self.markers.rows()) <= 22:
                ax.annotate(
                    name,
                    (age, 0),
                    xytext=(0, 12),
                    textcoords="offset points",
                    rotation=65,
                    fontsize=7,
                )
        ax.plot([old, end, end, old], [0, 0, -1, 0], color="#659697")
        ax.scatter([old], [0], color="#a65b2b", picker=5).set_gid(("bath", 0))
        ax.annotate(
            "Initial bathymetry", (old, 0), xytext=(0, 8), textcoords="offset points"
        )
        for idx, (age, path) in enumerate(self.maps.rows()):
            if not age:
                continue
            a = float(age)
            level = (a - old) / (old - end)
            ax.plot([a, a], [0, level], color="#aaa", lw=0.8)
            ax.scatter(a, level, color="#167e84", picker=5).set_gid(("map", idx))
            ax.annotate(f"{a:g}", (a, 0), fontsize=8)
        ax.annotate(
            f"Present-day depths ({len(self.depths.rows())})",
            (end, -1),
            ha="right",
            va="bottom",
        )
        ax.set(
            xlim=(old + (old - end) * 0.04, end - (old - end) * 0.04),
            ylim=(-1.12, 0.6),
            yticks=[],
            xlabel="Geological age (Ma)",
        )

    def refresh(self, *_):
        if not self.loading:
            self.timer.start(50)

    def render(self):
        if self.loading:
            return
        idx = self.editor.tabs.currentIndex()
        if idx == 8:
            self.sync_classes()
            self.show_mixture()
        view = {
            0: (self.domain_plot, self.draw_domain),
            5: (self.age_plot, self.draw_curve),
            6: (self.triangle, self.draw_triangle),
            7: (self.curve_plot, self.draw_curve),
            8: (self.supply_plot, self.draw_supply),
        }.get(idx)
        if view:
            plot, draw = view
            plot.figure.clear()
            ax = plot.figure.subplots()
            try:
                draw(ax)
            except (ValueError, KeyError, OSError, TypeError, IndexError) as exc:
                ax.clear()
                ax.text(0.03, 0.5, str(exc), wrap=True, transform=ax.transAxes)
            plot.draw_idle()

    def compile(self, classes):
        self.sync_classes()
        old = self.editor.age.value()
        x, y = self.axes()
        markers = [dict(marker=n, age_Ma=float(a)) for n, a in self.markers.rows()]
        ages = marker_ages(markers, old, old - self.duration / 1e6)
        picks = []
        for well, marker, px, py, depth in self.picks.rows():
            px, py, depth = map(float, (px, py, depth))
            if not well or marker not in ages or not np.isfinite([px, py, depth]).all():
                raise ValueError(
                    "Each well pick needs a well, a defined marker, finite coordinates and depth."
                )
            picks.append(dict(well=well, marker=marker, x_m=px, y_m=py, depth_m=depth))
        for marker, path in self.depths.rows():
            if marker not in ages:
                raise ValueError(
                    "Assign each present-day depth grid to a defined marker."
                )
            regular_grid(xyz(path))
        entries = []
        intervals = {}
        for index, (
            name,
            old_age,
            young_age,
            px,
            py,
            water,
            load,
            *shares,
        ) in enumerate(self.supply.rows()):
            start, end = [elapsed(a, old, self.duration) for a in (old_age, young_age)]
            if (
                not name
                or end <= start
                or any(a < end and start < b for a, b in intervals.get(name, []))
            ):
                raise ValueError(
                    "Each named river needs non-overlapping intervals from older to younger."
                )
            intervals.setdefault(name, []).append((start, end))
            entry = dict(
                inlet=name,
                start_yr=start,
                end_yr=end,
                x_m=float(px),
                y_m=float(py),
                water_m3_s=float(water),
                load_Mt_yr=float(load),
            )
            entry.update(
                {f"{n} (%)": float(v) for n, v in zip(self.class_names, shares)}
            )
            for sx, sy, weight in inlet_footprint(
                x, y, float(px), float(py), self.profile(index)
            ):
                entries.append(
                    dict(
                        entry,
                        x_m=sx,
                        y_m=sy,
                        water_m3_s=entry["water_m3_s"] * weight,
                        load_Mt_yr=entry["load_Mt_yr"] * weight,
                    )
                )
        return dict(
            curve=self.sea()[0],
            sources=mixed_sources(entries, classes),
            events=cumulative_events(self.maps.rows(), x, y, old, self.duration),
            sequence_bounds=[
                (elapsed(a, old, self.duration), n) for n, a in ages.items()
            ],
            markers=markers,
            picks=picks,
        )

    def archive(self, folder):
        edit = self.editor
        assets = folder / "geology"
        assets.mkdir(exist_ok=True)
        known = {}

        def asset(path):
            if not path:
                return ""
            src = Path(path).resolve()
            if src not in known:
                digest = sha256(src.read_bytes()).hexdigest()[:16]
                basename = src.name.removeprefix(digest + "_")
                dest = assets / f"{digest}_{basename}"
                shutil.copyfile(src, dest)
                known[src] = dest.relative_to(folder).as_posix()
            return known[src]

        config = dict(
            signatures=forcing_signatures(folder),
            overlays=[[k, asset(p)] for k, p in self.overlays],
            maps=[[a, asset(p)] for a, p in self.maps.rows()],
            depths=[[n, asset(p)] for n, p in self.depths.rows()],
            bath=asset(self.bath.text()),
            dem=asset(edit.dem.text()),
            submap=asset(edit.submap.text()),
            inlets=asset(edit.inlets.text()),
            cycles=self.cycles.rows(),
            supply=self.supply.rows(),
            profiles=self.profiles(),
            markers=self.markers.rows(),
            picks=self.picks.rows(),
        )
        (assets / "recipe.json").write_text(
            json.dumps(config, indent=2), encoding="utf-8"
        )

    def restore(self, folder):
        edit = self.editor
        cfg = json.loads((folder / "geology/recipe.json").read_text(encoding="utf-8"))
        settings = json.loads((folder / "settings.json").read_text())
        meta = settings["model_builder"]
        for key, widget in edit.fields.items():
            if key in settings:
                widget.setValue(settings[key])
        edit.age.setValue(meta["start_age_ma"])
        edit.curve.setCurrentText(meta["sea_curve"])
        edit.classes.setRowCount(0)
        for group in meta["classes"]:
            edit.add_class(group)
        self.supply.table.setRowCount(0)
        self.sync_classes()

        def absolute(p):
            return str(folder / p) if p else ""

        for key in ("dem", "submap", "inlets"):
            getattr(edit, key).setText(absolute(cfg[key]))
        self.bath.setText(absolute(cfg.get("bath", "")))
        self.overlays = [[k, absolute(p)] for k, p in cfg["overlays"]]
        for key in ("cycles", "supply", "markers", "picks", "maps", "depths"):
            widget = getattr(self, key)
            widget.table.setRowCount(0)
            for r in cfg[key]:
                widget.add([r[0], absolute(r[1])] if key in ("maps", "depths") else r)
        for i, profile in enumerate(cfg.get("profiles", [])):
            self.supply.table.item(i, 0).setData(C.Qt.ItemDataRole.UserRole, profile)
        self.show_profile()
        export = folder / "export_settings.json"
        if export.exists():
            edit.script.setPlainText(
                json.loads(export.read_text()).get("calculation_script", "")
            )
        edit.name.setText("Geological variant")
        self.refresh()
