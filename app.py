"""V3.6.1 entrypoint: elderly-first navigation for the home-care agent."""
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import db
import ui_common as ui

st.set_page_config(
    page_title="居家养老智能体 V3.6.1",
    page_icon=":material/home:",
    layout="wide",
    initial_sidebar_state="collapsed",
)
db.init_db()
ui.init_state()

pages = [
    st.Page("app_pages/elder.py", title="老人端", icon=":material/home:", default=True),
    st.Page("app_pages/family.py", title="家属端", icon=":material/family_restroom:"),
    st.Page("app_pages/memory.py", title="长期记忆", icon=":material/psychology:"),
    st.Page("app_pages/reminders.py", title="提醒任务", icon=":material/alarm:"),
    st.Page("app_pages/debug.py", title="系统调试", icon=":material/bug_report:"),
    st.Page("app_pages/settings.py", title="设置与隐私", icon=":material/settings:"),
]
st.navigation(pages, position="sidebar").run()
