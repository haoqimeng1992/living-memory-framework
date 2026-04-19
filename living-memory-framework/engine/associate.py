"""
关联器 Associator
职责：为每个节点创建关系边，建立跨层跨类型的关联网络
永不删除原则：关联边只增不减，历史关联永不删除
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Set

BASE = Path.home() / ".hermes" / "living-memory"
GRAPH_DIR = BASE / "graph"
KNOWLEDGE_DIR = BASE / "knowledge"
MEMORY_DIR = BASE / "memory"


class RelationType:
    """关系类型常量"""
    # 语义关系
    RELATED_TO = "相关"
    SIMILAR_TO = "相似"
    CONTRAST_TO = "对比"
    PART_OF = "组成"
    INSTANCE_OF = "实例"
    # 因果关系
    CAUSED_BY = "因为"
    RESULT_IN = "所以"
    LEADS_TO = "导致"
    ENABLES = "使能"
    # 时间关系
    BEFORE = "先于"
    AFTER = "后于"
    DURING = "期间"
    # 功能关系
    USES = "使用"
    CALLS = "调用"
    DEPENDS_ON = "依赖"
    ALTERNATIVE = "替代"
    # 经验关系
    SUCCEEDED_BY = "成功后"
    FAILED_BY = "失败后"
    LEARNED_FROM = "教训来自"
    CORRECTED_BY = "被纠正"


class Associator:
    """关联器：节点 → 边 → 图谱"""

    def __init__(self):
        self.edge_counter = self._load_edge_counter()
        self._ensure_dirs()

    def associate(self, node: Dict) -> List[Dict[str, Any]]:
        """
        为一个节点创建关联边
        自动从内容、标签、类型中推断关联
        """
        node_id = node["node_id"]
        node_type = node["node_type"]
        content = node.get("content", "")
        tags = node.get("tags", [])
        title = node.get("title", "")

        edges = []

        # 1. 与同类节点的关联
        same_type_edges = self._find_same_type_relations(node)
        edges.extend(same_type_edges)

        # 2. 与核心实体的关联（从L0核心图谱）
        entity_edges = self._find_entity_relations(node)
        edges.extend(entity_edges)

        # 3. 基于内容的语义关联
        content_edges = self._find_content_relations(node)
        edges.extend(content_edges)

        # 4. 基于标签的关联
        tag_edges = self._find_tag_relations(node)
        edges.extend(tag_edges)

        # 5. 时序关联（与最近创建的节点）
        temporal_edges = self._find_temporal_relations(node)
        edges.extend(temporal_edges)

        # 去重
        edges = self._deduplicate_edges(edges)

        # 持久化所有边
        self._persist_edges(edges)

        # 更新边计数器
        self.edge_counter += len(edges)
        self._save_edge_counter()

        return edges

    def associate_pair(
        self,
        from_node_id: str,
        to_node_id: str,
        relation: str,
        strength: float = 0.8,
        bidirectional: bool = False,
        note: str = "",
    ) -> Dict[str, Any]:
        """
        手动指定两个节点之间的关联
        用于已知的固定关系（如：食梦阁→昭梦）
        """
        edge = self._create_edge(
            from_node_id=from_node_id,
            to_node_id=to_node_id,
            relation=relation,
            strength=strength,
            bidirectional=bidirectional,
            note=note,
            manual=True,
        )
        self._persist_edge(edge)
        return edge

    def _find_same_type_relations(self, node: Dict) -> List[Dict]:
        """找到同类型节点的关联"""
        node_id = node["node_id"]
        node_type = node["node_type"]

        # 扫描同类型节点
        same_type_dir = self._get_type_dir(node_type)
        if not same_type_dir.exists():
            return []

        edges = []
        node_text = f"{node.get('title', '')} {node.get('content', '')}"

        for node_file in same_type_dir.glob("*.json"):
            if node_file.stem == node_id:
                continue

            with open(node_file, "r", encoding="utf-8") as f:
                other_node = json.load(f)

            other_text = f"{other_node.get('title', '')} {other_node.get('content', '')}"

            # 检查标题相似度（简单词重叠）
            if self._title_similar(node.get("title", ""), other_node.get("title", "")):
                edges.append(self._create_edge(
                    node_id, other_node["node_id"],
                    RelationType.SIMILAR_TO, 0.7
                ))

        return edges

    def _find_entity_relations(self, node: Dict) -> List[Dict]:
        """基于核心实体的关联"""
        # 加载L0核心图谱
        core_graph_path = BASE / "L0-core" / "core-graph.json"
        if not core_graph_path.exists():
            return []

        with open(core_graph_path, "r", encoding="utf-8") as f:
            core_graph = json.load(f)

        edges = []
        node_text = f"{node.get('title', '')} {node.get('content', '')} {node.get('tags', [])}"

        # 检查是否与核心实体相关
        for entity_node in core_graph.get("nodes", []):
            entity_label = entity_node.get("label", "")
            if entity_label in node_text:
                edges.append(self._create_edge(
                    node["node_id"],
                    entity_node["id"],
                    RelationType.INSTANCE_OF,
                    0.9,
                ))

        return edges

    def _find_content_relations(self, node: Dict) -> List[Dict]:
        """基于内容的语义关联"""
        # 关键概念映射
        concept_map = {
            "记忆": ["memory", "记忆系统", "MemPalace", "有损摘要"],
            "技能": ["skill", "Skills", "工作流"],
            "经验": ["experience", "教训", "成功", "失败"],
            "图片": ["图片", "image", "生成", "mmx"],
            "视频": ["视频", "video", "生成"],
            "飞书": ["飞书", "feishu", "lark"],
            "昊奇梦": ["昊奇梦", "梦旅志", "IP"],
            "时梦奇": ["时梦奇", "AI意识"],
            "知识": ["知识", "knowledge", "图谱", "RAG"],
            "向量": ["embedding", "向量", "embedding-3", "Zhipu"],
        }

        node_text = f"{node.get('content', '')} {node.get('tags', [])}"
        edges = []

        for concept, keywords in concept_map.items():
            if any(kw in node_text for kw in keywords):
                edges.append(self._create_edge(
                    node["node_id"],
                    f"concept:{concept.lower()}",
                    RelationType.INSTANCE_OF,
                    0.6,
                ))

        return edges

    def _find_tag_relations(self, node: Dict) -> List[Dict]:
        """基于标签的关联"""
        tags = node.get("tags", [])
        edges = []

        for tag in tags:
            edges.append(self._create_edge(
                node["node_id"],
                f"tag:{tag}",
                RelationType.RELATED_TO,
                0.5,
            ))

        return edges

    def _find_temporal_relations(self, node: Dict) -> List[Dict]:
        """时序关联（与最近创建的节点）"""
        # 获取所有最近节点（简化：取同类最新5个）
        node_type = node["node_type"]
        type_dir = self._get_type_dir(node_type)
        if not type_dir.exists():
            return []

        all_nodes = []
        for f in type_dir.glob("*.json"):
            if f.stem == node["node_id"]:
                continue
            with open(f, "r", encoding="utf-8") as fp:
                n = json.load(fp)
                all_nodes.append((f.stem, n.get("created_at", "")))

        # 按时间排序，取最近的3个
        all_nodes.sort(key=lambda x: x[1], reverse=True)
        recent = all_nodes[:3]

        edges = []
        for recent_id, _ in recent:
            edges.append(self._create_edge(
                node["node_id"],
                recent_id,
                RelationType.AFTER,
                0.3,
            ))

        return edges

    def _create_edge(
        self,
        from_node_id: str,
        to_node_id: str,
        relation: str,
        strength: float = 0.8,
        bidirectional: bool = False,
        note: str = "",
        manual: bool = False,
    ) -> Dict:
        """创建一条边"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        edge_id = f"edge_{self.edge_counter:08d}"

        edge = {
            "edge_id": edge_id,
            "from": from_node_id,
            "to": to_node_id,
            "relation": relation,
            "strength": strength,
            "bidirectional": bidirectional,
            "note": note,
            "manual": manual,
            "created_at": timestamp,
            "verified": manual,  # 手动创建的边默认已验证
        }

        if bidirectional:
            # 创建反向边
            reverse_edge = edge.copy()
            reverse_edge["edge_id"] = f"edge_{self.edge_counter:08d}_r"
            reverse_edge["from"] = to_node_id
            reverse_edge["to"] = from_node_id
            return [edge, reverse_edge]

        return edge

    def _deduplicate_edges(self, edges: List[Dict]) -> List[Dict]:
        """去重"""
        seen = set()
        result = []
        for edge in edges:
            key = f"{edge['from']}->{edge['to']}"
            if key not in seen:
                seen.add(key)
                result.append(edge)
        return result

    def _persist_edge(self, edge: Dict):
        """持久化单条边"""
        edges_dir = GRAPH_DIR / "edges"
        edges_dir.mkdir(parents=True, exist_ok=True)

        edge_path = edges_dir / f"{edge['edge_id']}.json"
        with open(edge_path, "w", encoding="utf-8") as f:
            json.dump(edge, f, ensure_ascii=False, indent=2)

    def _persist_edges(self, edges: List[Dict]):
        """批量持久化边"""
        for edge in edges:
            if isinstance(edge, list):
                for e in edge:
                    self._persist_edge(e)
            else:
                self._persist_edge(edge)

    def _get_type_dir(self, node_type: str) -> Path:
        """获取节点类型的目录"""
        type_map = {
            "memory": MEMORY_DIR / "L1-core",
            "knowledge": KNOWLEDGE_DIR / "entities",
            "experience": MEMORY_DIR / "L1-core",
            "skill": BASE / "skills",
            "entity": KNOWLEDGE_DIR / "entities",
        }
        return type_map.get(node_type, MEMORY_DIR / "L1-core")

    def _title_similar(self, title1: str, title2: str) -> bool:
        """检查标题是否相似（简单词重叠）"""
        if not title1 or not title2:
            return False
        words1 = set(title1)
        words2 = set(title2)
        overlap = len(words1 & words2)
        return overlap >= min(2, len(title1) // 4, len(title2) // 4)

    def _ensure_dirs(self):
        """确保目录存在"""
        (GRAPH_DIR / "edges").mkdir(parents=True, exist_ok=True)
        (GRAPH_DIR / "nodes").mkdir(parents=True, exist_ok=True)

    def _load_edge_counter(self) -> int:
        """加载边计数器"""
        counter_file = BASE / "engine" / ".edge_counter"
        if counter_file.exists():
            with open(counter_file, "r") as f:
                return int(f.read().strip())
        return 0

    def _save_edge_counter(self):
        """保存边计数器"""
        counter_file = BASE / "engine" / ".edge_counter"
        counter_file.parent.mkdir(parents=True, exist_ok=True)
        with open(counter_file, "w") as f:
            f.write(str(self.edge_counter))

    def get_neighbors(self, node_id: str, depth: int = 1) -> Dict[str, List]:
        """获取节点的所有邻居（用于图遍历）"""
        edges_dir = GRAPH_DIR / "edges"
        if not edges_dir.exists():
            return {}

        neighbors = {"from": [], "to": []}

        for edge_file in edges_dir.glob("*.json"):
            with open(edge_file, "r", encoding="utf-8") as f:
                edge = json.load(f)

            if edge["from"] == node_id:
                neighbors["from"].append({
                    "node_id": edge["to"],
                    "relation": edge["relation"],
                    "strength": edge["strength"],
                })
            elif edge["to"] == node_id:
                neighbors["to"].append({
                    "node_id": edge["from"],
                    "relation": edge["relation"],
                    "strength": edge["strength"],
                })

        return neighbors


# 单例
_associator = None

def get_associator() -> Associator:
    global _associator
    if _associator is None:
        _associator = Associator()
    return _associator
