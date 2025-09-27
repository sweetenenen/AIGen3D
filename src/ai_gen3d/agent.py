from __future__ import annotations

from typing import Dict, Any
from pathlib import Path

from langchain_core.runnables import RunnableLambda, RunnableSequence

from .gen3d_client import Gen3DClient


def _step_generate(inputs: Dict[str, Any]) -> Dict[str, Any]:
	r'''步骤: 触发3D生成（腾讯混元生3D）。

	参数:
	- inputs: 上一步的聚合输入，要求包含 image_path 与 output_dir

	返回:
	- dict: 合并3D生成元数据的结果
	'''
	image_path = inputs["image_path"]
	output_dir = inputs["output_dir"]
	result_format = inputs.get("result_format", "OBJ")
	enable_pbr = inputs.get("enable_pbr", False)
	client = Gen3DClient()
	meta = client.generate(image_path=image_path, output_dir=output_dir, result_format=result_format, enable_pbr=enable_pbr)
	return {**inputs, "gen3d": meta}


def run_pipeline(image_path: str, output_dir: str) -> Dict[str, Any]:
	r'''运行Agent主流程，将图片转换为3D（腾讯混元生3D）。

	流程:
	1) 直接调用3D生成客户端（前端已完成图片校验）

	参数:
	- image_path: 输入图片路径
	- output_dir: 输出目录

	返回:
	- dict: 完整的运行结果
	'''
	pipeline: RunnableSequence = (
		RunnableLambda(lambda x: {"image_path": x["image_path"], "output_dir": x["output_dir"]})
		| RunnableLambda(_step_generate)
	)
	inputs = {"image_path": image_path, "output_dir": output_dir}
	return pipeline.invoke(inputs)

def _step_generate_from_text(inputs: Dict[str, Any]) -> Dict[str, Any]:
	r'''步骤(文本): 触发3D生成（腾讯混元生3D）。

	参数:
	- inputs: 上一步的聚合输入，要求包含 prompt 与 output_dir

	返回:
	- dict: 合并3D生成元数据的结果
	'''
	prompt = inputs["prompt"]
	output_dir = inputs["output_dir"]
	result_format = inputs.get("result_format", "OBJ")
	enable_pbr = inputs.get("enable_pbr", False)
	client = Gen3DClient()
	meta = client.generate_from_text(prompt=prompt, output_dir=output_dir, result_format=result_format, enable_pbr=enable_pbr)
	return {**inputs, "gen3d": meta}


def run_pipeline_text(prompt: str, output_dir: str) -> Dict[str, Any]:
	r'''运行Agent主流程(文本→3D)。

	流程:
	1) 直接调用3D生成客户端(文本)

	参数:
	- prompt: 输入文本
	- output_dir: 输出目录

	返回:
	- dict: 完整的运行结果
	'''
	pipeline: RunnableSequence = (
		RunnableLambda(lambda x: {"prompt": x["prompt"], "output_dir": x["output_dir"]})
		| RunnableLambda(_step_generate_from_text)
	)
	inputs = {"prompt": prompt, "output_dir": output_dir}
	return pipeline.invoke(inputs)