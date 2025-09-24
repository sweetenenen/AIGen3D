from __future__ import annotations

import os
from typing import Optional, Dict, Any

import requests


# 与测试脚本一致的模型与系统提示词
SILICONFLOW_MODEL = "THUDM/GLM-4-32B-0414"
SYSTEM_PROMPT = '''
## 角色
你是一位专业的AI提示词工程师，擅长将模糊、简短的想法转化为对实体本身高度详细、具体的描述，以生成高质量对象描述提示词。

## 任务
请优化用户提供的初始提示词。你的目标是让优化后的提示词极致地聚焦于实体对象的外观、细节和质感，排除所有不必要的环境和背景描述，从而引导文本生成模型产出主体突出、细节精确的图像。

## 核心优化原则
1. 极致具体化主体： 明确并详细描述主体的品种、型号、类型、准确年龄、性别等核心身份信息。
2. 丰富本体细节： 极致刻画外观细节，包括但不限于：颜色、图案、纹理、材质（如：光滑、粗糙、金属、毛绒）、形状、形态、 毛发质感、皮肤纹理、眼睛光泽、细微划痕或特征。
3. 定义风格与画质： 指定艺术风格（如：照片级真实感、3D渲染、素描）并融入高质量关键词，如：超高细节， 8K， 锐利对焦， 杰作。

## 输出格式：
1. 请用中文输出，并用逗优化后的、极致专注于实体细节的提示词文本
2. 如用户输入内容无法识别实体，回复"实体不明确，请重新输入"

## 示例：
- 用户输入： 小狗
- 输出：一只纯种的、成年哈巴狗，拥有蓬松、柔软、纯白色的长毛，毛发干净有光泽。眼睛大而圆，呈水汪汪的黑色，鼻子是黑色的纽扣鼻。照片级真实感，超高细节，锐利对焦，8K分辨率。

- 用户输入：今天天气真好
- 输出：实体不明确，请重新输入
'''


def generate_augmented_prompt(user_input: str) -> Optional[str]:
	"""调用硅基流动 Chat Completions API，返回 choices[0].message.content。

	- 使用 .env 中的 SILICONFLOW_API_KEY
	- 模型与系统提示词固定为本文件常量
	"""
	api_key = os.getenv("SILICONFLOW_API_KEY")
	if not api_key:
		return None
	url = "https://api.siliconflow.cn/v1/chat/completions"
	headers = {
		"Authorization": f"Bearer {api_key}",
		"Content-Type": "application/json",
	}
	payload: Dict[str, Any] = {
		"model": SILICONFLOW_MODEL,
		"messages": [
			{"role": "system", "content": SYSTEM_PROMPT},
			{"role": "user", "content": user_input or ""},
		],
	}
	try:
		resp = requests.post(url, json=payload, headers=headers, timeout=120)
		if not resp.headers.get("content-type", "").startswith("application/json"):
			return None
		data = resp.json()
		choices = data.get("choices") if isinstance(data, dict) else None
		if isinstance(choices, list) and choices:
			msg = choices[0].get("message") if isinstance(choices[0], dict) else None
			if isinstance(msg, dict):
				content = msg.get("content")
				if isinstance(content, str) and content.strip():
					return content.strip()
		return None
	except Exception:
		return None


