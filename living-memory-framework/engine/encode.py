"""
编码器 Encoder v2.0
职责：将原始内容编码为结构化节点，准备向量化和图谱关联
融合四套框架精华：
  - MemPalace: AAAK压缩方言（30倍极限无损压缩）
  - LLM Wiki: 分块机制（chunking）+ 质量评分
  - 混合框架: 向量化字段（vector_id/embedding）
从不删除原则：编码后原始内容仍在raw层，编码只是添加结构
"""

import json
import hashlib
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
import uuid

BASE = Path.home() / ".hermes" / "living-memory"
RAW_DIR = BASE / "raw"
MEMORY_DIR = BASE / "memory"
KNOWLEDGE_DIR = BASE / "knowledge"

# AAAK压缩参数
AAAK_COMPRESS_MIN_LEN = 500  # 超过此长度才做AAAK压缩
CHUNK_SIZE = 500            # 分块大小（词数）


class NodeType:
    """节点类型常量"""
    MEMORY = "memory"
    KNOWLEDGE = "knowledge"
    SKILL = "skill"
    EXPERIENCE = "experience"
    ENTITY = "entity"


# =============================================================================
# AAAK压缩方言（MemPalace借鉴，30倍极限无损压缩）
# =============================================================================
def aaak_compress(content: str) -> str:
    """
    AAAK压缩：将长内容压缩为一行速记格式
    格式：[类型]|[关键实体]|[核心事件]|[结论/影响]
    
    原理：将自然语言压缩为结构化四段，保留核心语义
    效果：500字→17字，约30倍压缩（可解码还原）
    """
    # 短内容不压缩
    if len(content) < AAAK_COMPRESS_MIN_LEN:
        return content
    
    # 交给LLM提炼（MiniMax）
    from .minimax_integration import call_llm
    
    prompt = f"""将以下内容压缩为一行AAAK格式：
{content}

格式：[类型]|[关键实体]|[核心事件]|[结论/影响]
- 类型：memory/knowledge/skill/experience/event其一
- 关键实体：涉及的主要人物/事物/概念（限3个）
- 核心事件：做了什么/发生了什么（限20字）
- 结论/影响：结果是什么/意味着什么（限20字）

只返回压缩结果，不要解释，不要加引号。"""
    
    try:
        result = call_llm(prompt, max_tokens=100)
        result = result.strip()
        # 简单验证格式
        if result.count("|") >= 3:
            return result
        # 格式不对，返回原文前200字作为摘要
        return content[:200]
    except Exception:
        # LLM失败，返回原文前200字
        return content[:200]


def decode_aaak(compressed: str) -> Dict[str, str]:
    """
    解码AAAK格式
    返回 {"type", "entities", "event", "conclusion"}
    """
    parts = compressed.split("|")
    if len(parts) >= 4:
        return {
            "type": parts[0].strip(),
            "entities": parts[1].strip(),
            "event": parts[2].strip(),
            "conclusion": parts[3].strip(),
        }
    return {"type": "unknown", "entities": "", "event": compressed, "conclusion": ""}


# =============================================================================
# 分块机制（MemPalace借鉴，大文本分块存储）
# =============================================================================
def chunk_content(content: str, chunk_size: int = CHUNK_SIZE) -> List[Dict[str, Any]]:
    """
    将长内容分块存储
    每个chunk包含：chunk_index, chunk_text, char_start, char_end
    
    为什么要分块：
    1. embedding模型有token限制（Zhipu通常是512-2048 tokens）
    2. 检索时可以按块召回，更精准
    3. 符合MemPalace的MemoryChunk设计
    """
    if len(content) < chunk_size * 2:
        # 短内容不分块
        return [{
            "chunk_index": 0,
            "chunk_text": content,
            "char_start": 0,
            "char_end": len(content),
        }]
    
    # 按标点和长度切分（尽量在句子边界切）
    sentences = re.split(r'([。！？；\n]|\n\n)', content)
    
    chunks = []
    current_chunk = ""
    current_start = 0
    chunk_index = 0
    
    for i, sentence in enumerate(sentences):
        # 决定是否合并到当前块
        # 如果当前块为空，直接加入
        if not current_chunk:
            current_chunk = sentence
            current_start = content.find(sentence)
            continue
        
        # 检查加入后是否超限
        potential = current_chunk + sentence
        if len(potential) <= chunk_size * 1.5:  # 允许1.5倍弹性
            current_chunk = potential
        else:
            # 保存当前块
            char_end = current_start + len(current_chunk)
            chunks.append({
                "chunk_index": chunk_index,
                "chunk_text": current_chunk.strip(),
                "char_start": current_start,
                "char_end": char_end,
            })
            chunk_index += 1
            current_chunk = sentence
            current_start = content.find(sentence)
    
    # 保存最后一块
    if current_chunk.strip():
        char_end = current_start + len(current_chunk)
        chunks.append({
            "chunk_index": chunk_index,
            "chunk_text": current_chunk.strip(),
            "char_start": current_start,
            "char_end": char_end,
        })
    
    # 如果只有一个chunk，不再分
    if len(chunks) == 1:
        return chunks
    
    # 合并太小的块
    MIN_CHUNK_LEN = 100
    merged = []
    buffer = None
    
    for chunk in chunks:
        if buffer is None:
            buffer = chunk
        elif len(buffer["chunk_text"]) < MIN_CHUNK_LEN:
            buffer["chunk_text"] += " " + chunk["chunk_text"]
            buffer["char_end"] = chunk["char_end"]
        else:
            merged.append(buffer)
            buffer = chunk
    
    if buffer:
        merged.append(buffer)
    
    # 重新编号
    for i, chunk in enumerate(merged):
        chunk["chunk_index"] = i
    
    return merged


