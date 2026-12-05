"""Load response and substrate controls for Badlands."""

import numpy as np
import streamlit as st
from badlands_map_editor import map_editor


def flexure_controls(key, display):
    if not st.toggle(
        "Let the plate bend under sediment loading",
        key=key + "flex",
        help="Deposited sediment adds weight; erosion removes it. Flexure spreads the response across neighbouring columns. Enable this when loading is part of your accommodation model.",
    ):
        return None
    response = st.radio(
        "Plate response",
        ["More local", "Regional", "Broader"],
        index=1,
        horizontal=True,
        key=key + "plate",
        help="Higher effective elastic thickness spreads the deflection over a wider area. The three starting scenarios use 10, 35 and 60 km. The Badlands example uses 35 km.",
    )
    te = {"More local": 10.0, "Regional": 35.0, "Broader": 60.0}[response]
    with st.expander("Adjust plate properties"):
        te = st.slider(
            "Effective elastic thickness (km)",
            1.0,
            100.0,
            te,
            key=key + response + "te",
            help="Thickness of the equivalent elastic plate. Use independent constraints where available; 35 km is the Badlands example.",
        )
        rho = st.number_input(
            "Sediment load density (kg/m³)",
            value=2500.0,
            min_value=1000.0,
            max_value=3200.0,
            key=key + "rho",
            help="Denser sediment applies more load for the same thickness. Badlands uses 2,500 kg/m³ by default.",
        )
        mantle = st.number_input(
            "Mantle density (kg/m³)",
            value=3300.0,
            min_value=2500.0,
            max_value=4000.0,
            key=key + "mantle",
            help="Controls the buoyant restoring force beneath the plate. The solver default is 3,300 kg/m³.",
        )
        boundary = st.radio(
            "Plate edges",
            ["Fixed edges", "Mirror across edges"],
            horizontal=True,
            key=key + "edge",
            help="Fixed edges hold displacement and slope at zero. Mirror treats the load pattern as symmetric outside the model. Compare edge sensitivity for a small domain.",
        )
    st.caption(
        f"Effective elastic thickness {te:g} km · loading updated every {display:g} years."
    )
    return dict(
        te_km=te, sediment=rho, mantle=mantle, interval=display, boundary=boundary
    )


def resistance_controls(key, xs, ys, classes):
    if not st.toggle(
        "Map variations in substrate resistance",
        key=key + "erosion",
        help="Give different parts of the starting surface different resistance to fluvial erosion. Begin with a uniform surface or a two-zone contact and paint local changes.",
    ):
        return None
    x = np.broadcast_to(xs, (len(ys), len(xs))).ravel()
    pattern = st.radio(
        "Starting pattern",
        ["Uniform", "West–east contact"],
        horizontal=True,
        key=key + "pattern",
    )
    if classes:
        names = [c["name"] for c in classes]
        if not names:
            raise ValueError("Define the substrate classes first.")

        def rock(side):
            return st.selectbox(
                side + " substrate",
                range(len(names)),
                format_func=lambda i: names[i],
                key=key + side + "rock",
            )

        left = rock("Western" if pattern != "Uniform" else "Surface")
        right = rock("Eastern") if pattern != "Uniform" else left
        st.caption(
            "Paint with class numbers: "
            + ", ".join(f"{i} = {n}" for i, n in enumerate(names))
            + ". Values round to the nearest class."
        )
    else:

        def material(side):
            choices = {"More resistant": 0.25, "Reference": 1.0, "More erodible": 4.0}
            return choices[
                st.selectbox(
                    side + " material",
                    list(choices),
                    index=1 if side != "Eastern" else 2,
                    key=key + side + "material",
                    help="Scenario multipliers of the bulk erodibility: 0.25×, 1× and 4×. Larger values let streams incise more readily for the same discharge and slope.",
                )
            ]

        left = material("Western" if pattern != "Uniform" else "Surface")
        right = material("Eastern") if pattern != "Uniform" else left
    contact = (
        st.slider("Contact position (% across domain)", 0, 100, 50, key=key + "contact")
        if pattern != "Uniform"
        else 50
    )
    base = np.where(x < xs[0] + np.ptp(xs) * contact / 100, left, right).astype(float)
    values, edits = map_editor(
        base,
        xs,
        ys,
        key + ("rocks" if classes else "factor"),
        "Paint substrate map",
        "class ID" if classes else "× reference",
    )
    if classes:
        values = np.rint(values)
        if np.any((values < 0) | (values >= len(classes))):
            raise ValueError(
                "Use one of the displayed class numbers for the substrate map."
            )
    elif np.any(values <= 0):
        raise ValueError("Erodibility multipliers must be positive.")
    return dict(
        values=values,
        kind="class" if classes else "factor",
        recipe=dict(
            pattern=pattern, west=left, east=right, contact_pct=contact, edits=edits
        ),
    )
