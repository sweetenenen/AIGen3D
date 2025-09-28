from __future__ import annotations

import json
import os
import time
from pathlib import Path

import streamlit as st

from src.ai_gen3d.gen3d_client import Gen3DClient
from src.ai_gen3d.task_cache import get_cache_manager
from dotenv import load_dotenv
from PIL import Image


# 加载 .env（默认读取当前文件同目录下的 .env）
_BASE_DIR = Path(__file__).resolve().parent
load_dotenv(_BASE_DIR / ".env")

OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _set_params_env(result_format: str, enable_pbr: bool) -> None:
	"""设置环境变量以传递生成参数"""

	params = {
		"ResultFormat": result_format,
		"EnablePBR": bool(enable_pbr),
	}
	os.environ["GEN3D_PARAMS_JSON"] = json.dumps(params, ensure_ascii=False)


def _validate_image(file) -> tuple[bool, str]:
	"""验证上传的图片文件是否有效"""
	if file is None:
		return False, "请先上传图片"
	if file.size is None:
		return True, ""
	# 业务限制: <=8MB，分辨率在 [128, 5000]
	if file.size > 8 * 1024 * 1024:
		return False, "图片大小需不超过8MB"
	try:
		img = Image.open(file)
		w, h = img.size
		if w < 128 or h < 128:
			return False, "图片分辨率需不小于128x128"
		if w > 5000 or h > 5000:
			return False, "图片分辨率需不大于5000x5000"
		file.seek(0)
	except Exception:
		return False, "无法读取图片，请更换文件"
	return True, ""


def _render_header():
	"""渲染页面头部，包括标题和页面配置"""
	st.set_page_config(page_title="AIGen3D", page_icon="🧊", layout="centered")
	st.title("AIGen3D")
	st.caption("文生3D / 图生3D 一键生成与下载")
	# 全局按钮样式（加大/圆角），使“开始生成”更显眼
	st.markdown(
		"""
		<style>
			.stButton>button {
				font-size: 18px;
				padding: 0.6rem 1.2rem;
				border-radius: 10px;
			}
		</style>
		""",
		unsafe_allow_html=True,
	)


def _run_generation_blocking(params: dict) -> None:
	"""执行3D模型生成的阻塞流程，包括缓存检查和任务提交"""
	# 检查是否已经被取消
	if not st.session_state.get("processing"):
		return
		
	client = Gen3DClient()
	cache_manager = get_cache_manager()
	meta = None
	cache_hit = False
	
	try:
		_set_params_env(params.get("result_format", "OBJ"), params.get("enable_pbr", False))
		
		# 检查缓存
		if params.get("type") == "text":
			cached_task = cache_manager.find_cached_task(
				"text", 
				params.get("prompt", ""), 
				params.get("result_format", "OBJ"), 
				params.get("enable_pbr", False)
			)
			if cached_task:
				cache_hit = True
				# 缓存命中时，直接查询现有任务，不重新生成
				meta = client.query_job(cached_task.job_id, str(OUTPUT_DIR))
			else:
				# 缓存未命中，执行正常生成流程
				meta = client.generate_from_text(
					params.get("prompt", ""), 
					str(OUTPUT_DIR),
					params.get("result_format", "OBJ"),
					params.get("enable_pbr", False)
				)
		else:
			cached_task = cache_manager.find_cached_task(
				"image", 
				params.get("img_path", ""), 
				params.get("result_format", "OBJ"), 
				params.get("enable_pbr", False)
			)
			if cached_task:
				cache_hit = True
				# 缓存命中时，直接查询现有任务，不重新生成
				meta = client.query_job(cached_task.job_id, str(OUTPUT_DIR))
			else:
				# 缓存未命中，执行正常生成流程
				meta = client.generate(
					params.get("img_path", ""), 
					str(OUTPUT_DIR),
					params.get("result_format", "OBJ"),
					params.get("enable_pbr", False)
				)
	except Exception as e:
		error_msg = str(e)
		# 如果是缓存查询失败，提供更明确的错误信息
		if cache_hit and "查询任务失败" in error_msg:
			st.session_state["gen_error"] = f"缓存任务查询失败: {error_msg}。可能是API配置问题或任务已过期，请检查配置后重试。"
		else:
			st.session_state["gen_error"] = error_msg
	finally:
		st.session_state["processing"] = False
	# 将结果暂存，供弹窗结束后判断展示
	st.session_state["last_meta"] = meta


