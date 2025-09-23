from __future__ import annotations

from typing import Dict, Any
from pathlib import Path

from langchain_core.runnables import RunnableLambda, RunnableSequence

from .image_utils import validate_image
from .gen3d_client import Gen3DClient


def _step_validate(image_path: str) -> Dict[str, Any]:
	r'''步骤: 校验图片。

	参数:
	- image_path: 输入图片路径

	返回:
	- dict: 包含图片基础信息的字典，用于后续步骤
	'''
	props = validate_image(image_path)
	return {
		"image_path": image_path,
		"image": {
			"width": props.width,
			"height": props.height,
			"format": props.format,
			"size_bytes": props.size_bytes,
		},
	}


def _step_generate(inputs: Dict[str, Any]) -> Dict[str, Any]:
	r'''步骤: 触发3D生成(占位)。

	参数:
	- inputs: 上一步的聚合输入，要求包含 image_path 与 output_dir

	返回:
	- dict: 合并3D生成元数据的结果
	'''
	image_path = inputs["image_path"]
	output_dir = inputs["output_dir"]
	client = Gen3DClient()
	meta = client.generate(image_path=image_path, output_dir=output_dir)
	return {**inputs, "gen3d": meta}


def run_pipeline(image_path: str, output_dir: str) -> Dict[str, Any]:
	r'''运行Agent主流程，将图片转换为3D(占位)。

	流程:
	1) 校验图片尺寸与大小
	2) 调用3D生成客户端

	参数:
	- image_path: 输入图片路径
	- output_dir: 输出目录

	返回:
	- dict: 完整的运行结果
	'''
	pipeline: RunnableSequence = (
		RunnableLambda(lambda x: {"image_path": x["image_path"], "output_dir": x["output_dir"]})
		| RunnableLambda(lambda x: {**x, **_step_validate(x["image_path"])})
		| RunnableLambda(_step_generate)
	)
	inputs = {"image_path": image_path, "output_dir": output_dir}
	return pipeline.invoke(inputs)
