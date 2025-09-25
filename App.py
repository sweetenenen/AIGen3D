from __future__ import annotations

import streamlit as st


# 自定义导航（不分组，仅两个页面）
nav = st.navigation([
	st.Page("Home.py", title="主界面"),
	st.Page("pages/Preview.py", title="结果预览"),
])

nav.run()