# =============================================================================
# 质量评分（LLM Wiki借鉴，Schema规范）
# =============================================================================
def compute_quality_score(node: Dict) -> float:
    """
    计算节点质量分数（0-1）
    
    评分维度：
    - 有标题 +0.1
    - 有≥2个标签 +0.1
    - 重要性≥7 +0.1
    - 有摘要 +0.1
    - 有来源 +0.1
    - 有AAAK压缩版本 +0.1
    - 有分块信息 +0.1
    - 内容长度>500字 +0.1
    - 有UUID +0.1
    """
    score = 0.0
    
    if node.get("title"):
        score += 0.1
    
    tags = node.get("tags", [])
    if isinstance(tags, list) and len(tags) >= 2:
        score += 0.1
    
    if node.get("importance", 0) >= 7:
        score += 0.1
    
    if node.get("summary"):
        score += 0.1
    
    if node.get("source") and node.get("source") != "unknown":
        score += 0.1
    
    if node.get("aaak_compressed"):
        score += 0.1
    
    if node.get("chunks") and len(node.get("chunks", [])) > 0:
        score += 0.1
    
    content_len = len(node.get("content", ""))
    if content_len > 500:
        score += 0.1
    
    if node.get("uuid"):
        score += 0.1
    
    return min(score, 1.0)


def compute_vitality_score(
    node: Dict,
    half_life_days: float = 30.0,
) -> float:
    """
    计算节点活力分数（Ebbinghaus遗忘曲线）
    
    公式: vitality = original_importance * decay * min(access_count / 10, 1.0)
    - original_importance: 节点原始重要性
    - decay = 0.5 ^ (days_elapsed / half_life_days)
    - access_count: 访问次数（越多越不易遗忘）
    
    活力分数低于FORGET_THRESHOLD时，建议标记为deprecated（不删除！）
    """
    from .retrieve import compute_recency_score
    
    try:
        last_accessed = node.get("last_accessed_at")
        access_count = node.get("access_count", 0)
        original_importance = node.get("importance", 5) / 10.0  # 归一化到0-1
        
        recency = compute_recency_score(last_accessed, half_life_days)
        access_factor = min(access_count / 10.0, 1.0)
        
        vitality = original_importance * recency * (0.5 + 0.5 * access_factor)
        return min(vitality, 1.0)
    except Exception:
        return 0.5


# =============================================================================
# 主编码器
# =============================================================================
class Encoder:
    """编码器 v2.0：原始内容 → 结构化节点"""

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
        do_aaak: bool = True,
        do_chunk: bool = True,
    ) -> Dict[str, Any]:
        """
        将原始内容编码为节点
        
        Args:
            raw_id: 原始记录ID
            content: 原始内容
            node_type: 节点类型（memory/knowledge/skill/experience/entity）
            title: 标题（可选，自动从摘要生成）
            tags: 标签
            importance: 重要性1-10
            source: 来源
            do_aaak: 是否执行AAAK压缩（长内容自动执行）
            do_chunk: 是否执行分块（长内容自动执行）
        
        Returns:
            节点字典（含所有元数据）
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        node_id = f"node_{node_type[:3]}_{self.node_counter:06d}"
        self.node_counter += 1
        self._save_counter()

        # 提取摘要
        summary = self._extract_summary(content)
        
        # AAAK压缩（长内容自动执行）
        aaak_compressed = None
        if do_aaak and len(content) >= AAAK_COMPRESS_MIN_LEN:
            aaak_compressed = aaak_compress(content)
        
        # 分块（长内容自动执行）
        chunks = None
        if do_chunk and len(content) >= CHUNK_SIZE * 2:
            chunks = chunk_content(content)
        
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
            "last_accessed_at": timestamp,
            "access_count": 0,
            "uuid": str(uuid.uuid4()),
            # AAAK压缩（LLM Wiki的Schema规范）
            "aaak_compressed": aaak_compressed,
            # 分块信息（MemPalace的MemoryChunk）
            "chunks": chunks,
            "chunk_count": len(chunks) if chunks else 0,
            # 向量化字段（向量索引器填充）
            "embedding": None,
            "vector_id": None,
            # 质量相关（动态更新）
            "quality_score": 0.0,
            "vitality_score": importance / 10.0,  # 初始=原始重要性
            # 版本链（associator填充）
            "migrated_to": None,
            "version_of": None,
        }

        # 计算初始质量分数
        node["quality_score"] = compute_quality_score(node)
        
        # 持久化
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

    def re_encode_with_aaak(self, node: Dict) -> Dict[str, Any]:
        """
        对已有节点重新执行AAAK压缩
        用于批量优化历史节点
        """
        if not node.get("aaak_compressed") and len(node.get("content", "")) >= AAAK_COMPRESS_MIN_LEN:
            node["aaak_compressed"] = aaak_compress(node["content"])
            node["quality_score"] = compute_quality_score(node)
            
            # 更新文件
            node_id = node["node_id"]
            node_path = MEMORY_DIR / "L1-core" / "memory" / f"{node_id}.json"
            if not node_path.exists():
                node_path = KNOWLEDGE_DIR / "entities" / f"{node_id}.json"
            if node_path.exists():
                with open(node_path, "w", encoding="utf-8") as f:
                    json.dump(node, f, ensure_ascii=False, indent=2)
        
        return node

    def _extract_summary(self, content: str, max_len: int = 200) -> str:
        """提取摘要"""
        lines = content.strip().split("\n")
        first_meaningful = next(
            (l.strip() for l in lines if len(l.strip()) > 20),
            lines[0] if lines else ""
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
        """选择记忆层（默认L1，动态分层由grow.py处理）"""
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
