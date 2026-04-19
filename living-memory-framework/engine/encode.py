"""
编码器 Encoder
职责：将原始内容编码为结构化节点，准备向量化和图谱关联
从不删除原则：编码后原始内容仍在raw层，编码只是添加结构
"""

import json
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
import uuid

BASE = Path.home() / ".hermes" / "living-memory"
RAW_DIR = BASE / "raw"
MEMORY_DIR = BASE / "memory"
KNOWLEDGE_DIR = BASE / "knowledge"


class NodeType:
    """节点类型常量"""
    MEMORY = "memory"
    KNOWLEDGE = "knowledge"
    SKILL = "skill"
    EXPERIENCE = "experience"
    ENTITY = "entity"


class Encoder:
    """编码器：原始内容 → 结构化节点"""

    def __init__(self):
        self.node_counter = self._load_counter()

    def encode(
        self,
        raw_id: str,
        content: str,
        node_type: str,
        title: Optional[str] = None,
        tags: Optional[List[str]] = None,
        importance: int = 5,
        source: str = "unknown",
    ) -> Dict[str, Any]:
        """
        将原始内容编码为节点
        
        Args:
            raw_id: 原始记录ID
            content: 原始内容
            node_type: 节点类型（memory/knowledge/skill/experience/entity）
            title: 标题
            tags: 标签
            importance: 重要性1-10
            source: 来源
        
        Returns:
            节点字典（含所有元数据）
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        node_id = f"node_{node_type[:3]}_{self.node_counter:06d}"
        self.node_counter += 1
        self._save_counter()

        # 提取摘要（取前200字或第一段）
        summary = self._extract_summary(content)

        # 构建节点
        node = {
            "node_id": node_id,
            "node_type": node_type,
            "raw_id": raw_id,
            "title": title or summary[:60],
            "content": content,
            "summary": summary,
            "tags": tags or [],
            "importance": importance,
            "source": source,
            "created_at": timestamp,
            "updated_at": timestamp,
            "uuid": str(uuid.uuid4()),
            # 向量化时会填充
            "embedding": None,
            "vector_id": None,
        }

        # 持久化到对应层
        self._persist_node(node, node_type)

        return node

    def encode_from_perception(
        self,
        raw_id: str,
        perception_result: Dict,
        inferred_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        从感知结果直接编码（perceive.py的输出作为输入）
        自动推断节点类型
        """
        timestamp = raw_id.split("_")[0]
        raw_path = RAW_DIR / timestamp[:6] / f"{raw_id}.txt"

        if not raw_path.exists():
            return {"error": f"原始记录不存在: {raw_id}"}

        with open(raw_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 从raw_id推断来源和类型
        source = raw_id.split("_")[1] if "_" in raw_id else "unknown"
        node_type = self._infer_type(source, inferred_type)

        return self.encode(
            raw_id=raw_id,
            content=content,
            node_type=node_type,
            source=source,
            tags=self._infer_tags(content, source),
        )

    def encode_batch(
        self,
        raw_ids: List[str],
    ) -> List[Dict[str, Any]]:
        """批量编码"""
        results = []
        for raw_id in raw_ids:
            result = self.encode_from_perception(raw_id)
            if "error" not in result:
                results.append(result)
        return results

    def _extract_summary(self, content: str, max_len: int = 200) -> str:
        """提取摘要"""
        # 取第一行或前200字
        lines = content.strip().split("\n")
        first_meaningful = next(
            (l.strip() for l in lines if len(l.strip()) > 20), lines[0] if lines else ""
        )
        return first_meaningful[:max_len]

    def _infer_type(self, source: str, inferred: Optional[str]) -> str:
        """从来源推断节点类型"""
        if inferred:
            return inferred

        type_map = {
            "correction": NodeType.MEMORY,
            "task": NodeType.EXPERIENCE,
            "feishu": NodeType.MEMORY,
            "user_input": NodeType.MEMORY,
            "task_result": NodeType.EXPERIENCE,
            "auto_detect": NodeType.MEMORY,
            "external": NodeType.KNOWLEDGE,
            "article": NodeType.KNOWLEDGE,
            "book": NodeType.KNOWLEDGE,
        }
        return type_map.get(source, NodeType.MEMORY)

    def _infer_tags(self, content: str, source: str) -> List[str]:
        """从内容推断标签"""
        tags = [source]

        # 简单关键词检测
        keywords = {
            "昊奇梦": "昊奇梦IP",
            "时梦奇": "时梦奇",
            "记忆": "记忆系统",
            "技能": "技能",
            "经验": "经验",
            "创作": "创作",
            "视频": "视频生成",
            "图片": "图片生成",
            "飞书": "飞书",
            "工具": "工具使用",
        }
        for kw, tag in keywords.items():
            if kw in content:
                tags.append(tag)

        return list(set(tags))

    def _persist_node(self, node: Dict, node_type: str):
        """持久化节点到对应目录"""
        node_id = node["node_id"]
        timestamp = node["created_at"]

        # 选择目录
        if node_type == NodeType.MEMORY:
            layer = self._select_memory_layer(timestamp)
            target_dir = MEMORY_DIR / layer / node_type
        elif node_type == NodeType.KNOWLEDGE:
            target_dir = KNOWLEDGE_DIR / "entities"
        elif node_type == NodeType.EXPERIENCE:
            success_dir = MEMORY_DIR / "L1-core" / "experience"
            target_dir = success_dir / node.get("success", True)
        else:
            target_dir = MEMORY_DIR / "L3-domain" / node_type

        target_dir.mkdir(parents=True, exist_ok=True)

        node_path = target_dir / f"{node_id}.json"
        with open(node_path, "w", encoding="utf-8") as f:
            json.dump(node, f, ensure_ascii=False, indent=2)

    def _select_memory_layer(self, timestamp: str) -> str:
        """选择记忆层（简化版，实际需要根据调用频率动态调整）"""
        # 默认为L1，后续由grow.py的动态分层机制调整
        return "L1-core"

    def _load_counter(self) -> int:
        """加载节点计数器"""
        counter_file = BASE / "engine" / ".node_counter"
        if counter_file.exists():
            with open(counter_file, "r") as f:
                return int(f.read().strip())
        return 0

    def _save_counter(self):
        """保存节点计数器"""
        counter_file = BASE / "engine" / ".node_counter"
        counter_file.parent.mkdir(parents=True, exist_ok=True)
        with open(counter_file, "w") as f:
            f.write(str(self.node_counter))


# 单例
_encoder = None

def get_encoder() -> Encoder:
    global _encoder
    if _encoder is None:
        _encoder = Encoder()
    return _encoder
