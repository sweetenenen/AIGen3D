## AIGen3D — 架构与模块规格说明

### 1. 概览

AIGen3D 是一个基于 Streamlit 的应用，依托「腾讯混元生3D」API 实现文生3D与图生3D能力，并可选接入 SiliconFlow 做提示词增强。主要能力：

- 文生3D / 图生3D 一键生成
- 最近 N 次任务的本地缓存，避免重复提交
- 生成过程可视化与错误处理对话框
- 按远端 URL 原始扩展名保存本地模型与预览图
- 侧栏任务历史查看

说明：

- 仓库根目录中的 `AIGen3D_workflow (COZE).png` 展示了最初在 Coze 平台上搭建的整体流程设计草图，用于说明业务编排思路与节点关系。
- 实际工程实现基于 LangChain 框架完成具体流水线与步骤控制，主要代码位于 `src/ai_gen3d/agent.py`，并由 `Gen3DClient` 与各 Provider 封装进行能力落地。

设计原则：

- UI 自身无状态，使用 `st.session_state` 驱动流程与状态流转
- 通过确定性的缓存键避免误命中
- API 交互失败快速暴露，文案友好
- UI / Service Client / Provider 分层解耦

入口：

- Streamlit UI：`AIGen3D/Home.py`, `AIGen3D/pages/Preview.py`, `AIGen3D/App.py`
- CLI：`AIGen3D/main.py`

### 2. 组件分层

- 界面层（Streamlit）
  - `Home.py`：主页面，模式切换、提交、处理对话框
  - `pages/Preview.py`：结果预览与下载
  - `App.py`：导航入口
- 服务层
  - `src/ai_gen3d/gen3d_client.py`：生成/查询编排与本地下载
  - `src/ai_gen3d/agent.py`：流程管线（可选，供 CLI 或扩展场景）
- Provider 层
  - `src/ai_gen3d/providers/tencent_ai3d.py`：腾讯混元 生3D API 封装
  - `src/ai_gen3d/siliconflow_client.py`：提示词增强
- 基础设施
  - `src/ai_gen3d/task_cache.py`：最近 N 条任务的持久化缓存
  - `outputs/`：产物与元数据输出目录

### 3. 数据流（用户路径）

1) 用户选择模式并输入提示词或上传图片
2) 点击“开始生成” → UI 设置 `processing=True` 并记录 `proc_params`
3) 弹出处理对话框，先进行缓存命中检查并展示命中信息
4) 命中 → 仅查询已有 `job_id`；未命中 → 提交新任务并轮询
5) DONE → 下载预览图与模型文件（保留原始扩展名）→ 写入 `result_meta.json`
6) 跳转至预览页，提供本地或远端下载选项

### 4. 会话状态模型

- `processing: bool`：是否处于生成中（驱动模态对话框）
- `proc_params: dict`：提交参数（类型、prompt/img_path、格式、PBR）
- `gen_error: str|None`：错误信息（在对话框中展示）
- `last_meta: dict|None`：最近一次生成/查询的元数据
- `cache_hit: str|None`：缓存命中提示语（仅展示用）
- `preview_image_path: str|None`：本地预览图路径
- `model_file_path: str|None`：本地模型文件路径
- `model_asset_remote: str|None`：模型远端直链（备用下载）

状态流转：

- 提交时：置 `processing=True`，写入 `proc_params`
- 对话框：先查缓存并展示 → 运行生成/查询 → 失败写 `gen_error`，成功写 `last_meta`
- 取消/错误：置 `processing=False`，清理 `gen_error/last_meta/cache_hit/proc_params`
- 成功跳转：向 `Preview.py` 写入预览/模型路径或远端直链

### 5. 缓存策略

模块：`src/ai_gen3d/task_cache.py`

缓存结构（`CachedTask`）：

- `input_hash: str`：由输入与参数计算的键
- `input_type: str`：'text' 或 'image'
- `input_content: str`：原始输入（文本或图片路径）
- `job_id: str`, `status: str`：任务 ID 与状态（'pending'/'done'/'fail'/'timeout'）
- `result_format: str`, `enable_pbr: bool`：生成参数
- `output_dir: str`, `created_at: float`

哈希规则：

- 文本：`md5(f"text:{prompt}:{format}:{pbr}")`
- 图片：读取文件字节 → `md5(bytes)`，避免同图不同路径不命中；再与 `format` + `pbr` 组合

容量与持久化：

- 最多保留 `max_tasks` 条（默认 10）于 `task_cache.json`
- 每次变更自动保存，应用启动时加载

接口能力：

- `find_cached_task`：按哈希查找
- `add_task`：插入或更新，按 `created_at` 逆序
- `update_task_status`：按 `job_id` 更新状态
- `get_recent_tasks`、`clear_cache`

### 6. 服务客户端：`Gen3DClient`

位置：`src/ai_gen3d/gen3d_client.py`

职责：

- 提交图/文 3D 任务
- 轮询查询至 DONE/FAIL/超时
- 依据 URL 后缀保存本地文件，保留原始扩展名
- 在 `output_dir` 写入 `result_meta.json`
- 在提交与状态变化时同步更新缓存

