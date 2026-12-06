"""Run planning controls for the Badlands model builder."""

import hashlib

import numpy as np
import streamlit as st
from badlands_environments import property_script
from badlands_layer_flow import FLOW_FIELDS, HISTORY_FIELDS
from badlands_study import FACTORS


def script_editor(key, classes, histories):
    fields = [
        "BDLTHICK",
        "BDLPALEO",
        "WDEPTH",
        "BDLSLOPE",
        "BDLLAYER",
        "PORO",
        "FACIES",
        "ACTNUM",
        *FLOW_FIELDS,
        *histories,
    ]
    if classes:
        fields.extend(
            ["BDLRATE", "BDLCOV", *[f"BDLP{i + 1}" for i in range(len(classes))]]
        )
    if not st.toggle(
        "Calculate extra grid properties after simulation", key=key + "use"
    ):
        return ""
    examples = {"Water depth": "DEPTHREL = WDEPTH"}
    if classes:
        examples[f"Net thickness of {classes[0]['name']}"] = (
            "NETTHICK = BDLTHICK * BDLP1 / 100"
        )
    if "BDLQMAX" in histories:
        examples["Peak-to-mean river flow"] = "FLOWPEAK = BDLQMAX / BDLQW"
    choice = st.selectbox("Starting calculation", list(examples), key=key + "example")
    upload = st.file_uploader(
        "Load a calculation script", type=["txt"], key=key + "file"
    )
    initial = upload.getvalue().decode("utf-8-sig") if upload else examples[choice]
    text = st.text_area(
        "Property calculations",
        initial,
        key=key + hashlib.sha256(initial.encode()).hexdigest(),
        help="One NAME = formula per line. Use +, −, *, / and parentheses. Later lines may use earlier results. Start a comment with #.",
    )
    st.caption("Available grid properties: " + ", ".join(fields))
    if classes:
        st.caption(
            " · ".join(f"BDLP{i + 1} = {c['name']} (%)" for i, c in enumerate(classes))
        )
    outputs = property_script(text, dict.fromkeys(fields, np.ones(1)), (1,))
    if outputs:
        st.caption("Added to GRDECL: " + ", ".join(outputs))
    st.download_button(
        "Download calculation script",
        text,
        file_name="properties.txt",
        key=key + "download",
    )
    return text


def histories_editor(key):
    selected = st.multiselect(
        "Additional histories to record per layer",
        list(HISTORY_FIELDS),
        format_func=HISTORY_FIELDS.get,
        key=key + "fields",
        help="Choose before running. Time fractions use accepted process-step durations. Peak flow is the maximum at each layer node. Deposition share weights by gross fluvial deposition before later erosion.",
    )
    shallow = 10.0
    if {"BDLSHAL", "BDLDEPSH"}.intersection(selected):
        shallow = st.number_input(
            "Shallow-water depth limit (m)",
            min_value=0.01,
            value=10.0,
            key=key + "depth",
            help="Submerged areas from sea level down to this depth count as shallow. Use a threshold appropriate to your facies interpretation.",
        )
    return selected, shallow


def uncertainty_editor(key):
    if not st.toggle("Set up uncertain inputs for this baseline", key=key + "enabled"):
        return None
    chosen = st.multiselect(
        "Inputs to vary",
        list(FACTORS),
        format_func=lambda k: FACTORS[k][0],
        key=key + "chosen",
    )
    ranges = {}
    for factor in chosen:
        lo, hi = st.slider(
            FACTORS[factor][0] + " range (% of baseline)",
            1,
            300,
            (75, 125),
            key=key + factor,
            help=FACTORS[factor][2],
        )
        if not lo < 100 < hi:
            raise ValueError(
                f"Choose values below and above 100% for {FACTORS[factor][0]}."
            )
        ranges[factor] = [lo, hi]
    st.caption(
        "Prepare the baseline, then open Uncertainty and risk analysis to launch the study. Only inputs active in the baseline are varied."
    )
    return ranges
