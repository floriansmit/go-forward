"""Read compiled geological inputs and prepare isolated variants of an existing run."""

from collections import defaultdict
import csv
import json
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET
from uuid import uuid4

import numpy as np
from badlands_design import add_forcing
from badlands_fsm import regular_grid
from badlands_geology import forcing_signatures, on_grid, xyz
from badlands_native_setup import ModelEditor
from badlands_study import copy_inputs, input_path
from badlands_supply import SECONDS_PER_YEAR


class RunGeology(ModelEditor):
    def __init__(self, folder):
        super().__init__()
        folder = folder.resolve()
        self.source = folder
        self.temp = tempfile.TemporaryDirectory()
        self.scratch = Path(self.temp.name)
        self.tabs.tabBar().hide()
        self.prepare.setText("Prepare geological variant")
        geo = self.geology
        geo.loading = True
        self.config = json.loads((folder / "settings.json").read_text())
        self.model = ET.parse(folder / "model.xml")
        meta = self.config.get("model_builder", {})
        self.groups = meta.get("classes", [])
        recipe = folder / "geology/recipe.json"
        signatures = forcing_signatures(folder)
        archived = {}
        if recipe.exists():
            archived = json.loads(recipe.read_text(encoding="utf-8")).get(
                "signatures", {}
            )
            geo.restore(folder)
        else:
            for key, widget in self.fields.items():
                if key in self.config:
                    widget.setValue(self.config[key])
            self.classes.setRowCount(0)
            for group in self.groups:
                self.add_class(group)
            geo.sync_classes()
            for row in meta.get("markers", []):
                geo.markers.add([row["marker"], row["age_Ma"]])
            for row in meta.get("picks", []):
                geo.picks.add(
                    [row[k] for k in ("well", "marker", "x_m", "y_m", "depth_m")]
                )
            ties = folder / "calibration/all_ties.csv"
            if ties.exists() and not geo.picks.rows():
                wells = {}
                with ties.open(encoding="utf-8-sig", newline="") as src:
                    for r in csv.DictReader(src):
                        geo.picks.add(
                            [
                                r["well"],
                                r["marker"],
                                r["x"],
                                r["y"],
                                r["observed_depth_m"],
                            ]
                        )
                        wells[r["well"]] = [r["well"], r["x"], r["y"]]
                wellfile = self.scratch / "wells.csv"
                with wellfile.open("w", newline="", encoding="utf-8") as dst:
                    writer = csv.writer(dst)
                    writer.writerows([["well", "x_m", "y_m"], *wells.values()])
                geo.overlays.append(["Wells", str(wellfile)])
        self.name.setText("Geological variant")
        old = meta.get("start_age_ma", meta.get("start_Ma"))
        if old is None:
            old = max(
                (float(row[1]) for row in geo.markers.rows()), default=self.age.value()
            )
        self.age.setValue(old)
        self.age.setToolTip(
            "Initial age for translating solver years to geological age."
        )
        self.fields["duration_years"].setValue(float(self.model.findtext("time/end")))
        demfile = input_path(folder, self.model.findtext("grid/demfile"))
        self.dem.setText(str(demfile))
        self.terrain = xyz(demfile)
        xs, ys, order = regular_grid(self.terrain)
        self.terrain = self.terrain[order]
        for k, v in dict(
            nx=len(xs),
            ny=len(ys),
            origin_x=xs[0],
            origin_y=ys[0],
            spacing_m=xs[1] - xs[0],
        ).items():
            self.fields[k].setValue(v)
        # Existing run-local maps, custom transport and tracers share this mesh.
        for key in (
            "nx",
            "ny",
            "origin_x",
            "origin_y",
            "spacing_m",
            "roughness_m",
            "upstream_elevation_m",
            "basin_elevation_m",
        ):
            self.fields[key].setEnabled(False)
        self.dem.setReadOnly(True)
        self.terrain_picker.setEnabled(False)
        self.fields["subsidence_m_year"].setEnabled(False)
        self.inlets.setReadOnly(True)
        self.supply_import.labelForField(self.inlets).setEnabled(False)
        self.submap.setReadOnly(True)
        self.submap_picker.setEnabled(False)
        self.age.setEnabled(False)
        geo.place_domain.setEnabled(False)
        if (
            archived.get("sea") != signatures["sea"]
            or meta.get("sea_curve") == "Run input curve"
        ):
            path = self.model.findtext("sea/curve")
            position = float(self.model.findtext("sea/position", "0"))
            if path:
                times, levels = np.loadtxt(input_path(folder, path), ndmin=2).T
                geo.input_curve = np.column_stack(
                    (old - times / 1e6, levels + position)
                )
                self.curve.addItem("Run input curve")
                self.curve.setCurrentText("Run input curve")
                self.fields["sea_level_m"].setValue(0)
                # The XML curve already contains any cyclic contributions.
                geo.cycles.table.setRowCount(0)
            else:
                self.curve.setCurrentText("Constant")
                self.fields["sea_level_m"].setValue(position)
        if archived.get("maps") != signatures["maps"] or not geo.maps.rows():
            geo.maps.table.setRowCount(0)
            self.load_motion(old)
        if archived.get("supply") != signatures["supply"] or not geo.supply.rows():
            geo.supply.table.setRowCount(0)
            self.load_rivers(old)
        if (folder / "supply.npz").exists():
            geo.supply_note.setText(
                "Totals sum point inlets across the boundary for each interval. Clear “Show interval totals” to edit the inlet schedule. This run also includes a separate distributed sediment supply grid."
            )
        geo.summary_mode.setChecked(geo.supply.table.rowCount() > 25)
        self.initial = self.state()
        geo.loading = False
        geo.refresh()

    def load_motion(self, old):
        cumulative = np.zeros(len(self.terrain))
        last = 0

        def add(t):
            path = self.scratch / f"cumulative_{t:g}.xyz"
            np.savetxt(
                path, np.column_stack((self.terrain[:, :2], cumulative)), fmt="%.15g"
            )
            self.geology.maps.add([old - t / 1e6, str(path)])

        for event in self.model.findall("tectonic/disp"):
            if not event.findtext("dfile"):
                continue
            delta = np.loadtxt(
                input_path(self.source, event.findtext("dfile")), ndmin=2
            )
            if delta.shape != (len(cumulative), 1):
                raise ValueError(
                    "This editor supports vertical displacement grids with one value per terrain node."
                )
            start, end = [float(event.findtext(k)) for k in ("dstart", "dend")]
            if start > last:
                add(start)
            cumulative -= delta[:, 0]
            add(end)
            last = end

    def load_rivers(self, old):
        names = self.geology.class_names
        records = defaultdict(list)
        for river in self.model.findall("rivers/river"):
            key = tuple(
                float(river.findtext(k)) for k in ("rposX", "rposY", "rstart", "rend")
            )
            records[key].append(
                (
                    int(river.findtext("rck", "0")),
                    float(river.findtext("rQw")),
                    float(river.findtext("rQs")),
                )
            )
        positions = {}
        for (x, y, start, end), records_at_site in records.items():
            name = positions.setdefault((x, y), f"Inlet {len(positions) + 1}")
            water = sum(r[1] for r in records_at_site)
            mass = sum(r[2] for r in records_at_site)
            shares = np.zeros(len(names))
            for i, q, m in records_at_site:
                if len(names):
                    shares[i] += (
                        m / mass
                        if mass
                        else (q / water if water else 1 / len(records_at_site))
                    )
            self.geology.supply.add(
                [
                    name,
                    old - start / 1e6,
                    old - end / 1e6,
                    x,
                    y,
                    water / SECONDS_PER_YEAR,
                    mass,
                    *list(100 * shares),
                ]
            )

    def state(self):
        g = self.geology
        return dict(
            maps=g.maps.rows(),
            supply=(g.supply.rows(),g.profiles()),
            sea=(
                self.curve.currentText(),
                g.cycles.rows(),
                self.fields["sea_level_m"].value(),
            ),
            bath=g.bath.text(),
        )

    def save(self, parent):
        import shutil

        g = self.geology
        result = g.compile(self.groups)
        state = self.state()
        changed = {k for k in state if state[k] != self.initial[k]}
        parent.mkdir(parents=True, exist_ok=True)
        name = self.name.text().strip()
        if not name or Path(name).name != name or any(c in name for c in '<>:"/\\|?*'):
            raise ValueError("Enter a valid run name.")
        target = parent / (name + "_" + uuid4().hex[:8])
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            folder = Path(tmp) / "variant"
            copy_inputs(self.source, folder, include_geology=False)
            xml = ET.parse(folder / "model.xml")
            root = xml.getroot()
            cfg = json.loads((folder / "settings.json").read_text())
            meta = cfg.setdefault("model_builder", {})
            if changed & {"supply", "maps", "sea"}:
                cooked = Path(tmp) / "forcing"
                cooked.mkdir()
                partial = ET.fromstring(
                    "<badlands><sea><position>0</position></sea></badlands>"
                )
                design = dict(
                    curve=result["curve"],
                    events=result["events"] if "maps" in changed else [],
                    sources=result["sources"] if "supply" in changed else [],
                    classes=self.groups,
                    sequence_bounds=result["sequence_bounds"],
                )
                add_forcing(
                    partial,
                    cooked,
                    self.terrain,
                    g.duration,
                    float(xml.findtext("strata/laytime")),
                    design,
                )
                for key, tag, pattern in (
                    ("supply", "rivers", "river_supply_budget.csv"),
                    ("maps", "tectonic", "displacement_*.csv"),
                    ("sea", "sea", "sea_level.csv"),
                ):
                    if key not in changed:
                        continue
                    if root.find(tag) is not None:
                        root.remove(root.find(tag))
                    if partial.find(tag) is not None:
                        root.append(partial.find(tag))
                    for file in cooked.glob(pattern):
                        shutil.copyfile(file, folder / file.name)
                if "supply" in changed:
                    meta["sources"] = result["sources"]
                    if not result["sources"]:
                        (folder / "river_supply_budget.csv").unlink(missing_ok=True)
            if g.bath.text() and ("bath" in changed or "sea" in changed):
                x, y = g.axes()
                depth = on_grid(g.bath.text(), x, y)
                np.savetxt(
                    input_path(folder, xml.findtext("grid/demfile")),
                    np.column_stack(
                        (self.terrain[:, :2], result["curve"][0, 1] - depth)
                    ),
                    fmt="%.15g",
                )
            meta.update(
                markers=result["markers"],
                picks=result["picks"],
                start_age_ma=self.age.value(),
                sea_curve=self.curve.currentText(),
            )
            cfg["sea_level_m"] = self.fields["sea_level_m"].value()
            (folder / "settings.json").write_text(json.dumps(cfg, indent=2))
            ET.indent(xml)
            xml.write(folder / "model.xml", encoding="utf-8", xml_declaration=True)
            g.archive(folder)
            folder.rename(target)
        return target
