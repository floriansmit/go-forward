"""Pointer-based editing of regular Badlands input maps."""

from io import StringIO
from pathlib import Path

import numpy as np
import streamlit as st
from badlands_map_ops import edit_grid


def _drawing_component():
    return st.components.v2.component(
        "go_forward_badlands_map",
        html="""<div class="map-tools"><div class="toolbar">
        <label>Operation <select><option>Brush offset</option><option>Brush set</option>
        <option>Polygon fill</option><option>Interpolate picks</option><option>Smooth</option>
        <option>Offset</option><option>Scale</option><option>Lower bound</option><option>Upper bound</option></select></label>
        <label>Value <input type="number" step="any" name="value" value="10"></label>
        <label>Radius (m) <input type="number" step="any" name="radius"></label></div>
        <canvas aria-label="Draw on structural map"></canvas><div class="extent"></div><div class="cursor" aria-label="Map coordinates"></div>
        <div class="toolbar"><button class="apply" type="button">Apply to map</button>
        <button class="clear" type="button">Clear drawing</button><output aria-live="polite"></output></div></div>""",
        css=""".map-tools{color:var(--st-text-color);font:inherit}.toolbar{display:flex;align-items:center;gap:.7rem;flex-wrap:wrap;margin:.5rem 0}
        .toolbar label{display:grid;font-size:.88rem}.toolbar input{width:7rem}
        .toolbar input,.toolbar select,.toolbar button{font:inherit;color:inherit;background:var(--st-background-color);border:1px solid var(--st-border-color);border-radius:.3rem;padding:.3rem .5rem}
        canvas{display:block;max-width:100%;max-height:340px;touch-action:none;cursor:crosshair}.extent,output{font-size:.84rem}""",
        js=Path(__file__).with_name("badlands_map.js").read_text(encoding="utf-8-sig"),
    )


def map_editor(base, xs, ys, key, title, units, *, visible=True):
    # World-coordinate drawings belong to this footprint and geological interval.
    key += f":{xs[0]}:{xs[-1]}:{len(xs)}:{ys[0]}:{ys[-1]}:{len(ys)}"
    hist = st.session_state.setdefault(key + ":history", {"edits": [], "cursor": 0})

    def apply():
        action = st.session_state[key + ":canvas"].edit
        try:
            edit_grid(result, xs, ys, [action])
        except (ValueError, TypeError, KeyError) as exc:
            st.session_state[key + ":error"] = str(exc)
            return
        hist["edits"] = hist["edits"][: hist["cursor"]] + [action]
        hist["cursor"] += 1
        st.session_state[key + ":history"] = hist

    def move(n):
        hist["cursor"] += n
        st.session_state[key + ":history"] = hist

    edits = hist["edits"][: hist["cursor"]]
    result = edit_grid(base, xs, ys, edits) if edits else base
    if visible and st.checkbox(title, key=key + ":open"):
        cols = st.columns([1, 1, 4])
        cols[0].button(
            "Undo", key=key + ":undo", on_click=move, args=(-1,), disabled=not edits
        )
        cols[1].button(
            "Redo",
            key=key + ":redo",
            on_click=move,
            args=(1,),
            disabled=hist["cursor"] >= len(hist["edits"]),
        )
        cols[2].caption(f"{len(edits)} applied operations · values in {units}")
        if error := st.session_state.pop(key + ":error", None):
            st.error(error)
        if edits:
            with st.expander("Applied map operations"):
                st.dataframe(
                    [
                        {
                            "Operation": e["tool"],
                            "Value": e["value"],
                            "Radius (m)": e["radius"],
                            "Picks": len(e["points"]),
                        }
                        for e in edits
                    ],
                    hide_index=True,
                )
        ix = np.linspace(0, len(xs) - 1, min(160, len(xs)), dtype=int)
        iy = np.linspace(0, len(ys) - 1, min(160, len(ys)), dtype=int)
        preview = result.reshape(len(ys), len(xs))[np.ix_(iy, ix)]
        _drawing_component()(
            key=key + ":canvas",
            on_edit_change=apply,
            width="stretch",
            height="content",
            data=dict(
                grid=preview.ravel().tolist(),
                nx=len(ix),
                ny=len(iy),
                xs=[float(xs[0]), float(xs[-1])],
                ys=[float(ys[0]), float(ys[-1])],
                units=units,
                defaultRadius=3 * float(xs[1] - xs[0]),
            ),
        )

        def download():
            x, y = np.meshgrid(xs, ys)
            stream = StringIO()
            np.savetxt(
                stream,
                np.column_stack((x.ravel(), y.ravel(), result)),
                fmt="%.15g",
                delimiter=",",
                header="x_m,y_m,value",
                comments="",
            )
            return stream.getvalue()

        st.download_button(
            "Download edited XYZ grid",
            download,
            file_name="edited_map.csv",
            mime="text/csv",
            key=key + ":xyz",
        )
    return result, edits
