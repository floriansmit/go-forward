"""Badlands-only model editor hosted in the desktop window."""
import os
import sys
from pathlib import Path

import streamlit as st

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "dashboard"), str(root / "scripts")]
from badlands_tab import render_badlands_tab

st.set_page_config(page_title="Badlands Studio", layout="wide")
project = Path(os.environ["BADLANDS_STUDIO_PROJECT"])


def open_result(path):
    request = Path(os.environ["BADLANDS_STUDIO_REQUEST"])
    temp = request.with_suffix(".tmp")
    temp.write_text(str(path.resolve()), encoding="utf-8")
    temp.replace(request)


render_badlands_tab(project, project / "original_grdecl", root, None, open_result, None)
