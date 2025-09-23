# AIGen3D (Base64 方案)

> .env 示例（请勿提交到版本库，密钥仅示例占位）
```ini
# Provider（当前仅 tencent 生效；placeholder 为本地占位）
GEN3D_PROVIDER=tencent

# 混元生3D鉴权与地域
TENCENTCLOUD_SECRET_ID=your_secret_id
TENCENTCLOUD_SECRET_KEY=your_secret_key
TENCENTCLOUD_REGION=ap-guangzhou
TENCENTCLOUD_ENDPOINT=ai3d.tencentcloudapi.com

# 可选：透传参数覆盖默认值
# ResultFormat 默认 obj；EnablePBR 默认 false
GEN3D_PARAMS_JSON={}
```

基于 LangChain 的图片→3D Agent 最小骨架：
- 校验图片：分辨率 ≥512×512 且 ≤5000×5000，大小 ≤8MB
- 将本地图片读取为 bytes，并本地编码为 Base64
- 调用混元生3D接口，使用 `ImageBase64` 作为入参

## 环境要求
- Python 3.10+

## 安装
```bash
pip install -r requirements.txt
```

## 使用
```bash
python main.py run path/to/local.png --output-dir outputs
```
- 程序会校验图片尺寸/大小 → 读取本地文件 → Base64 编码 → 调用混元生3D
- 运行结果写入 `outputs/result_meta.json`（出于安全考虑，`ImageBase64` 在元数据中被省略）

## 关键文件
- `main.py`：命令行入口
- `src/ai_gen3d/image_utils.py`：图片属性提取与校验
- `src/ai_gen3d/gen3d_client.py`：仅本地→Base64→调用混元生3D
- `src/ai_gen3d/agent.py`：Agent 主流程（LangChain Runnable）

## 备注
- 默认参数：`ResultFormat=obj`、`EnablePBR=false`；可在 `GEN3D_PARAMS_JSON` 中覆盖。
- 若后续需要轮询任务状态或下载产物，请提供对应接口（查询/下载）的名称与返回结构，我将补齐流程。