核心方法：

- `generate(image_path, output_dir, result_format, enable_pbr) -> dict`
- `generate_from_text(prompt, output_dir, result_format, enable_pbr) -> dict`
- `query_job(job_id, output_dir) -> dict`（仅查询）

要点：

- 读取 `GEN3D_PARAMS_JSON` 透传参数
- 下载预览图与模型至 `output_dir`，模型文件名按 URL 提取后缀（不强制 .zip）
- 错误：提交失败返回 meta；`query_job` 对 API 级错误抛出异常

### 7. Provider：腾讯混元 生3D

位置：`src/ai_gen3d/providers/tencent_ai3d.py`

职责：

- 包装混元 3D 任务提交与查询接口
- 为 `Gen3DClient` 提供解耦的最小调用面

接口预期：

- `submit_hunyuan_to_3d_rapid(params: dict) -> dict`
- `query_hunyuan_to_3d_rapid(job_id: str) -> dict`

### 8. 提示词增强（可选）

位置：`src/ai_gen3d/siliconflow_client.py`

职责：

- 增强与校验 Prompt，识别“不明确实体”，提前阻断提交

契约：

- `generate_augmented_prompt(prompt: str) -> str|dict`
  - 返回增强后的提示词，或返回含“不明确”信息的字符串/结构，UI 据此在提交前提示

### 9. UI 模块

- `AIGen3D/Home.py`
  
  - `st.segmented_control`（默认：文生3D）
  - 提交处理：校验输入、保存上传、设置 `processing/proc_params`
  - 处理对话框（`@st.dialog`）：
    - 先查缓存并展示
    - 命中→查询；未命中→提交
    - 错误处理（含 FAIL 的友好提示）
    - 仅错误时显示“取消”按钮，清理状态且不二次提交
  - 侧栏任务历史与一键清空

- `AIGen3D/pages/Preview.py`
  
  - 展示预览图与下载按钮
  - 有本地文件优先用本地；否则显示远端直链
  - 侧栏任务历史与一键清空

- `AIGen3D/App.py`
  
  - Streamlit 导航入口与页面标题设置

### 10. CLI 入口

位置：`AIGen3D/main.py`（Typer）

命令：

- `image2model --image-path --result-format --enable-pbr`
- `text2model --prompt --result-format --enable-pbr`
- `query --job-id`

行为：

- 通过 `GEN3D_PARAMS_JSON` 传递 `ResultFormat`/`EnablePBR` 至 `Gen3DClient`

### 11. 配置

- 环境变量（`.env` 或系统环境）：
  - `GEN3D_PARAMS_JSON`：JSON 字符串 `{ ResultFormat, EnablePBR }`
  - `GEN3D_POLL_INTERVAL`（秒）、`GEN3D_POLL_TIMEOUT`（秒）、`GEN3D_POLL_MAX_ATTEMPTS`
  - Provider 凭证（腾讯混元/SiliconFlow 等）

### 12. 错误处理

- 提交错误：在 meta 中返回；UI 显示 `提交失败：{error}` 或“服务繁忙或失败，请稍后再试”
- 查询错误：`Gen3DClient.query_job` 抛出异常；若为缓存查询，UI 显示“缓存任务查询失败: ...”
- 不明确实体：在提交前以 `INVALID` 短路返回，UI 直接提示
- 下载错误：静默跳过对应产物，UI 退回远端直链或信息提示

### 13. 产物与持久化

- `outputs/<run>/result_meta.json`：提交/查询/产物的元数据
- `outputs/preview.png`、`outputs/model.<ext>`：本地产物（也可自定义分目录）
- `task_cache.json`：项目根目录缓存（最多 10 条）

### 14. 模块规格（接口）

- `TaskCacheManager`
  
  - `find_cached_task(input_type: str, input_content: str, result_format: str, enable_pbr: bool) -> CachedTask|None`
  - `add_task(input_type: str, input_content: str, job_id: str, result_format: str, enable_pbr: bool, output_dir: str, status: str) -> None`
  - `update_task_status(job_id: str, status: str) -> None`
  - `get_recent_tasks(limit: int=10) -> list[CachedTask]`
  - `clear_cache() -> None`

- `Gen3DClient`
  
  - `generate(image_path: str, output_dir: str, result_format: str, enable_pbr: bool) -> dict`
  - `generate_from_text(prompt: str, output_dir: str, result_format: str, enable_pbr: bool) -> dict`
  - `query_job(job_id: str, output_dir: str) -> dict`

- `TencentAI3DProvider`
  
  - `submit_hunyuan_to_3d_rapid(params: dict) -> dict`
  - `query_hunyuan_to_3d_rapid(job_id: str) -> dict`

- `Home.py`
  
  - 输入、校验、对话框生命周期、状态管理、历史侧栏

- `Preview.py`
  
  - 结果展示与下载

- `main.py`
  
  - 基于 Typer 的 CLI 封装

### 15. 未来可扩展方向

- 多 Provider 选择与权重切换
- 用户会话与按用户维度的缓存
- 3D 模型在线查看（WebGL 渲染）
- 基于数据库的持久化缓存
