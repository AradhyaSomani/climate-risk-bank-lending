"""Climate risk in Indian bank lending: the Phase 5 B dashboard.

    make dashboard            # on data/processed
    make dashboard-sample     # on the contract samples (no data needed)

Each page is a script in app/views; the computing lives in src/cri/dashboard.
"""

import streamlit as st

from cri.dashboard import ui

st.set_page_config(page_title="Climate risk in Indian bank lending", page_icon=":material/flood:",
                   layout="wide", initial_sidebar_state="collapsed")
ui.setup()

pages = [
    st.Page("views/overview.py", title="Overview", icon=":material/space_dashboard:",
            default=True),
    st.Page("views/hazard.py", title="Hazard map", icon=":material/map:", url_path="hazard"),
    st.Page("views/exposure.py", title="Exposure", icon=":material/account_balance:",
            url_path="exposure"),
    st.Page("views/events.py", title="Event explorer", icon=":material/storm:",
            url_path="events"),
    st.Page("views/stress.py", title="Stress test", icon=":material/stacked_line_chart:",
            url_path="stress"),
    st.Page("views/method.py", title="Method", icon=":material/menu_book:", url_path="method"),
]
st.navigation(pages, position="top").run()
ui.footer()
