"""Build depositional environments from sediment mixtures and other cell properties."""

import re
import numpy as np
import streamlit as st
from badlands_environments import COMPARE, MISSING, environments, expression

LABELS = {
    "BDLPALEO": "Depositional elevation (m)",
    "WDEPTH": "Water depth (m, positive offshore)",
    "BDLTHICK": "Modelled layer thickness (m)",
    "FITTHICK": "Seismic-fitted thickness (m)",
    "PORO": "Porosity (fraction)",
    "BDLLAYER": "Depositional layer number",
    "BDLSLOPE": "Depositional surface slope (degrees)",
    "BDLRATE": "Preserved accumulation rate (m/Myr)",
    "BDLCOV": "Composition coverage (%)",
}


def environment_editor(props, active, manifest, project, key):
    classes = manifest.get("sediment_properties", {})
    labels = dict(LABELS, **{k: f"{v} (%)" for k, v in classes.items()})
    labels.update(manifest.get("flow_properties", {}))
    labels.update({name:name for name in manifest.get("calculated_properties", [])})
    fields = {k: np.asarray(v, float) for k, v in props.items() if k in labels}
    fields["WDEPTH"] = -fields["BDLPALEO"]
    for name in manifest.get("calculated_properties", []):
        fields[name] = np.where(fields[name] == MISSING, np.nan, fields[name])
    for k in [*classes, *manifest.get("flow_properties", {})]:
        fields[k] = np.where(fields[k] >= 0, fields[k], np.nan)
    if classes:
        count = np.count_nonzero(active & (fields["BDLCOV"] < 100 - 1e-8))
        st.caption(
            f"Composition is available for {int(active.sum()) - count:,} of {active.sum():,} active cells. Missing composition cannot satisfy a sediment-percentage condition."
        )
    else:
        st.info(
            "For sediment percentages, enable class tracking and export a snapshot from a newly prepared run. This grid supports environments based on its available properties."
        )
    if manifest.get("flow_properties"):
        st.caption(
            "Water discharge combines upstream runoff and inlet water. Sediment load measures transported sediment. Gross fluvial erosion measures material removed locally. Values are averaged over simulated timesteps in each layer."
        )
    previous = manifest.get("environment_calculator", {})
    formulas = []
    with st.expander("Calculate properties"):
        st.caption(
            "Use these keywords with +, −, *, / and parentheses. Fractions of tracked sediment are shown as percentages from 0 to 100."
        )
        st.table([{"Keyword": k, "Property": labels[k]} for k in fields])
        n = st.number_input(
            "Calculated properties",
            0,
            16,
            len(previous.get("formulas", [])),
            key=key + "nf",
        )
        for i in range(n):
            old = (previous.get("formulas", []) + [{}] * n)[i]
            cols = st.columns([1, 2])
            name = (
                cols[0]
                .text_input(
                    "Grid keyword", old.get("name", f"CALC{i + 1}"), key=key + f"n{i}"
                )
                .strip()
                .upper()
            )
            formula = cols[1].text_input(
                "Formula",
                old.get("formula", "BDLTHICK * 1.0"),
                key=key + f"f{i}",
                help="Example: BDLP1 + BDLP2 combines two class percentages. Division by zero produces an unknown value.",
            )
            old_names = {r["name"] for r in previous.get("formulas", [])}
            if (
                not re.fullmatch(r"[A-Z][A-Z0-9_]{0,7}", name)
                or name in fields
                or (name in props and name not in old_names)
                or name
                in {
                    "ACTNUM",
                    "FACIES",
                    "COORD",
                    "ZCORN",
                    "SPECGRID",
                    "MAPAXES",
                    "GRIDUNIT",
                    "MAPUNITS",
                }
            ):
                raise ValueError(
                    "Choose a unique grid keyword of up to eight characters."
                )
            fields[name] = expression(formula, fields, active.shape)
            labels[name] = name
            formulas.append(dict(name=name, formula=formula))
            valid = active & np.isfinite(fields[name])
            if valid.any():
                st.caption(
                    f"{name} ranges from {fields[name][valid].min():.4g} to {fields[name][valid].max():.4g} across {valid.sum():,} cells."
                )
            else:
                st.caption("No active cells have a defined result.")
    st.caption(
        "Rules are applied from top to bottom. The first match sets the environment. Every remaining active cell receives the fallback class."
    )
    existing = project.get("facies_names", {})
    if existing:
        with st.expander("Project facies codes"):
            st.table([{"Code": k, "Name": v} for k, v in existing.items()])
    first = (
        max(
            [
                0,
                *map(int, existing),
                *map(int, manifest.get("facies_codes", {}).values()),
            ]
        )
        + 1
    )
    count = st.number_input(
        "Environment rules", 1, 32, len(previous.get("rules", [])) or 1, key=key + "nr"
    )
    sand = next((k for k, v in classes.items() if "sand" in v.lower()), None)

    def identity(default, k):
        cols = st.columns([3, 1, 1])
        return dict(
            name=cols[0]
            .text_input("Environment name", default["name"], key=k + "name")
            .strip(),
            color=cols[1].color_picker("Colour", default["color"], key=k + "color"),
            code=cols[2].number_input(
                "FDM code", min_value=1, value=int(default["code"]), key=k + "code"
            ),
        )

    rules = []
    for i in range(count):
        seed = [
            dict(field="WDEPTH", operator="at least", value=0.0),
            dict(field="WDEPTH", operator="at most", value=30.0),
        ]
        if sand:
            seed.append(dict(field=sand, operator="at least", value=60.0))
        default = dict(
            name=("Sand-rich shallow marine" if sand else "Shallow marine")
            if i == 0
            else f"Environment {i + 1}",
            code=first + i + 1,
            color="#dcb651",
            match="All",
            conditions=seed if i == 0 else [seed[0]],
        )
        if i == 1:
            mud = next(
                (
                    k
                    for k, v in classes.items()
                    if "mud" in v.lower() or "shale" in v.lower()
                ),
                None,
            )
            default.update(
                name="Mud-rich offshore" if mud else "Offshore",
                color="#6788a4",
                conditions=[dict(field="WDEPTH", operator="above", value=30.0)],
            )
            if mud:
                default["conditions"].append(
                    dict(field=mud, operator="at least", value=60.0)
                )
        if i == 2:
            default.update(
                name="Terrestrial",
                color="#729069",
                conditions=[dict(field="WDEPTH", operator="below", value=0.0)],
            )
        old = previous.get("rules", [])
        if i < len(old):
            default = old[i]
        k = key + f"rule{i}"
        with st.expander(f"Priority {i + 1} · {default['name']}", expanded=i == 0):
            r = identity(default, k)
            r["match"] = st.radio(
                "Conditions to satisfy",
                ["All", "Any"],
                index=int(default["match"] == "Any"),
                horizontal=True,
                key=k + "match",
            )
            n = st.number_input(
                "Conditions", 1, 16, len(default["conditions"]), key=k + "nc"
            )
            r["conditions"] = []
            for j in range(n):
                c = (default["conditions"] + [seed[0]] * n)[j]
                cols = st.columns([2, 1, 1])
                options = list(fields)
                field = cols[0].selectbox(
                    "Property",
                    options,
                    index=options.index(c["field"]) if c["field"] in options else 0,
                    format_func=labels.get,
                    key=k + f"p{j}",
                )
                op = cols[1].selectbox(
                    "Comparison",
                    list(COMPARE),
                    index=list(COMPARE).index(c["operator"]),
                    key=k + f"o{j}",
                )
                value = cols[2].number_input(
                    "Threshold", value=float(c["value"]), format="%.6g", key=k + f"v{j}"
                )
                r["conditions"].append(dict(field=field, operator=op, value=value))
        rules.append(r)
    with st.expander("Fallback environment"):
        fallback = identity(
            previous.get(
                "fallback",
                dict(
                    name="Other deposits",
                    color="#888888",
                    code=first,
                ),
            ),
            key + "fallback",
        )
    facies, definitions = environments(fields, active, rules, fallback)
    for old in previous.get("formulas", []):
        props.pop(old["name"], None)
    for f in formulas:
        v = fields[f["name"]]
        props[f["name"]] = np.where(np.isfinite(v), v, MISSING)
    props["Facies"] = facies
    recipe = dict(formulas=formulas, rules=rules, fallback=fallback)
    manifest.update(
        environment_calculator=recipe,
        facies_method="Ordered multi-property environment rules",
        facies_definitions=definitions,
        facies_codes={v["name"]: int(k) for k, v in definitions.items()},
    )
    st.table(
        [
            {
                "Environment": d["name"],
                "Active cells": int(np.count_nonzero(active & (facies == int(k)))),
            }
            for k, d in definitions.items()
        ]
    )
    return definitions