@st.dialog("正在生成中")
def _processing_dialog(params: dict):
	"""显示生成进度的对话框，包括缓存状态和错误处理"""
	st.subheader("请稍候，正在生成3D模型…")
	
	# 先检查缓存状态
	cache_manager = get_cache_manager()
	cached_task = None
	if params.get("type") == "text":
		cached_task = cache_manager.find_cached_task(
			"text", 
			params.get("prompt", ""), 
			params.get("result_format", "OBJ"), 
			params.get("enable_pbr", False)
		)
	else:
		cached_task = cache_manager.find_cached_task(
			"image", 
			params.get("img_path", ""), 
			params.get("result_format", "OBJ"), 
			params.get("enable_pbr", False)
		)
	
	# 显示缓存信息
	if cached_task:
		st.info(f"💾 缓存命中！使用已存在的任务: {cached_task.job_id}")
	else:
		st.info("🆕 创建新任务...")
	
	with st.spinner("生成中 …"):
		_run_generation_blocking(params)

	# 生成完成后依据结果决定行为
	err = st.session_state.get("gen_error")
	meta = st.session_state.get("last_meta")
	if err:
		st.error(f"生成失败：{err}")
		# 只有在发生错误时才显示取消按钮
		if st.button("❌ 取消生成", key="cancel_generation"):
			# 立即设置 processing = False 并清理状态
			st.session_state["processing"] = False
			for key in ["gen_error", "last_meta", "cache_hit", "proc_params"]:
				if key in st.session_state:
					del st.session_state[key]
			st.rerun()
		return

	if isinstance(meta, dict):
		submit_resp = meta.get("submit_response")
		final_query = meta.get("final_query")
		status_val = None
		if isinstance(final_query, dict):
			resp = final_query.get("Response") if isinstance(final_query.get("Response"), dict) else final_query
			status_val = (resp.get("Status") or resp.get("status") or "").lower()
		# 文生3D：硅基流动判断为实体不明确时，留在弹窗并提示，不跳转
		if meta.get("status") == "INVALID":
			st.error(meta.get("error_message") or "实体不明确，请重新输入")
			# 只有在发生错误时才显示取消按钮
			if st.button("❌ 取消生成", key="cancel_invalid"):
				# 立即设置 processing = False 并清理状态
				st.session_state["processing"] = False
				for key in ["gen_error", "last_meta", "cache_hit", "proc_params"]:
					if key in st.session_state:
						del st.session_state[key]
				st.rerun()
			return
		if (isinstance(submit_resp, dict) and submit_resp.get("error")) or status_val == "fail":
			if isinstance(submit_resp, dict) and submit_resp.get("error"):
				msg = submit_resp.get("error")
			else:
				msg = "服务繁忙或失败，请稍后再试"
			st.error(f"提交失败：{msg}")
			# 只有在发生错误时才显示取消按钮
			if st.button("❌ 取消生成", key="cancel_fail"):
				# 立即设置 processing = False 并清理状态
				st.session_state["processing"] = False
				for key in ["gen_error", "last_meta", "cache_hit", "proc_params"]:
					if key in st.session_state:
						del st.session_state[key]
				st.rerun()
			return
		# 成功则跳转
		st.session_state["last_meta"] = None
		_handle_result_and_redirect(meta)


