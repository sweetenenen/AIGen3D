from __future__ import annotations

import json
import os
from typing import Dict, Any

from tencentcloud.common import credential
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException
from tencentcloud.ai3d.v20250513 import ai3d_client, models


class TencentAI3DProvider:
	r'''腾讯云AI3D SDK调用封装(提交任务)。

	使用环境变量:
	- TENCENTCLOUD_SECRET_ID / TENCENTCLOUD_SECRET_KEY
	- TENCENTCLOUD_REGION (默认 ap-guangzhou)
	- TENCENTCLOUD_ENDPOINT (默认 ai3d.tencentcloudapi.com)
	- GEN3D_PARAMS_JSON (可选，透传请求参数的JSON字符串)
	'''

	def __init__(self):
		"""初始化腾讯AI3D API客户端，配置认证和端点"""
		region = os.getenv("TENCENTCLOUD_REGION", "ap-guangzhou")
		endpoint = os.getenv("TENCENTCLOUD_ENDPOINT", "ai3d.tencentcloudapi.com")
		self._cred = credential.Credential(os.getenv("TENCENTCLOUD_SECRET_ID"), os.getenv("TENCENTCLOUD_SECRET_KEY"))
		httpProfile = HttpProfile()
		httpProfile.endpoint = endpoint
		clientProfile = ClientProfile()
		clientProfile.httpProfile = httpProfile
		self._client = ai3d_client.Ai3dClient(self._cred, region, clientProfile)

	def submit_hunyuan_to_3d_rapid(self, params: Dict[str, Any]) -> Dict[str, Any]:
		r'''提交快速3D生成任务。需要你提供具体params结构。

		参数:
		- params: dict，接口 `SubmitHunyuanTo3DRapidJob` 所需字段

		返回:
		- dict: API返回的JSON
		'''
		try:
			req = models.SubmitHunyuanTo3DRapidJobRequest()
			req.from_json_string(json.dumps(params))
			resp = self._client.SubmitHunyuanTo3DRapidJob(req)
			return json.loads(resp.to_json_string())
		except TencentCloudSDKException as err:
			return {"error": str(err)}

	def query_hunyuan_to_3d_rapid(self, job_id: str) -> Dict[str, Any]:
		r'''查询快速3D生成任务。

		参数:
		- job_id: 提交接口返回的 JobId

		返回:
		- dict: API返回的JSON
		'''
		try:
			req = models.QueryHunyuanTo3DRapidJobRequest()
			params = {"JobId": job_id}
			req.from_json_string(json.dumps(params))
			resp = self._client.QueryHunyuanTo3DRapidJob(req)
			return json.loads(resp.to_json_string())
		except TencentCloudSDKException as err:
			return {"error": str(err)}
