from __future__ import annotations

import json
import os
import base64
import time
from pathlib import Path
from typing import Dict, Any, Optional
from urllib.request import urlopen


class Gen3DClient:
	r'''3D生成客户端封装。

	支持两种模式:
	- provider = "tencent": 调用混元生3D SDK (需要环境变量)
	- 其他/缺省: 使用占位实现，写出本地元数据
	'''

	def __init__(self, base_url: str | None = None, api_key: str | None = None):
		r'''初始化客户端。

		参数:
		- base_url: 预留占位，非tencent模式可用
		- api_key: 预留占位，非tencent模式可用
		'''
		self.base_url = base_url or os.getenv("GEN3D_BASE_URL") or "https://placeholder.api/gen3d"
		self.api_key = api_key or os.getenv("GEN3D_API_KEY")
		self.provider = os.getenv("GEN3D_PROVIDER", "placeholder").lower()

	def generate(self, image_path: str, output_dir: str) -> Dict[str, Any]:
		r'''根据输入图片触发3D生成主流程入口。

		行为:
		- 当 provider=tencent: 构造 ImageBase64 参数并调用混元生3D生成+查询
		- 否则: 走占位实现
		'''
		if self.provider == "tencent":
			return self._generate_via_tencent(image_path=image_path, output_dir=output_dir)
		return self._generate_placeholder(image_path=image_path, output_dir=output_dir)

	def _generate_placeholder(self, image_path: str, output_dir: str) -> Dict[str, Any]:
		r'''占位实现: 写出本地元数据与虚拟产物路径。'''
		out_dir = Path(output_dir)
		out_dir.mkdir(parents=True, exist_ok=True)
		meta = {
			"provider": "placeholder",
			"task": "image_to_3d",
			"input_image": image_path,
			"status": "mock_success",
			"artifacts": {
				"mesh": str(out_dir / "model.obj"),
				"texture": str(out_dir / "albedo.png"),
			},
		}
		(out_dir / "result_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
		return meta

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

	def _generate_via_tencent(self, image_path: str, output_dir: str) -> Dict[str, Any]:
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
			"ResultFormat": raw_params.get("ResultFormat", "OBJ"),
			"EnablePBR": raw_params.get("EnablePBR", False),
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
					break
				if time.time() - start > poll_timeout or attempt >= poll_max:
					print("[Gen3D] 轮询终止：达到超时或最大次数限制。")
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
				zip_url = first.get("Url")
				job_dir = Path(output_dir) / (job_id or "job")
				downloaded = {}
				if preview_url:
					preview_path = job_dir / "preview.png"
					local = self._download_file(preview_url, preview_path)
					if local:
						print(f"[Gen3D] 预览图已保存: {local}")
						downloaded["preview_image"] = local
				if zip_url:
					zip_path = job_dir / "model.zip"
					local = self._download_file(zip_url, zip_path)
					if local:
						print(f"[Gen3D] 模型压缩包已保存: {local}")
						downloaded["model_zip"] = local
				artifacts = {
					"type": first.get("Type"),
					"remote": {"preview": preview_url, "zip": zip_url},
					"local": downloaded,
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

	def query_job(self, job_id: str, output_dir: str) -> Dict[str, Any]:
		r'''仅根据 JobId 查询一次任务状态；在 DONE 时下载产物并落盘元数据(混元生3D)。'''
		from .providers.tencent_ai3d import TencentAI3DProvider
		provider = TencentAI3DProvider()
		print(f"[Gen3D] 查询任务，JobId={job_id} ...")
		final_query = provider.query_hunyuan_to_3d_rapid(job_id)
		resp_body, status_raw = self._extract_body_and_status(final_query)
		status_upper = (status_raw or "").upper()
		print(f"[Gen3D] 查询结果，Status={status_raw if status_raw is not None else '空(未返回 Status 字段)'}")

		artifacts: Dict[str, Any] = {}
		if status_upper == "DONE":
			files = resp_body.get("ResultFile3Ds") or []
			if files:
				first = files[0] or {}
				preview_url = first.get("PreviewImageUrl")
				zip_url = first.get("Url")
				job_dir = Path(output_dir) / (job_id or "job")
				downloaded = {}
				if preview_url:
					preview_path = job_dir / "preview.png"
					local = self._download_file(preview_url, preview_path)
					if local:
						print(f"[Gen3D] 预览图已保存: {local}")
						downloaded["preview_image"] = local
				if zip_url:
					zip_path = job_dir / "model.zip"
					local = self._download_file(zip_url, zip_path)
					if local:
						print(f"[Gen3D] 模型压缩包已保存: {local}")
						downloaded["model_zip"] = local
				artifacts = {
					"type": first.get("Type"),
					"remote": {"preview": preview_url, "zip": zip_url},
					"local": downloaded,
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
