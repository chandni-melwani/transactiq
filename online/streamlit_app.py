"""Start of the online demo. Point Streamlit Community Cloud at this file.

It builds a small copy of the app once, then shows the normal dashboard.
"""

import runpy
import tempfile
from pathlib import Path

import streamlit as st

APP = Path(__file__).parents[1] / "src/transactiq/dashboard/app.py"


@st.cache_resource(show_spinner="Starting the demo. This takes a minute or two.")
def build():
    from transactiq import online

    return online.start(Path(tempfile.mkdtemp(prefix="transactiq-")))


build()
runpy.run_path(str(APP), run_name="__main__")
