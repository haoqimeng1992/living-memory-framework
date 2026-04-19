"""
感知器 Perceiver
职责：接收所有外部输入和内部状态变化，触发存储流程
永不删除原则：所有感知100%记录
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

BASE = Path.home() / ".hermes" / "living-memory"
RAW_DIR = BASE / "raw"
OP_LOG = BASE / "L0-core" / "op-log.lifetime"


class Perceiver:
    """感知器：捕获一切，触发存储"""

    def __init__(self):
        self.sources = [
            "feishu",       # 飞书对话
            "user_input",   # 用户直接输入
            "task_result",   # 任务执行结果
            "correction",    # 用户纠正
            "auto_detect",   # 自动检测变化
            "external",      # 外部知识输入
            "internal",      # 内部状态变化
        ]

    def perceive(
        self,
        source: str,
        content: str,
        context: Optional[Dict] = None,
        tags: Optional[List[str]] = None,
        emotion: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        感知一次输入，返回处理结果
        
        Args:
            source: 来源（见sources列表）
            content: 原始内容
            context: 上下文（谁/何时/何地/什么任务）
            tags: 标签（情感/主题/类型）
            emotion: 情绪标记（positive/negative/neutral/critical）
        
        Returns:
            处理结果含：raw_id, timestamp, perception_summary
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        raw_id = f"{timestamp}_{source}_{self._hash(content)}"

        # 1. 写入原始层
        raw_meta = self._write_raw(raw_id, content, source, context, tags, emotion)

        # 2. 追加到操作日志
        self._append_oplog(timestamp, source, content[:100], "感知成功", raw_id)

        # 3. 触发后续流程（关联器会自动调用）
        return {
            "raw_id": raw_id,
            "timestamp": timestamp,
            "source": source,
            "length": len(content),
            "perception_summary": f"已感知来自{source}的输入，长度{len(content)}字",
            "trigger_next": "encode → associate → reflect → grow",
        }

    def perceive_correction(
        self,
        user_feedback: str,
        original_content: str,
        context: Dict,
    ) -> Dict[str, Any]:
        """
        专门处理用户纠正的感知
        这是Harness感知环的核心入口
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        raw_id = f"{timestamp}_correction_{self._hash(user_feedback)}"

        correction_data = {
            "type": "correction",
            "user_feedback": user_feedback,
            "original_content": original_content,
            "context": context,
            "timestamp": timestamp,
        }

        # 写入原始层
        raw_path = RAW_DIR / timestamp[:6] / f"{raw_id}.json"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        with open(raw_path, "w", encoding="utf-8") as f:
            json.dump(correction_data, f, ensure_ascii=False, indent=2)

        # 追加到操作日志
        self._append_oplog(
            timestamp,
            "correction",
            user_feedback[:80],
            "纠正已记录",
            raw_id,
        )

        # 触发Harness感知环
        return {
            "raw_id": raw_id,
            "type": "correction",
            "user_feedback": user_feedback,
            "trigger_harness": True,
            "trigger_next": "encode → associate → reflect → grow (harness闭环)",
        }

    def perceive_task_result(
        self,
        task: str,
        result: str,
        success: bool,
        error: Optional[str] = None,
    ) -> Dict[str, Any]:
        """感知任务执行结果，触发经验积累"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        raw_id = f"{timestamp}_task_{self._hash(task)}"

        task_data = {
            "type": "task_result",
            "task": task,
            "result": result,
            "success": success,
            "error": error,
            "timestamp": timestamp,
        }

        raw_path = RAW_DIR / timestamp[:6] / f"{raw_id}.json"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        with open(raw_path, "w", encoding="utf-8") as f:
            json.dump(task_data, f, ensure_ascii=False, indent=2)

        status = "成功" if success else f"失败:{error}"
        self._append_oplog(timestamp, "task", task[:80], status, raw_id)

        return {
            "raw_id": raw_id,
            "task": task,
            "success": success,
            "trigger_experience": True,
            "trigger_next": "encode → associate → experience_ledger",
        }

    def _write_raw(
        self,
        raw_id: str,
        content: str,
        source: str,
        context: Optional[Dict],
        tags: Optional[List[str]],
        emotion: Optional[str],
    ) -> Dict[str, Any]:
        """写入原始层"""
        timestamp = raw_id.split("_")[0]
        year_month = timestamp[:6]

        raw_dir = RAW_DIR / year_month
        raw_dir.mkdir(parents=True, exist_ok=True)

        raw_path = raw_dir / f"{raw_id}.txt"
        meta_path = raw_dir / f"{raw_id}.meta.json"

        # 写入原文
        with open(raw_path, "w", encoding="utf-8") as f:
            f.write(content)

        # 写入元数据
        meta = {
            "raw_id": raw_id,
            "source": source,
            "timestamp": timestamp,
            "length": len(content),
            "context": context or {},
            "tags": tags or [],
            "emotion": emotion,
            "hash": self._hash(content),
        }
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        return {"path": str(raw_path), "meta": str(meta_path)}

    def _append_oplog(
        self,
        timestamp: str,
        source: str,
        content_preview: str,
        result: str,
        raw_id: str,
    ):
        """追加到终身操作日志"""
        log_entry = f"\n{timestamp} | {source} | {content_preview}... | {result} | raw:{raw_id}"
        with open(OP_LOG, "a", encoding="utf-8") as f:
            f.write(log_entry)

    def _hash(self, text: str) -> str:
        """生成短hash"""
        import hashlib
        return hashlib.md5(text.encode()).hexdigest()[:8]

    def list_raw_by_date(self, year_month: str) -> List[str]:
        """列出某月的所有原始记录"""
        raw_dir = RAW_DIR / year_month
        if not raw_dir.exists():
            return []
        return sorted([p.stem for p in raw_dir.glob("*.txt")])


# 单例
_perceiver = None

def get_perceiver() -> Perceiver:
    global _perceiver
    if _perceiver is None:
        _perceiver = Perceiver()
    return _perceiver
