from __future__ import annotations

import time
from pathlib import Path
import streamlit as st

from src.ai_gen3d.task_cache import get_cache_manager


def main():
	"""预览页面的主函数，显示生成的3D模型结果和下载选项"""
	st.set_page_config(page_title="预览与下载", page_icon="🧊", layout="centered")
	st.title("生成结果预览")
	
	# 添加缓存管理侧边栏
	with st.sidebar:
		st.markdown("#### 📋 任务历史")
		cache_manager = get_cache_manager()
		recent_tasks = cache_manager.get_recent_tasks(10)
		
		if recent_tasks:
			for i, task in enumerate(recent_tasks):
				with st.expander(f"任务 {i+1}: {task.input_type.upper()}", expanded=False):
					st.write(f"**输入内容:** {task.input_content[:50]}{'...' if len(task.input_content) > 50 else ''}")
					st.write(f"**任务ID:** {task.job_id}")
					st.write(f"**状态:** {task.status}")
					st.write(f"**格式:** {task.result_format}")
					st.write(f"**PBR:** {'是' if task.enable_pbr else '否'}")
					st.write(f"**创建时间:** {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(task.created_at))}")
		else:
			st.info("暂无任务历史")
		
		if st.button("🗑️ 清空缓存"):
			cache_manager.clear_cache()
			st.rerun()

	preview_path = st.session_state.get("preview_image_path")
	model_remote = st.session_state.get("model_asset_remote")
	# 本地任意模型文件（优先 file）
	model_file_local = st.session_state.get("model_file_path")

	if not preview_path and not model_file_local and not model_remote:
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
	elif model_remote:
		st.link_button("⬇️ 备用直链下载", url=model_remote, use_container_width=False)
	else:
		st.info("模型文件暂不可用")


if __name__ == "__main__":
	main()


