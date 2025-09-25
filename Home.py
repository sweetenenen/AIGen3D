from __future__ import annotations

import json
import os
from pathlib import Path

import streamlit as st

from src.ai_gen3d.gen3d_client import Gen3DClient
from dotenv import load_dotenv
from PIL import Image


# 加载 .env（默认读取当前文件同目录下的 .env）
_BASE_DIR = Path(__file__).resolve().parent
load_dotenv(_BASE_DIR / ".env")

OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _set_params_env(result_format: str, enable_pbr: bool) -> None:

	params = {
		"ResultFormat": result_format,
		"EnablePBR": bool(enable_pbr),
	}
	os.environ["GEN3D_PARAMS_JSON"] = json.dumps(params, ensure_ascii=False)


def _validate_image(file) -> tuple[bool, str]:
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
	client = Gen3DClient()
	meta = None
	try:
		_set_params_env(params.get("result_format", "OBJ"), params.get("enable_pbr", False))
		if params.get("type") == "text":
			meta = client.generate_from_text(params.get("prompt", ""), str(OUTPUT_DIR))
		else:
			meta = client.generate(params.get("img_path", ""), str(OUTPUT_DIR))
	except Exception as e:
		st.session_state["gen_error"] = str(e)
	finally:
		st.session_state["processing"] = False
	# 将结果暂存，供弹窗结束后判断展示
	st.session_state["last_meta"] = meta


@st.dialog("正在生成中")
def _processing_dialog(params: dict):
	st.subheader("请稍候，正在生成3D模型…")
	with st.spinner("生成中 …"):
		_run_generation_blocking(params)

	# 生成完成后依据结果决定行为
	err = st.session_state.get("gen_error")
	meta = st.session_state.get("last_meta")
	if err:
		st.error(f"生成失败：{err}")
		if st.button("❌ 取消任务并刷新"):
			st.session_state["gen_error"] = None
			st.session_state["last_meta"] = None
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
			if st.button("❌ 取消任务并重试"):
				st.session_state["last_meta"] = None
				st.rerun()
			return
		if (isinstance(submit_resp, dict) and submit_resp.get("error")) or status_val == "fail":
			msg = submit_resp.get("error") if isinstance(submit_resp, dict) else "服务繁忙或失败，请稍后再试"
			st.error(f"提交失败：{msg}")
			if st.button("❌ 取消任务并重试"):
				st.session_state["last_meta"] = None
				st.rerun()
			return
		# 成功则跳转
		st.session_state["last_meta"] = None
		_handle_result_and_redirect(meta)


def main():
	_render_header()
	# 若处于生成中，则以对话框阻塞界面并执行
	if st.session_state.get("processing"):
		params = st.session_state.get("proc_params", {}) or {}
		_processing_dialog(params)
		st.stop()

	# 选项卡切换
	mode = st.segmented_control(
		"选择模式",
		options=["文生3D", "图生3D"],
		default="图生3D",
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
	model_path = local.get("model_file") or local.get("model_zip")

	# 将结果写入 session state 并跳转到预览页
	st.session_state["preview_image_path"] = preview_path
	st.session_state["model_file_path"] = model_path
	st.session_state["model_asset_remote"] = (remote.get("asset") if isinstance(remote, dict) else None)
	st.switch_page("pages/Preview.py")


if __name__ == "__main__":
	main()


