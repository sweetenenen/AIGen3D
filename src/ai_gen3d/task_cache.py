from __future__ import annotations

import json
import hashlib
import time
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict


@dataclass
class CachedTask:
    """缓存的任务信息"""
    input_hash: str  # 输入内容的哈希值
    input_type: str  # 输入类型：'text' 或 'image'
    input_content: str  # 原始输入内容（文本或图片路径）
    job_id: str  # 任务ID
    result_format: str  # 结果格式
    enable_pbr: bool  # 是否启用PBR
    created_at: float  # 创建时间戳
    status: str  # 任务状态：'pending', 'done', 'failed'
    output_dir: str  # 输出目录


class TaskCacheManager:
    """任务缓存管理器
    
    功能：
    1. 保存最近10次生成任务的用户输入和jobid
    2. 根据输入内容查找已存在的任务
    3. 自动清理过期任务
    """
    
    def __init__(self, cache_file: str = "task_cache.json", max_tasks: int = 10):
        self.cache_file = Path(cache_file)
        self.max_tasks = max_tasks
        self._cache: List[CachedTask] = []
        self._load_cache()
    
    def _load_cache(self) -> None:
        """从文件加载缓存"""
        if self.cache_file.exists():
            try:
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self._cache = [CachedTask(**task) for task in data.get('tasks', [])]
            except Exception as e:
                print(f"[Cache] 加载缓存失败: {e}")
                self._cache = []
    
    def _save_cache(self) -> None:
        """保存缓存到文件"""
        try:
            data = {
                'tasks': [asdict(task) for task in self._cache],
                'last_updated': time.time()
            }
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[Cache] 保存缓存失败: {e}")
    
    def _generate_input_hash(self, input_type: str, input_content: str, 
                           result_format: str, enable_pbr: bool) -> str:
        """生成输入内容的哈希值"""
        # 对于图片输入，使用文件内容生成哈希
        if input_type == 'image':
            try:
                image_path = Path(input_content)
                if image_path.exists():
                    # 使用文件内容生成哈希，而不是路径
                    with open(image_path, 'rb') as f:
                        file_content = f.read()
                    content = hashlib.md5(file_content).hexdigest()
                else:
                    content = input_content
            except Exception:
                content = input_content
        else:
            content = input_content
        
        # 包含所有影响生成结果的参数
        full_content = f"{input_type}:{content}:{result_format}:{enable_pbr}"
        return hashlib.md5(full_content.encode('utf-8')).hexdigest()
    
    def add_task(self, input_type: str, input_content: str, job_id: str,
                result_format: str = "OBJ", enable_pbr: bool = False,
                output_dir: str = "", status: str = "pending") -> None:
        """添加新任务到缓存"""
        input_hash = self._generate_input_hash(input_type, input_content, result_format, enable_pbr)
        
        # 检查是否已存在相同输入的任务
        existing_task = self.find_cached_task(input_type, input_content, result_format, enable_pbr)
        if existing_task:
            # 更新现有任务
            existing_task.job_id = job_id
            existing_task.status = status
            existing_task.output_dir = output_dir
            existing_task.created_at = time.time()
        else:
            # 创建新任务
            new_task = CachedTask(
                input_hash=input_hash,
                input_type=input_type,
                input_content=input_content,
                job_id=job_id,
                result_format=result_format,
                enable_pbr=enable_pbr,
                created_at=time.time(),
                status=status,
                output_dir=output_dir
            )
            self._cache.append(new_task)
        
        # 按创建时间排序，保持最新的在前面
        self._cache.sort(key=lambda x: x.created_at, reverse=True)
        
        # 限制缓存大小
        if len(self._cache) > self.max_tasks:
            self._cache = self._cache[:self.max_tasks]
        
        self._save_cache()
        print(f"[Cache] 任务已缓存: {input_type} -> {job_id}")
    
    def find_cached_task(self, input_type: str, input_content: str,
                        result_format: str = "OBJ", enable_pbr: bool = False) -> Optional[CachedTask]:
        """查找缓存的任务"""
        input_hash = self._generate_input_hash(input_type, input_content, result_format, enable_pbr)
        
        for task in self._cache:
            if task.input_hash == input_hash:
                return task
        
        return None
    
    def update_task_status(self, job_id: str, status: str) -> None:
        """更新任务状态"""
        for task in self._cache:
            if task.job_id == job_id:
                task.status = status
                self._save_cache()
                break
    
    def get_recent_tasks(self, limit: int = 10) -> List[CachedTask]:
        """获取最近的任务列表"""
        return self._cache[:limit]
    
    def clear_cache(self) -> None:
        """清空缓存"""
        self._cache = []
        self._save_cache()
        print("[Cache] 缓存已清空")
    
    def cleanup_expired_tasks(self, max_age_hours: int = 24) -> int:
        """清理过期任务"""
        current_time = time.time()
        max_age_seconds = max_age_hours * 3600
        
        original_count = len(self._cache)
        self._cache = [
            task for task in self._cache 
            if current_time - task.created_at <= max_age_seconds
        ]
        
        removed_count = original_count - len(self._cache)
        if removed_count > 0:
            self._save_cache()
            print(f"[Cache] 清理了 {removed_count} 个过期任务")
        
        return removed_count


# 全局缓存管理器实例
_cache_manager = None

def get_cache_manager() -> TaskCacheManager:
    """获取全局缓存管理器实例"""
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = TaskCacheManager()
    return _cache_manager
