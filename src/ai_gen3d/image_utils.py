from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image


MIN_SIZE = 512
MAX_SIZE = 5000
MAX_BYTES = 8 * 1024 * 1024  # 8MB


@dataclass
class ImageProperties:
	width: int
	height: int
	format: str | None
	size_bytes: int
	path: str


def get_image_properties(image_path: str) -> ImageProperties:
	r'''读取图片的基础属性。

	参数:
	- image_path: 图片文件路径

	返回:
	- ImageProperties: 包含宽高、格式、字节大小、原始路径

	异常:
	- FileNotFoundError: 文件不存在
	'''
	path = Path(image_path)
	if not path.exists():
		raise FileNotFoundError(f"Image not found: {image_path}")

	size_bytes = path.stat().st_size
	with Image.open(image_path) as img:
		width, height = img.size
		fmt = img.format

	return ImageProperties(
		width=width,
		height=height,
		format=fmt,
		size_bytes=size_bytes,
		path=str(path),
	)


def validate_image(image_path: str) -> ImageProperties:
	r'''校验图片是否满足尺寸与大小限制。

	规则:
	- 分辨率最小: 512x512
	- 分辨率最大: 5000x5000
	- 文件大小最大: 8MB

	参数:
	- image_path: 图片文件路径

	返回:
	- ImageProperties: 校验通过后返回图片属性

	异常:
	- ValueError: 任一规则不通过
	'''
	props = get_image_properties(image_path)
	if not (props.width >= MIN_SIZE and props.height >= MIN_SIZE):
		raise ValueError(
			f"图片分辨率过小: {props.width}x{props.height}, 需>= {MIN_SIZE}x{MIN_SIZE}"
		)
	if not (props.width <= MAX_SIZE and props.height <= MAX_SIZE):
		raise ValueError(
			f"图片分辨率过大: {props.width}x{props.height}, 需<= {MAX_SIZE}x{MAX_SIZE}"
		)
	if props.size_bytes > MAX_BYTES:
		raise ValueError(
			f"图片大小超限: {props.size_bytes} bytes, 需<= {MAX_BYTES} bytes(8MB)"
		)
	return props
