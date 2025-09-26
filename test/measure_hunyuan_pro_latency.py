from __future__ import annotations

import argparse
import base64
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from tencentcloud.common import credential
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException
from tencentcloud.ai3d.v20250513 import ai3d_client, models


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(description="Measure latency from submit to DONE for Hunyuan 3D Pro API")
	group = parser.add_mutually_exclusive_group(required=True)
	group.add_argument("--prompt", type=str, help="Text prompt for text-to-3D (Pro)")
	group.add_argument("--image", type=str, help="Local image path for image-to-3D (Pro)")
	parser.add_argument("--result_format", type=str, default="OBJ", choices=["OBJ", "GLB", "STL", "USDZ", "FBX", "MP4"], help="Result format")
	parser.add_argument("--enable_pbr", action="store_true", help="Enable PBR material")
	parser.add_argument("--poll_interval", type=float, default=3.0, help="Polling interval seconds")
	parser.add_argument("--poll_timeout", type=float, default=3600.0, help="Polling timeout seconds (default 60min)")
	parser.add_argument("--region", type=str, default="ap-guangzhou", help="TencentCloud region, default ap-guangzhou")
	return parser.parse_args()


def build_client(region: str = "") -> ai3d_client.Ai3dClient:
	cred = credential.Credential(os.getenv("TENCENTCLOUD_SECRET_ID"), os.getenv("TENCENTCLOUD_SECRET_KEY"))
	httpProfile = HttpProfile()
	httpProfile.endpoint = "ai3d.tencentcloudapi.com"
	clientProfile = ClientProfile()
	clientProfile.httpProfile = httpProfile
	return ai3d_client.Ai3dClient(cred, region, clientProfile)


def main() -> None:
	# 加载环境变量（默认到项目根目录）
	proj_root = Path(__file__).resolve().parents[1]
	load_dotenv(proj_root / ".env")

	args = parse_args()
	client = build_client(args.region)

	# 构造提交参数
	params: dict = {
		"ResultFormat": args.result_format,
		"EnablePBR": bool(args.enable_pbr),
	}
	if args.prompt:
		params["Prompt"] = args.prompt
	else:
		img_path = Path(args.image)
		if not img_path.exists():
			raise FileNotFoundError(f"Image not found: {img_path}")
		params["ImageBase64"] = base64.b64encode(img_path.read_bytes()).decode("utf-8")

	# 提交
	print("[ProMeasure] Submitting Pro job ...")
	req = models.SubmitHunyuanTo3DProJobRequest()
	req.from_json_string(json.dumps(params))
	try:
		resp = client.SubmitHunyuanTo3DProJob(req)
		submit = json.loads(resp.to_json_string())
	except TencentCloudSDKException as err:
		print(json.dumps({"phase": "submit", "error": str(err)}, ensure_ascii=False, indent=2))
		return

	job_id = submit.get("JobId")
	if not job_id:
		print(json.dumps({"phase": "submit", "result": submit}, ensure_ascii=False, indent=2))
		return

	# 轮询
	print(f"[ProMeasure] Submitted. JobId={job_id}. Start polling ...")
	start = time.time()
	states: list[dict] = []
	status_upper = None
	last = None
	while True:
		q_req = models.QueryHunyuanTo3DProJobRequest()
		q_req.from_json_string(json.dumps({"JobId": job_id}))
		try:
			q_resp = client.QueryHunyuanTo3DProJob(q_req)
			last = json.loads(q_resp.to_json_string())
		except TencentCloudSDKException as err:
			print(json.dumps({"phase": "query", "error": str(err)}, ensure_ascii=False, indent=2))
			return
		resp_obj = last.get("Response") if isinstance(last, dict) and isinstance(last.get("Response"), dict) else last
		status_raw = resp_obj.get("Status") if isinstance(resp_obj, dict) else None
		status_upper = (status_raw or "").upper()
		states.append({"t": round(time.time() - start, 1), "status": status_raw})
		print(f"[ProMeasure] Status={status_raw}")
		if status_upper in {"DONE", "FAIL"}:
			break
		if time.time() - start > args.poll_timeout:
			print("[ProMeasure] Timeout reached. Stop polling.")
			break
		time.sleep(args.poll_interval)

	elapsed = round(time.time() - start, 2)
	print(json.dumps({
		"job_id": job_id,
		"elapsed_seconds": elapsed,
		"final_status": status_upper,
		"states": states,
		"final_query": last,
	}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
	main()


