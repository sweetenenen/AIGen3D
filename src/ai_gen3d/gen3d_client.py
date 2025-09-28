from __future__ import annotations

import json
import os
import base64
import time
from pathlib import Path
from typing import Dict, Any, Optional
from urllib.request import urlopen
from urllib.parse import urlparse
import os as _os

from .task_cache import get_cache_manager


class Gen3DClient:
	r'''3D生成客户端封装（仅腾讯混元生3D）。'''

	def __init__(self):
		"""初始化3D生成客户端，设置缓存管理器"""
		self.cache_manager = get_cache_manager()

	def generate(self, image_path: str, output_dir: str, result_format: str = "OBJ", enable_pbr: bool = False) -> Dict[str, Any]:
		r'''根据输入图片触发3D生成（腾讯混元生3D）。'''
		return self._generate_via_tencent(image_path=image_path, output_dir=output_dir, result_format=result_format, enable_pbr=enable_pbr)

	def generate_from_text(self, prompt: str, output_dir: str, result_format: str = "OBJ", enable_pbr: bool = False) -> Dict[str, Any]:
		r'''根据输入文本触发3D生成（腾讯混元生3D）。'''
		return self._generate_text_via_tencent(prompt=prompt, output_dir=output_dir, result_format=result_format, enable_pbr=enable_pbr)

	# 占位实现已移除，项目仅保留腾讯混元生3D调用

	def _read_image_bytes(self, image_path: str) -> bytes:
		r'''读取本地图片字节。

		限制:
		- 仅支持本地路径；若为URL将抛出异常
		'''
		if image_path.startswith("http://") or image_path.startswith("https://"):
			raise ValueError("当前仅支持本地文件输入，不支持URL。请提供本地图片路径。")
		return Path(image_path).read_bytes()

	def _download_file(self, url: str, dest_path: Path) -> Optional[str]:
		r'''下载远程文件到本地。

		参数:
		- url: 远程直链
		- dest_path: 本地保存路径

		返回:
		- 成功: 本地路径字符串
		- 失败: None
		'''
		try:
			with urlopen(url) as resp:  # nosec - 受控的第三方直链下载
				data = resp.read()
			dest_path.parent.mkdir(parents=True, exist_ok=True)
			dest_path.write_bytes(data)
			return str(dest_path)
		except Exception:
			return None
	
	def _get_file_extension_from_url(self, url: str) -> str:
		"""从URL中提取文件扩展名"""
		try:
			# 移除查询参数
			url_without_params = url.split('?')[0]
			# 提取扩展名
			ext = Path(url_without_params).suffix
			return ext if ext else '.bin'  # 默认扩展名
		except Exception:
			return '.bin'

	def _extract_body_and_status(self, resp: Any) -> tuple[Dict[str, Any], Optional[str]]:
		r'''从查询响应中提取主体与状态字段。

		兼容两类结构:
		- 顶层含 Response 包裹
		- 顶层直接返回字段
		'''
		resp_obj: Dict[str, Any] = resp if isinstance(resp, dict) else {}
		resp_body = resp_obj.get("Response")
		if not isinstance(resp_body, dict):
			resp_body = resp_obj
		status_raw = None
		if isinstance(resp_body, dict):
			if "Status" in resp_body:
				status_raw = resp_body["Status"]
			elif "status" in resp_body:
				status_raw = resp_body["status"]
		return resp_body, status_raw

	def _generate_via_tencent(self, image_path: str, output_dir: str, result_format: str = "OBJ", enable_pbr: bool = False) -> Dict[str, Any]:
		r'''混元生3D路径: 构造参数、提交任务、轮询查询、在DONE时下载产物并落盘元数据。'''
		from .providers.tencent_ai3d import TencentAI3DProvider

		# 读取用户透传参数（若有）
		raw_params: Dict[str, Any] = {}
		params_json = os.getenv("GEN3D_PARAMS_JSON")
		if params_json:
			try:
				raw_params = json.loads(params_json)
			except Exception:
				raw_params = {}

		# 构造官方示例的三个字段
		image_bytes = self._read_image_bytes(image_path)
		image_b64 = base64.b64encode(image_bytes).decode("utf-8")
		params: Dict[str, Any] = {
			"ImageBase64": image_b64,
			"ResultFormat": raw_params.get("ResultFormat", result_format),
			"EnablePBR": raw_params.get("EnablePBR", enable_pbr),
		}

		provider = TencentAI3DProvider()
		print("[Gen3D] 提交任务...")
		submit_resp = provider.submit_hunyuan_to_3d_rapid(params)

		# 提交失败直接返回
		if not isinstance(submit_resp, dict) or submit_resp.get("error"):
			out_dir = Path(output_dir)
			out_dir.mkdir(parents=True, exist_ok=True)
			meta = {
				"provider": "tencent",
				"request_params": {**params, "ImageBase64": "<omitted>"},
				"submit_response": submit_resp,
				"final_query": None,
				"artifacts": {},
			}
			(out_dir / "result_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
			return meta

		job_id = submit_resp.get("JobId") if isinstance(submit_resp, dict) else None
		final_query = None
		status_upper = None
		status_raw = None
		if job_id:
			# 保存任务到缓存
			self.cache_manager.add_task(
				input_type="image",
				input_content=image_path,
				job_id=job_id,
				result_format=result_format,
				enable_pbr=enable_pbr,
				output_dir=output_dir,
				status="pending"
			)
			
			print(f"[Gen3D] 任务已提交，JobId={job_id}，开始轮询(WAIT/RUN/FAIL/DONE)...")
			poll_interval = float(os.getenv("GEN3D_POLL_INTERVAL", "3"))
			poll_timeout = float(os.getenv("GEN3D_POLL_TIMEOUT", "300"))
			poll_max = int(os.getenv("GEN3D_POLL_MAX_ATTEMPTS", "120"))
			start = time.time()
			attempt = 0
			while True:
				attempt += 1
				final_query = provider.query_hunyuan_to_3d_rapid(job_id)
				resp_body, status_raw = self._extract_body_and_status(final_query)
				status_upper = (status_raw or "").upper()
				print(f"[Gen3D] 第{attempt}次查询，Status={status_raw if status_raw is not None else '空(未返回 Status 字段)'}")
				if status_upper in {"DONE", "FAIL"}:
					# 更新缓存中的任务状态
					self.cache_manager.update_task_status(job_id, status_upper.lower())
					break
				if time.time() - start > poll_timeout or attempt >= poll_max:
					print("[Gen3D] 轮询终止：达到超时或最大次数限制。")
					self.cache_manager.update_task_status(job_id, "timeout")
					break
				time.sleep(poll_interval)

		# 仅在 DONE 时下载产物
		artifacts: Dict[str, Any] = {}
		if status_upper == "DONE" and isinstance(final_query, dict):
			resp_body, _ = self._extract_body_and_status(final_query)
			files = resp_body.get("ResultFile3Ds") or []
			if files:
				first = files[0] or {}
				preview_url = first.get("PreviewImageUrl")
				asset_url = first.get("Url")
				
				# 下载文件到本地
				local_artifacts = {}
				if preview_url:
					preview_path = Path(output_dir) / "preview.png"
					if self._download_file(preview_url, preview_path):
						local_artifacts["preview_image"] = str(preview_path)
				
				if asset_url:
					# 使用原始文件扩展名
					file_ext = self._get_file_extension_from_url(asset_url)
					model_path = Path(output_dir) / f"model{file_ext}"
					if self._download_file(asset_url, model_path):
						local_artifacts["model_file"] = str(model_path)
				
				artifacts = {
					"type": first.get("Type"),
					"remote": {"preview": preview_url, "asset": asset_url},
					"local": local_artifacts,
				}

		out_dir = Path(output_dir)
		out_dir.mkdir(parents=True, exist_ok=True)
		meta = {
			"provider": "tencent",
			"request_params": {**params, "ImageBase64": "<omitted>"},
			"submit_response": submit_resp,
			"final_query": final_query,
			"artifacts": artifacts,
		}
		(out_dir / "result_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
		return meta

	def _generate_text_via_tencent(self, prompt: str, output_dir: str, result_format: str = "OBJ", enable_pbr: bool = False) -> Dict[str, Any]:
		r'''混元生3D路径(文本): 构造参数、提交任务、轮询查询、在DONE时下载产物并落盘元数据。'''
		from .providers.tencent_ai3d import TencentAI3DProvider
		from .siliconflow_client import generate_augmented_prompt

		# 读取用户透传参数（若有）
		raw_params: Dict[str, Any] = {}
		params_json = os.getenv("GEN3D_PARAMS_JSON")
		if params_json:
			try:
				raw_params = json.loads(params_json)
			except Exception:
				raw_params = {}

		# 若硅基流动返回内容，则用其作为最终 Prompt
		aug = generate_augmented_prompt(prompt)
		# 当硅基流动判断为实体不明确时，提前返回并提示用户
		if isinstance(aug, str) and ("实体不明" in aug or "实体不明确" in aug):
			out_dir = Path(output_dir)
			out_dir.mkdir(parents=True, exist_ok=True)
			meta = {
				"provider": "tencent",
				"request_params": {"Prompt": "<omitted>"},
				"submit_response": None,
				"final_query": None,
				"artifacts": {},
				"status": "INVALID",
				"error_message": "实体不明确，请重新输入",
			}
			(out_dir / "result_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
			return meta
		final_prompt = aug.strip() if isinstance(aug, str) and aug.strip() else prompt
		print(f"[Gen3D] 最终 Prompt(调试): {final_prompt}")

		# 构造三个字段：Prompt/ResultFormat/EnablePBR
		params: Dict[str, Any] = {
			"Prompt": final_prompt,
			"ResultFormat": raw_params.get("ResultFormat", result_format),
			"EnablePBR": raw_params.get("EnablePBR", enable_pbr),
		}

		provider = TencentAI3DProvider()
		print("[Gen3D] 提交文本任务...")
		submit_resp = provider.submit_hunyuan_to_3d_rapid(params)

		# 提交失败直接返回
		if not isinstance(submit_resp, dict) or submit_resp.get("error"):
			out_dir = Path(output_dir)
			out_dir.mkdir(parents=True, exist_ok=True)
			meta = {
				"provider": "tencent",
				"request_params": {**params, "Prompt": "<omitted>"},
				"submit_response": submit_resp,
				"final_query": None,
				"artifacts": {},
			}
			(out_dir / "result_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
			return meta

		job_id = submit_resp.get("JobId") if isinstance(submit_resp, dict) else None
		final_query = None
		status_upper = None
		status_raw = None
		if job_id:
			# 保存任务到缓存
			self.cache_manager.add_task(
				input_type="text",
				input_content=prompt,
				job_id=job_id,
				result_format=result_format,
				enable_pbr=enable_pbr,
				output_dir=output_dir,
				status="pending"
			)
			
			print(f"[Gen3D] 任务已提交，JobId={job_id}，开始轮询(WAIT/RUN/FAIL/DONE)...")
			poll_interval = float(os.getenv("GEN3D_POLL_INTERVAL", "3"))
			poll_timeout = float(os.getenv("GEN3D_POLL_TIMEOUT", "300"))
			poll_max = int(os.getenv("GEN3D_POLL_MAX_ATTEMPTS", "120"))
			start = time.time()
			attempt = 0
			while True:
				attempt += 1
				final_query = provider.query_hunyuan_to_3d_rapid(job_id)
				resp_body, status_raw = self._extract_body_and_status(final_query)
				status_upper = (status_raw or "").upper()
				print(f"[Gen3D] 第{attempt}次查询，Status={status_raw if status_raw is not None else '空(未返回 Status 字段)'}")
				if status_upper in {"DONE", "FAIL"}:
					# 更新缓存中的任务状态
					self.cache_manager.update_task_status(job_id, status_upper.lower())
					break
				if time.time() - start > poll_timeout or attempt >= poll_max:
					print("[Gen3D] 轮询终止：达到超时或最大次数限制。")
					self.cache_manager.update_task_status(job_id, "timeout")
					break
				time.sleep(poll_interval)

		# 仅在 DONE 时下载产物
		artifacts: Dict[str, Any] = {}
		if status_upper == "DONE" and isinstance(final_query, dict):
			resp_body, _ = self._extract_body_and_status(final_query)
			files = resp_body.get("ResultFile3Ds") or []
			if files:
				first = files[0] or {}
				preview_url = first.get("PreviewImageUrl")
				asset_url = first.get("Url")
				
				# 下载文件到本地
				local_artifacts = {}
				if preview_url:
					preview_path = Path(output_dir) / "preview.png"
					if self._download_file(preview_url, preview_path):
						local_artifacts["preview_image"] = str(preview_path)
				
				if asset_url:
					# 使用原始文件扩展名
					file_ext = self._get_file_extension_from_url(asset_url)
					model_path = Path(output_dir) / f"model{file_ext}"
					if self._download_file(asset_url, model_path):
						local_artifacts["model_file"] = str(model_path)
				
				artifacts = {
					"type": first.get("Type"),
					"remote": {"preview": preview_url, "asset": asset_url},
					"local": local_artifacts,
				}

		out_dir = Path(output_dir)
		out_dir.mkdir(parents=True, exist_ok=True)
		meta = {
			"provider": "tencent",
			"request_params": {**params, "Prompt": "<omitted>"},
			"submit_response": submit_resp,
			"final_query": final_query,
			"artifacts": artifacts,
		}
		(out_dir / "result_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
		return meta

	def query_job(self, job_id: str, output_dir: str) -> Dict[str, Any]:
		r'''仅根据 JobId 查询一次任务状态；在 DONE 时下载产物并落盘元数据(混元生3D)。'''
		from .providers.tencent_ai3d import TencentAI3DProvider
		provider = TencentAI3DProvider()
		print(f"[Gen3D] 查询任务，JobId={job_id} ...")
		final_query = provider.query_hunyuan_to_3d_rapid(job_id)
		
		# 检查API调用是否出错
		if isinstance(final_query, dict) and final_query.get("error"):
			error_msg = final_query.get("error", "未知错误")
			raise Exception(f"查询任务失败 (JobId: {job_id}): {error_msg}")
		
		resp_body, status_raw = self._extract_body_and_status(final_query)
		status_upper = (status_raw or "").upper()
		print(f"[Gen3D] 查询结果，Status={status_raw if status_raw is not None else '空(未返回 Status 字段)'}")

		artifacts: Dict[str, Any] = {}
		if status_upper == "DONE":
			files = resp_body.get("ResultFile3Ds") or []
			if files:
				first = files[0] or {}
				preview_url = first.get("PreviewImageUrl")
				asset_url = first.get("Url")
				
				# 下载文件到本地
				local_artifacts = {}
				if preview_url:
					preview_path = Path(output_dir) / "preview.png"
					if self._download_file(preview_url, preview_path):
						local_artifacts["preview_image"] = str(preview_path)
				
				if asset_url:
					# 使用原始文件扩展名
					file_ext = self._get_file_extension_from_url(asset_url)
					model_path = Path(output_dir) / f"model{file_ext}"
					if self._download_file(asset_url, model_path):
						local_artifacts["model_file"] = str(model_path)
				
				artifacts = {
					"type": first.get("Type"),
					"remote": {"preview": preview_url, "asset": asset_url},
					"local": local_artifacts,
				}

		out_dir = Path(output_dir)
		out_dir.mkdir(parents=True, exist_ok=True)
		meta = {
			"provider": "tencent",
			"query_only": True,
			"job_id": job_id,
			"final_query": final_query,
			"artifacts": artifacts,
		}
		(out_dir / "result_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
		return meta