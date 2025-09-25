from __future__ import annotations

from pathlib import Path
import streamlit as st


def main():
	st.set_page_config(page_title="预览与下载", page_icon="🧊", layout="centered")
	st.title("生成结果预览")

	preview_path = st.session_state.get("preview_image_path")
	zip_remote = st.session_state.get("model_asset_remote")
	# 本地任意模型文件（优先 file）
	model_file_local = st.session_state.get("model_file_path")

	if not preview_path and not model_file_local:
		st.warning("暂无生成结果，请先在主页生成。")
		return

	col1, col2 = st.columns([3, 2])
	with col1:
		if preview_path and Path(preview_path).exists():
			st.image(preview_path, caption="预览图", width="stretch")
		else:
			st.info("预览图暂不可用")
	with col2:
		pass

	st.markdown(
		"""
		<style>
			div.stButton > button,
			div.stDownloadButton > button,
			div.stLinkButton > a {
				font-size: 18px;
				padding: 0.6rem 1.2rem;
				border-radius: 10px;
			}
		</style>
		""",
		unsafe_allow_html=True,
	)

	if model_file_local and Path(model_file_local).exists() and Path(model_file_local).stat().st_size > 0:
		st.download_button(
			label="⬇️ 下载模型文件",
			data=Path(model_file_local).read_bytes(),
			file_name=Path(model_file_local).name,
			mime="application/octet-stream",
			use_container_width=False,
		)
	elif zip_remote:
		st.link_button("⬇️ 备用直链下载", url=zip_remote, use_container_width=False)
	else:
		st.info("模型文件暂不可用")


if __name__ == "__main__":
	main()


