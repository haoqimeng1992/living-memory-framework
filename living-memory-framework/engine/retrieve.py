"""
检索器 Retriever
职责：动态混合检索的主入口
BM25 + Embedding + LLM 三路融合召回
永不删除原则：检索历史全部记录
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

BASE = Path.home() / ".hermes" / "living-memory"
MEMORY_DIR = BASE / "memory"
KNOWLEDGE_DIR = BASE / "knowledge"
GRAPH_DIR = BASE / "graph"

# 融合评分权重（可调）
DEFAULT_ALPHA = 0.25   # BM25权重
DEFAULT_BETA = 0.35   # Embedding权重
DEFAULT_GAMMA = 0.40  # LLM判断权重


class Retriever:
    """动态混合检索器"""

    def __init__(self, alpha: float = DEFAULT_ALPHA, beta: float = DEFAULT_BETA, gamma: float = DEFAULT_GAMMA):
        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        node_types: Optional[List[str]] = None,
        use_bm25: bool = True,
        use_embedding: bool = True,
        use_llm: bool = True,
        context: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """
        主检索入口：三路召回 + 融合排序

        Args:
            query: 查询文本
            top_k: 返回前K个
            node_types: 限定节点类型（memory/knowledge/skill/experience）
            use_bm25: 启用BM25
            use_embedding: 启用Embedding语义检索
            use_llm: 启用LLM判断
            context: 额外上下文（影响权重调整）

        Returns:
            {
                "query": str,
                "results": [...],
                "paths": [...],  # 关联路径
                "sources": {"bm25": N, "embedding": N, "llm": N},
                "query_time": str,
            }
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # 根据场景动态调整权重
        adjusted_weights = self._adjust_weights(query, context)

        results = {}
        sources = {}

        # 第一路：BM25关键词精确匹配
        if use_bm25:
            bm25_results = self._bm25_search(query, top_k * 2, node_types)
            results["bm25"] = bm25_results
            sources["bm25"] = len(bm25_results)

        # 第二路：Embedding语义检索
        if use_embedding:
            emb_results = self._embedding_search(query, top_k * 2, node_types)
            results["embedding"] = emb_results
            sources["embedding"] = len(emb_results)

        # 第三路：LLM推理关联
        if use_llm:
            llm_results = self._llm_infer(query, top_k, context)
            results["llm"] = llm_results
            sources["llm"] = len(llm_results)

        # 融合排序
        fused_results = self._fuse_results(
            results,
            weights=adjusted_weights,
            top_k=top_k,
        )

        # 构建关联路径
        paths = self._build_paths(fused_results)

        # 记录检索历史
        self._log_retrieval(query, timestamp, sources, len(fused_results))

        return {
            "query": query,
            "results": fused_results,
            "paths": paths,
            "sources": sources,
            "weights_used": adjusted_weights,
            "query_time": timestamp,
        }

    def retrieve_by_node_id(self, node_id: str) -> Optional[Dict]:
        """通过节点ID直接获取"""
        for search_dir in [MEMORY_DIR, KNOWLEDGE_DIR]:
            for node_file in search_dir.rglob("*.json"):
                if node_file.stem == node_id:
                    with open(node_file, "r", encoding="utf-8") as f:
                        return json.load(f)
        return None

    def retrieve_by_association(
        self,
        seed_node_id: str,
        depth: int = 2,
        relation_filter: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        通过关联关系检索（图的遍历）
        """
        from .associate import get_associator

        associator = get_associator()
        visited = set()
        queue = [(seed_node_id, 0)]
        results = []

        while queue:
            node_id, current_depth = queue.pop(0)
            if node_id in visited or current_depth > depth:
                continue

            visited.add(node_id)

            # 获取邻居
            neighbors = associator.get_neighbors(node_id)
            for neighbor in neighbors.get("from", []) + neighbors.get("to", []):
                if relation_filter and neighbor["relation"] not in relation_filter:
                    continue

                neighbor_node = self.retrieve_by_node_id(neighbor["node_id"])
                if neighbor_node:
                    results.append({
                        "node": neighbor_node,
                        "relation": neighbor["relation"],
                        "strength": neighbor["strength"],
                        "depth": current_depth + 1,
                    })
                    queue.append((neighbor["node_id"], current_depth + 1))

        return results

    def _bm25_search(
        self,
        query: str,
        top_k: int,
        node_types: Optional[List[str]],
    ) -> List[Dict[str, Any]]:
        """
        第一路：BM25关键词检索
        使用简单的词重叠计分（可升级为完整BM25）
        """
        results = []
        query_terms = set(query)

        for search_dir in [MEMORY_DIR, KNOWLEDGE_DIR]:
            if not search_dir.exists():
                continue

            for node_file in search_dir.rglob("*.json"):
                try:
                    with open(node_file, "r", encoding="utf-8") as f:
                        node = json.load(f)

                    # 类型过滤
                    if node_types and node.get("node_type") not in node_types:
                        continue

                    # 词重叠计分
                    text = f"{node.get('title', '')} {node.get('content', '')} {node.get('tags', [])}"
                    node_terms = set(text)
                    overlap = len(query_terms & node_terms)

                    if overlap > 0:
                        score = overlap / len(query_terms)
                        results.append({
                            "node": node,
                            "score": score,
                            "match_type": "bm25",
                        })

                except Exception:
                    continue

        # 排序
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]

    def _embedding_search(
        self,
        query: str,
        top_k: int,
        node_types: Optional[List[str]],
    ) -> List[Dict[str, Any]]:
        """
        第二路：Embedding语义检索
        使用Zhipu embedding-3
        """
        try:
            from .vector_indexer import get_vector_indexer
            indexer = get_vector_indexer()

            # 使用向量化检索
            similar = indexer.search_similar(query, top_k=top_k, node_types=node_types)

            results = []
            for item in similar:
                node = self.retrieve_by_node_id(item["node_id"])
                if node:
                    results.append({
                        "node": node,
                        "score": item["similarity"],
                        "match_type": "embedding",
                        "vector_id": item.get("vector_id"),
                    })

            return results

        except Exception as e:
            print(f"[Retriever] Embedding search failed: {e}")
            return []

    def _llm_infer(
        self,
        query: str,
        top_k: int,
        context: Optional[Dict],
    ) -> List[Dict[str, Any]]:
        """
        第三路：LLM推理关联
        基于上下文推断可能的关联记忆
        """
        try:
            # 构建推理prompt
            prompt = self._build_inference_prompt(query, context)

            # 调用MiniMax LLM
            from ..integration.minimax_integration import call_llm
            inferred = call_llm(prompt)

            # 解析LLM返回的节点ID列表
            # 格式期望：JSON数组如 ["node_mem_001", "node_mem_002"]
            try:
                node_ids = json.loads(inferred)
                results = []
                for nid in node_ids[:top_k]:
                    node = self.retrieve_by_node_id(nid)
                    if node:
                        results.append({
                            "node": node,
                            "score": 0.8,  # LLM判断分
                            "match_type": "llm_infer",
                        })
                return results
            except json.JSONDecodeError:
                return []

        except Exception as e:
            print(f"[Retriever] LLM inference failed: {e}")
            return []

    def _build_inference_prompt(self, query: str, context: Optional[Dict]) -> str:
        """构建LLM推理prompt"""
        # 加载L0核心信息用于上下文
        user_info = ""
        try:
            user_path = BASE / "L0-core" / "identity.user"
            if user_path.exists():
                with open(user_path, "r", encoding="utf-8") as f:
                    user_info = f.read()[:500]
        except:
            pass

        return f"""你是昊奇梦AI（时梦奇）的记忆推理引擎。
用户当前查询：{query}

用户背景：{user_info}

根据用户查询和背景，从你的记忆中推断出最相关的节点ID（格式：JSON数组如["node_id1", "node_id2"]）。
只返回JSON数组，不要其他内容。
考虑：
1. 与查询语义最相关的记忆
2. 用户的当前任务/项目
3. 历史经验中的相关案例
4. 相关技能和工具使用经验
"""

    def _fuse_results(
        self,
        results: Dict[str, List],
        weights: Dict[str, float],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        """
        融合三路结果：加权评分排序
        """
        fused = {}

        # 收集所有候选节点
        for source, items in results.items():
            for item in items:
                node_id = item["node"]["node_id"]
                if node_id not in fused:
                    fused[node_id] = {
                        "node": item["node"],
                        "scores": {},
                        "total_score": 0.0,
                    }
                fused[node_id]["scores"][source] = item["score"]

        # 加权计算总分
        for node_id, data in fused.items():
            total = 0.0
            for source, score in data["scores"].items():
                weight = weights.get(source, 0.0)
                total += score * weight
            data["total_score"] = total

        # 排序
        sorted_results = sorted(fused.values(), key=lambda x: x["total_score"], reverse=True)
        return sorted_results[:top_k]

    def _adjust_weights(
        self,
        query: str,
        context: Optional[Dict],
    ) -> Dict[str, float]:
        """根据查询类型动态调整权重"""
        weights = {"bm25": self.alpha, "embedding": self.beta, "llm": self.gamma}

        # 明确关键词 → 提高BM25
        if len(query) < 20 or any(c in query for c in "，。、？！"):
            weights["bm25"] *= 1.5
            weights["llm"] *= 0.8

        # 模糊概念 → 提高Embedding
        if any(kw in query for kw in ["类似", "相关", "感觉", "好像"]):
            weights["embedding"] *= 1.5
            weights["bm25"] *= 0.5

        # 有上下文 → 提高LLM
        if context:
            weights["llm"] *= 1.3

        # 归一化
        total = sum(weights.values())
        if total > 0:
            weights = {k: v / total for k, v in weights.items()}

        return weights

    def _build_paths(self, results: List[Dict]) -> List[Dict[str, Any]]:
        """为结果构建关联路径"""
        paths = []
        for item in results:
            node_id = item["node"]["node_id"]
            path = self._trace_path(node_id)
            if path:
                paths.append({"node_id": node_id, "path": path})

        return paths

    def _trace_path(self, node_id: str, max_depth: int = 3) -> List[str]:
        """追踪节点的关联路径"""
        from .associate import get_associator

        associator = get_associator()
        path = [node_id]

        neighbors = associator.get_neighbors(node_id)
        if neighbors.get("from"):
            next_node = neighbors["from"][0]
            path.append(f" --{next_node['relation']}--> {next_node['node_id']}")

        return path

    def _log_retrieval(
        self,
        query: str,
        timestamp: str,
        sources: Dict[str, int],
        result_count: int,
    ):
        """记录检索历史"""
        log_path = BASE / "memory" / "L1-core" / "retrieval_history.jsonl"
        log_path.parent.mkdir(parents=True, exist_ok=True)

        entry = {
            "timestamp": timestamp,
            "query": query,
            "sources": sources,
            "result_count": result_count,
        }

        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# 单例
_retriever = None

def get_retriever(
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    gamma: float = DEFAULT_GAMMA,
) -> Retriever:
    global _retriever
    if _retriever is None:
        _retriever = Retriever(alpha, beta, gamma)
    return _retriever
