"""Reusable helper functions."""
from pathlib import Path

import streamlit as st


def load_css(path: Path) -> None:
    """Add our stylesheet to the page, and say so if the file is missing."""
    if not path.exists():
        st.warning(f"Stylesheet not found: {path.name}")
        return
    st.html(f"<style>{path.read_text(encoding='utf-8')}</style>")
