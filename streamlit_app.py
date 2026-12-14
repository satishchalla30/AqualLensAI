"""Streamlit entrypoint: streamlit run streamlit_app.py"""

import runpy

runpy.run_module("aqualens.ui", run_name="__main__")