def main():
	"""主函数，渲染整个应用界面和处理用户交互"""
	_render_header()
	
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
	
	# 若处于生成中，则以对话框阻塞界面并执行
	if st.session_state.get("processing"):
		params = st.session_state.get("proc_params", {}) or {}
		_processing_dialog(params)
		st.stop()
	

	# 选项卡切换
	mode = st.segmented_control(
		"选择模式",
		options=["文生3D", "图生3D"],
		default="文生3D",
	)

	client = Gen3DClient()

	if mode == "文生3D":
		# 1) 顶部：提示词
		prompt = st.text_area("提示词", height=120, placeholder="描述你想生成的3D对象，需明确单个主体，例如：一只白色的小猫")
		# 2) 模型格式
		result_format = st.selectbox(
			"模型格式",
			["OBJ", "GLB", "STL", "USDZ", "FBX", "MP4"],
			index=0,
		)
		# 3) 最下方：开启PBR
		enable_pbr = st.toggle("开启PBR材质", value=False)
		generate = st.button("🚀 开始生成")
		if generate:
			if not prompt.strip():
				st.error("请填写提示词")
				return
			# 设置处理状态并在下一次重绘中以模态框执行
			st.session_state["processing"] = True
			st.session_state["proc_params"] = {
				"type": "text",
				"prompt": prompt,
				"result_format": result_format,
				"enable_pbr": enable_pbr,
			}
			st.rerun()

	else:
		# 1) 顶部：上传图片
		uploaded = st.file_uploader("上传图片(支持png/jpg/jpeg/webp, 分辨率128-5000, ≤8MB)", type=["png", "jpg", "jpeg", "webp"])
		# 2) 模型格式
		result_format = st.selectbox(
			"模型格式",
			["OBJ", "GLB", "STL", "USDZ", "FBX", "MP4"],
			index=0,
		)
		# 3) 最下方：开启PBR
		enable_pbr = st.toggle("开启PBR材质", value=False)
		generate = st.button("🚀 开始生成")
		if generate:
			ok, msg = _validate_image(uploaded)
			if not ok:
				st.error(msg)
				return
			# 将临时文件保存到本地供后端读取（统一转存为 PNG，保证格式合规）
			tmp_dir = OUTPUT_DIR / "_tmp_uploads"
			tmp_dir.mkdir(parents=True, exist_ok=True)
			img = Image.open(uploaded).convert("RGBA") if uploaded.type == "image/webp" else Image.open(uploaded).convert("RGB")
			stem = Path(uploaded.name).stem
			img_path = tmp_dir / f"{stem}.png"
			img.save(img_path, format="PNG", optimize=True)
			uploaded.seek(0)
			# 设置处理状态并在下一次重绘中以模态框执行
			st.session_state["processing"] = True
			st.session_state["proc_params"] = {
				"type": "image",
				"img_path": str(img_path),
				"result_format": result_format,
				"enable_pbr": enable_pbr,
			}
			st.rerun()


def _handle_result_and_redirect(meta: dict) -> None:
	"""处理生成结果并跳转到预览页面"""
	# 失败或服务繁忙处理
	submit_resp = meta.get("submit_response")
	final_query = meta.get("final_query")
	status_val = None
	if isinstance(final_query, dict):
		resp = final_query.get("Response") if isinstance(final_query.get("Response"), dict) else final_query
		status_val = resp.get("Status") or resp.get("status")
	if isinstance(submit_resp, dict) and submit_resp.get("error"):
		err = submit_resp.get("error")
		st.error(f"提交失败：{err}")
		return
	if (status_val or "").lower() == "fail":
		st.error("服务繁忙或失败，请稍后再试")
		return

	artifacts = meta.get("artifacts") or {}
	local = artifacts.get("local") or {}
	remote = artifacts.get("remote") or {}
	preview_path = local.get("preview_image")
	model_path = local.get("model_file")

	# 将结果写入 session state 并跳转到预览页
	st.session_state["preview_image_path"] = preview_path
	st.session_state["model_file_path"] = model_path
	st.session_state["model_asset_remote"] = (remote.get("asset") if isinstance(remote, dict) else None)
	st.switch_page("pages/Preview.py")


if __name__ == "__main__":
	main()


