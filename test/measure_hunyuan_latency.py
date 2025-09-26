from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

# 直接使用项目内 Provider（不修改项目源代码）
sys.path.append(str(Path(__file__).resolve().parents[1]))  # 添加 AIGen3D 根到 sys.path
from src.ai_gen3d.providers.tencent_ai3d import TencentAI3DProvider  # noqa: E402


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(description="Measure latency from submit to DONE for Hunyuan 3D")
	group = parser.add_mutually_exclusive_group(required=True)
	group.add_argument("--prompt", type=str, help="Text prompt for text-to-3D")
	group.add_argument("--image", type=str, help="Local image path for image-to-3D")
	parser.add_argument("--result_format", type=str, default="OBJ", choices=["OBJ", "GLB", "STL", "USDZ", "FBX", "MP4"], help="Result format")
	parser.add_argument("--enable_pbr", action="store_true", help="Enable PBR material")
	parser.add_argument("--poll_interval", type=float, default=3.0, help="Polling interval seconds")
	parser.add_argument("--poll_timeout", type=float, default=900.0, help="Polling timeout seconds (default 15min)")
	return parser.parse_args()


def main() -> None:
	# 加载 .env（默认与此脚本同级的上级目录）
	proj_root = Path(__file__).resolve().parents[1]
	load_dotenv(proj_root / ".env")

	args = parse_args()
	provider = TencentAI3DProvider()

	# 构造参数（与 SubmitHunyuanTo3DRapidJob 一致）
	params: dict = {"ResultFormat": args.result_format, "EnablePBR": bool(args.enable_pbr)}
	if args.prompt:
		params["Prompt"] = args.prompt
	else:
		img_path = Path(args.image)
		if not img_path.exists():
			raise FileNotFoundError(f"Image not found: {img_path}")
		img_b64 = base64.b64encode(img_path.read_bytes()).decode("utf-8")
		params["ImageBase64"] = img_b64

	print("[Measure] Submitting job ...")
	submit = provider.submit_hunyuan_to_3d_rapid(params)
	if not isinstance(submit, dict) or submit.get("error"):
		print(json.dumps({"phase": "submit", "result": submit}, ensure_ascii=False, indent=2))
		return

	job_id = submit.get("JobId")
	if not job_id:
		print(json.dumps({"phase": "submit", "result": submit}, ensure_ascii=False, indent=2))
		return

	print(f"[Measure] Submitted. JobId={job_id}. Start polling ...")
	start = time.time()
	states: list[dict] = []
	status_upper = None
	last = None
	while True:
		last = provider.query_hunyuan_to_3d_rapid(job_id)
		resp = last.get("Response") if isinstance(last, dict) and isinstance(last.get("Response"), dict) else last
		status_raw = resp.get("Status") if isinstance(resp, dict) else None
		status_upper = (status_raw or "").upper()
		states.append({"t": round(time.time() - start, 1), "status": status_raw})
		print(f"[Measure] Status={status_raw}")
		if status_upper in {"DONE", "FAIL"}:
			break
		if time.time() - start > args.poll_timeout:
			print("[Measure] Timeout reached. Stop polling.")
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


