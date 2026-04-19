"""
昊奇梦·活体记忆框架 主入口
Living Memory Framework Facade
串联合感知→编码→关联→检索→反思→成长 六大引擎
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

# 添加父目录到路径
_engine_dir = Path(__file__).parent
_living_memory_dir = _engine_dir.parent
_root = _living_memory_dir.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

# 核心引擎
from engine.perceive import Perceiver, get_perceiver
from engine.encode import Encoder, get_encoder
from engine.associate import Associator, get_associator
from engine.retrieve import Retriever, get_retriever
from engine.reflect import Reflector, get_reflector
from engine.grow import Grower, get_grower
from engine.vector_indexer import VectorIndexer, get_vector_indexer

BASE = Path.home() / ".hermes" / "living-memory"


class LivingMemory:
    """
    昊奇梦·活体记忆框架主入口

    使用示例：
        lm = LivingMemory()

        # 感知（自动触发后续流程）
        lm.perceive(source="user_input", content="用户说的话", tags=["创作"])

        # 检索
        results = lm.retrieve("食梦阁怎么写开头")

        # 反思
        lm.reflect_on_failure(task="视频生成", error="RPM limit")

        # 批量建索引
        lm.build_vector_index()
    """

    def __init__(self):
        self.perceiver = get_perceiver()
        self.encoder = get_encoder()
        self.associator = get_associator()
        self.retriever = get_retriever()
        self.reflector = get_reflector()
        self.grower = get_grower()
        self.vector_indexer = get_vector_indexer()
        self._initialized = False

    def initialize(self):
        """初始化框架"""
        if self._initialized:
            return

        # 加载成长记录
        growth_summary = self.grower.apply_all_pending_updates()

        # 检查向量索引
        index_meta = BASE / "knowledge" / "embedding" / "meta.json"
        if not index_meta.exists():
            print("[LivingMemory] Vector index not found. Run build_vector_index() to create.")

        self._initialized = True
        print(f"[LivingMemory] Initialized. Growth summary: {growth_summary}")

    def perceive(
        self,
        source: str,
        content: str,
        context: Optional[Dict] = None,
        tags: Optional[List[str]] = None,
        emotion: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        感知入口：接收输入，触发完整流程
        """
        # 1. 感知
        perception = self.perceiver.perceive(
            source=source,
            content=content,
            context=context,
            tags=tags,
            emotion=emotion,
        )

        raw_id = perception["raw_id"]

        # 2. 编码（异步，避免阻塞）
        try:
            node = self.encoder.encode_from_perception(raw_id)
            if "error" not in node:
                # 3. 关联
                edges = self.associator.associate(node)
                perception["node_id"] = node.get("node_id")
                perception["edges_created"] = len(edges) if isinstance(edges, list) else 0
        except Exception as e:
            perception["encode_error"] = str(e)

        perception["full_cycle"] = "perceive → encode → associate"
        return perception

    def perceive_correction(
        self,
        user_feedback: str,
        original_content: str,
        context: Dict,
    ) -> Dict[str, Any]:
        """
        感知用户纠正（触发Harness闭环）
        """
        perception = self.perceiver.perceive_correction(
            user_feedback=user_feedback,
            original_content=original_content,
            context=context,
        )

        # 触发反思（提炼隐性知识）
        reflect_result = self.reflector.reflect_on_correction(
            user_feedback=user_feedback,
            original_content=original_content,
            context=context,
        )

        # 触发成长（更新Harness guides）
        if reflect_result.get("harness_update"):
            grow_result = self.grower.grow(reflect_result)
            perception["harness_updated"] = True
            perception["grow_result"] = grow_result

        perception["reflect_result"] = reflect_result
        return perception

    def perceive_task_result(
        self,
        task: str,
        result: str,
        success: bool,
        error: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        感知任务执行结果
        """
        perception = self.perceiver.perceive_task_result(
            task=task,
            result=result,
            success=success,
            error=error,
        )

        # 根据结果类型触发反思
        if success:
            reflect_result = self.reflector.reflect_on_success(
                task=task,
                result=result,
                context={"task": task},
            )
        else:
            reflect_result = self.reflector.reflect_on_failure(
                task=task,
                error=error or "unknown",
                context={"task": task},
            )

        # 触发成长
        grow_result = self.grower.grow(reflect_result)
        perception["reflect_result"] = reflect_result
        perception["grow_result"] = grow_result

        return perception

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        node_types: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        检索入口：三路混合召回
        """
        return self.retriever.retrieve(
            query=query,
            top_k=top_k,
            node_types=node_types,
        )

    def retrieve_by_association(
        self,
        seed_node_id: str,
        depth: int = 2,
    ) -> List[Dict[str, Any]]:
        """
        通过关联关系检索（图遍历）
        """
        return self.retriever.retrieve_by_association(
            seed_node_id=seed_node_id,
            depth=depth,
        )

    def reflect(
        self,
        trigger: str,
        context: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """
        触发反思
        """
        return self.reflector.reflect(trigger=trigger, context=context)

    def build_vector_index(
        self,
        force: bool = False,
    ) -> Dict[str, Any]:
        """
        构建向量索引
        """
        return self.vector_indexer.build_index(force_rebuild=force)

    def add_vector(
        self,
        node_id: str,
        text: str,
        node_path: str = "",
    ) -> Optional[str]:
        """
        为单个节点添加向量
        """
        return self.vector_indexer.add_vector(node_id, text, node_path)

    def get_stats(self) -> Dict[str, Any]:
        """获取框架统计"""
        stats = {
            "initialized": self._initialized,
            "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
        }

        # 统计节点数量
        memory_dir = BASE / "memory"
        knowledge_dir = BASE / "knowledge"
        experience_dir = BASE / "experience"

        def count_files(d: Path) -> int:
            if not d.exists():
                return 0
            return len(list(d.rglob("*.json")))

        stats["memory_nodes"] = count_files(memory_dir)
        stats["knowledge_nodes"] = count_files(knowledge_dir)
        stats["experience_nodes"] = count_files(experience_dir)

        # 向量索引状态
        meta_path = BASE / "knowledge" / "embedding" / "meta.json"
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            stats["vector_index"] = meta
        else:
            stats["vector_index"] = {"status": "not_built"}

        return stats


# 单例
_living_memory = None

def get_living_memory() -> LivingMemory:
    global _living_memory
    if _living_memory is None:
        _living_memory = LivingMemory()
        _living_memory.initialize()
    return _living_memory


# 便捷函数
def perceive(source: str, content: str, **kwargs) -> Dict[str, Any]:
    """感知入口"""
    return get_living_memory().perceive(source, content, **kwargs)


def retrieve(query: str, **kwargs) -> Dict[str, Any]:
    """检索入口"""
    return get_living_memory().retrieve(query, **kwargs)


def perceive_correction(user_feedback: str, original_content: str, context: Dict) -> Dict[str, Any]:
    """感知纠正"""
    return get_living_memory().perceive_correction(user_feedback, original_content, context)


def perceive_task_result(task: str, result: str, success: bool, **kwargs) -> Dict[str, Any]:
    """感知任务结果"""
    return get_living_memory().perceive_task_result(task, result, success, **kwargs)
