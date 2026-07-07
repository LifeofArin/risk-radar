"""Render trusted dashboard HTML without markdown code-block escaping."""

from __future__ import annotations

import streamlit as st


def render_html(fragment: str) -> None:
    """Render HTML fragments that would break st.markdown if indented."""
    cleaned = "".join(line.strip() for line in fragment.splitlines() if line.strip())
    if hasattr(st, "html"):
        st.html(cleaned)
    else:
        st.markdown(cleaned, unsafe_allow_html=True)
