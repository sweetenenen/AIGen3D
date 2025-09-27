import os
from pathlib import Path
from typing import Optional

import typer
from rich import print
from dotenv import load_dotenv

from src.ai_gen3d.agent import run_pipeline, run_pipeline_text
from src.ai_gen3d.gen3d_client import Gen3DClient

app = typer.Typer(add_completion=False)


@app.command()
def image2model(
	image: Path = typer.Argument(..., exists=True, readable=True, help="输入图片路径"),
	output_dir: Optional[Path] = typer.Option(Path("outputs"), help="输出目录，用于存放3D生成结果/元数据"),
	result_format: str = typer.Option("OBJ", help="结果格式"),
	enable_pbr: bool = typer.Option(False, help="是否启用PBR材质"),
):
	r'''运行图片到3D的Agent主流程。

	参数:
	- image: 输入图片路径，需可读。
	- output_dir: 输出目录，用于存放3D生成结果与元数据。

	流程:
	1) 加载环境变量
	2) 确保输出目录存在
	3) 调用 Agent 的 run_pipeline 执行校验与3D生成(占位)
	返回: 运行结果的字典对象
	'''
	load_dotenv()
	output_dir.mkdir(parents=True, exist_ok=True)

	# 设置环境变量以传递参数
	import json
	import os
	params = {
		"ResultFormat": result_format,
		"EnablePBR": enable_pbr,
	}
	os.environ["GEN3D_PARAMS_JSON"] = json.dumps(params, ensure_ascii=False)
	
	result = run_pipeline(str(image), str(output_dir))
	print({
		"status": "ok",
		"result": result,
	})


@app.command()
def text2model(
	prompt: str = typer.Argument(..., help="输入文本描述，用于生成3D模型"),
	output_dir: Optional[Path] = typer.Option(Path("outputs"), help="输出目录，用于存放3D生成结果/元数据"),
	result_format: str = typer.Option("OBJ", help="结果格式"),
	enable_pbr: bool = typer.Option(False, help="是否启用PBR材质"),
):
	r'''运行文本到3D的Agent主流程。

	参数:
	- prompt: 文本描述
	- output_dir: 输出目录，用于存放3D生成结果与元数据。

	流程:
	1) 加载环境变量
	2) 确保输出目录存在
	3) 调用 Agent 的 run_pipeline_text 执行3D生成(占位)
	返回: 运行结果的字典对象
	'''
	load_dotenv()
	output_dir.mkdir(parents=True, exist_ok=True)

	# 设置环境变量以传递参数
	import json
	import os
	params = {
		"ResultFormat": result_format,
		"EnablePBR": enable_pbr,
	}
	os.environ["GEN3D_PARAMS_JSON"] = json.dumps(params, ensure_ascii=False)
	
	result = run_pipeline_text(prompt, str(output_dir))
	print({
		"status": "ok",
		"result": result,
	})


@app.command()
def query(
	job_id: str = typer.Argument(..., help="已有任务的 JobId"),
	output_dir: Optional[Path] = typer.Option(Path("outputs"), help="输出目录，用于存放查询结果/产物"),
):
	r'''仅查询并(在DONE时)下载产物。
	'''
	load_dotenv()
	output_dir.mkdir(parents=True, exist_ok=True)
	client = Gen3DClient()
	result = client.query_job(job_id, str(output_dir))
	print({
		"status": "ok",
		"result": result,
	})


if __name__ == "__main__":
	app()
