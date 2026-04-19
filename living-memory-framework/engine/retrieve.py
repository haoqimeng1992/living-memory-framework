"""
检索器 Retriever v2.0
职责：动态混合检索的主入口
融合四套框架精华：
  - MemPalace: 意图路由器 + BM25 + Embedding缓存 + Ebbinghaus衰减
  - 混合框架: 复合评分（语义×α + 时效×β + 重要性×γ）
  - LLM Wiki: Lint评分 + 质量门控
  - Harness: 检索历史闭环记录
永不删除原则：检索历史全部记录
"""

import json
import math
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

BASE = Path.home() / ".hermes" / "living-memory"
MEMORY_DIR = BASE / "memory"
KNOWLEDGE_DIR = BASE / "knowledge"
GRAPH_DIR = BASE / "graph"
VECTOR_CACHE_DIR = BASE / "cache" / "embeddings"
RETRIEVAL_HISTORY = BASE / "memory" / "L1-core" / "retrieval_history.jsonl"

# 融合评分权重（可调）
DEFAULT_ALPHA = 0.40   # 语义相似度（Zhipu embedding）
DEFAULT_BETA = 0.30    # 时效性（Ebbinghaus衰减）
DEFAULT_GAMMA = 0.30   # 重要性（节点原始重要性）

# Ebbinghaus遗忘曲线参数
HALF_LIFE_DAYS = 30.0  # 遗忘半衰期
FORGET_THRESHOLD = 0.1  # 低于此分数标记为deprecated

# Intent Router 关键词
INTENT_KEYWORDS = {
    "temporal": (
        "when", "时间", "之前", "之后", "recent", "latest",
        "多久", "什么时候", "最近", "过去", "历史", "曾经"
    ),
    "causal": (
        "why", "为什么", "原因", "cause", "导致",
        "怎么", "如何", "凭什么", "理由", "依据"
    ),
    "exploratory": (
        "explore", "探索", "方案", "compare", "alternatives",
        "比较", "对比", "区别", "差异", "选择", "推荐"
    ),
}


# =============================================================================
# 意图路由器（MemPalace借鉴）
# =============================================================================
def classify_intent(query: str) -> str:
    """
    根据关键词判断查询意图类型
    - temporal: 时间/时序类问题（when/多久/最近）
    - causal: 原因/推理类问题（why/为什么/如何）
    - exploratory: 探索/比较类问题（探索/对比/方案）
    - general: 通用查询
    """
    query_lower = query.lower()
    scores = {}
    for intent, keywords in INTENT_KEYWORDS.items():
        scores[intent] = sum(1 for kw in keywords if kw in query_lower)
    
    if not scores or max(scores.values()) == 0:
        return "general"
    return max(scores, key=scores.get)


def get_intent_weight_adjustment(intent: str) -> Dict[str, float]:
    """
    根据意图类型调整检索权重
    - temporal: 提高时效性权重
    - causal: 提高语义权重
    - exploratory: 提高重要性权重
    """
    adjustments = {
        "temporal":    {"alpha": 0.30, "beta": 0.50, "gamma": 0.20},
        "causal":      {"alpha": 0.50, "beta": 0.25, "gamma": 0.25},
        "exploratory": {"alpha": 0.30, "beta": 0.20, "gamma": 0.50},
        "general":     {"alpha": 0.40, "beta": 0.30, "gamma": 0.30},
    }
    return adjustments.get(intent, adjustments["general"])


# =============================================================================
# BM25 实现（MemPalace借鉴，真正的BM25公式）
# =============================================================================
class BM25Scorer:
    """
    真正的BM25评分器
    BM25公式: score(D,Q) = Σ IDF(qi) × (tf(qi,D) × (k+1)) / (tf(qi,D) + k × (1-b+b×|D|/avgdl))
    """
    
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.doc_count = 0
        self.avg_doc_len = 0
        self.doc_freqs = {}  # term -> doc_freq
        self.idf_cache = {}
    
    def index_corpus(self, documents: List[Tuple[str, Dict]]):
        """
        索引整个语料库
        documents: List of (doc_id, doc_content_dict)
        """
        total_len = 0
        for doc_id, doc in documents:
            text = self._extract_text(doc)
            terms = self._tokenize(text)
            total_len += len(terms)
            self.doc_count += 1
            
            for term in set(terms):
                self.doc_freqs[term] = self.doc_freqs.get(term, 0) + 1
        
        self.avg_doc_len = total_len / max(self.doc_count, 1)
    
    def _extract_text(self, doc: Dict) -> str:
        """从节点提取可检索文本"""
        parts = [
            doc.get("title", ""),
            doc.get("content", ""),
            doc.get("summary", ""),
        ]
        tags = doc.get("tags", [])
        if isinstance(tags, list):
            parts.extend(tags)
        return " ".join(str(p) for p in parts if p)
    
    def _tokenize(self, text: str) -> List[str]:
        """简单分词"""
        import re
        text = text.lower()
        tokens = re.findall(r'[\w\u4e00-\u9fff]+', text)
        return [t for t in tokens if len(t) > 1]
    
    def _compute_idf(self, term: str) -> float:
        """计算IDF"""
        if term in self.idf_cache:
            return self.idf_cache[term]
        
        n = self.doc_count
        df = self.doc_freqs.get(term, 0)
        # IDF公式: log((n - df + 0.5) / (df + 0.5))
        idf = math.log((n - df + 0.5) / (df + 0.5) + 1)
        self.idf_cache[term] = idf
        return idf
    
    def score(self, doc: Dict, query_terms: List[str]) -> float:
        """计算单个文档的BM25分数"""
        text = self._extract_text(doc)
        doc_terms = self._tokenize(text)
        doc_len = len(doc_terms)
        
        score = 0.0
        for term in query_terms:
            tf = doc_terms.count(term)
            if tf == 0:
                continue
            idf = self._compute_idf(term)
            # BM25公式
            term_score = idf * (tf * (self.k1 + 1)) / (tf + self.k1 * (1 - self.b + self.b * doc_len / max(self.avg_doc_len, 1)))
            score += term_score
        
        return score


# =============================================================================
# Ebbinghaus遗忘曲线 + 复合评分（混合框架借鉴）
# =============================================================================
def compute_recency_score(last_accessed: Optional[str], half_life_days: float = HALF_LIFE_DAYS) -> float:
    """
    Ebbinghaus遗忘曲线计算时效分数
    decay = 0.5 ^ (days_elapsed / half_life)
    """
    if not last_accessed:
        return 0.5  # 从未访问过，给中间值
    
    try:
        last_time = datetime.fromisoformat(last_accessed.replace("Z", "+00:00"))
        days_elapsed = (datetime.now() - last_time.replace(tzinfo=None)).days
    except (ValueError, AttributeError):
        return 0.5
    
    decay = 0.5 ** (days_elapsed / half_life_days)
    return min(decay, 1.0)


def compute_composite_score(
    semantic_sim: float,
    recency: float,
    importance: float,
    alpha: float = DEFAULT_ALPHA,
    beta: float = DEFAULT_BETA,
    gamma: float = DEFAULT_GAMMA,
) -> float:
    """
    复合评分：语义×α + 时效×β + 重要性×γ
    语义: BM25或embedding相似度 (0-1)
    时效: Ebbinghaus衰减分数 (0-1)
    重要性: 节点原始重要性归一化 (0-1)
    """
    return alpha * semantic_sim + beta * recency + gamma * importance


def compute_node_quality_score(node: Dict) -> float:
    """
    计算节点质量分数（0-1），来自LLM Wiki的Schema规范
    - 有标题 +0.1
    - 有≥2个标签 +0.1
    - 重要性≥7 +0.1
    - 有摘要 +0.1
    - 有来源 +0.1
    - 有AAAK压缩版本 +0.1
    """
    score = 0.5
    if node.get("title"):
        score += 0.1
    tags = node.get("tags", [])
    if isinstance(tags, list) and len(tags) >= 2:
        score += 0.1
    if node.get("importance", 0) >= 7:
        score += 0.1
    if node.get("summary"):
        score += 0.1
    if node.get("source"):
        score += 0.1
    if node.get("aaak_compressed"):
        score += 0.1
    return min(score, 1.0)


# =============================================================================
# Embedding缓存（MemPalace借鉴）
# =============================================================================
VECTOR_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def get_cached_embedding(text_hash: str) -> Optional[List[float]]:
    """从缓存读取embedding，避免重复Zhipu API调用"""
    cache_file = VECTOR_CACHE_DIR / f"{text_hash}.json"
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("embedding")
        except (json.JSONDecodeError, KeyError):
            pass
    return None


def cache_embedding(text_hash: str, embedding: List[float]):
    """缓存embedding到磁盘"""
    cache_file = VECTOR_CACHE_DIR / f"{text_hash}.json"
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump({"embedding": embedding, "cached_at": datetime.now().isoformat()}, f)
    except Exception:
        pass  # 缓存失败不影响主流程


def hash_text(text: str) -> str:
    """计算文本MD5哈希，用于缓存键"""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


# =============================================================================
# 主检索器
# =============================================================================
class Retriever:
    """动态混合检索器 v2.0"""

    def __init__(self, alpha: float = DEFAULT_ALPHA, beta: float = DEFAULT_BETA, gamma: float = DEFAULT_GAMMA):
        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma
        self.bm25_scorer = BM25Scorer()
        self._build_bm25_index()

    def _build_bm25_index(self):
        """启动时构建BM25索引"""
        documents = []
        for search_dir in [MEMORY_DIR, KNOWLEDGE_DIR]:
            if not search_dir.exists():
                continue
            for node_file in search_dir.rglob("*.json"):
                try:
                    with open(node_file, "r", encoding="utf-8") as f:
                        node = json.load(f)
                    documents.append((node.get("node_id", node_file.stem), node))
                except Exception:
                    continue
        
        if documents:
            self.bm25_scorer.index_corpus(documents)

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
        主检索入口：意图路由 → 三路召回 → 复合评分 → 融合排序

        Args:
            query: 查询文本
            top_k: 返回前K个
            node_types: 限定节点类型
            use_bm25: 启用BM25关键词检索
            use_embedding: 启用Embedding语义检索
            use_llm: 启用LLM推理关联
            context: 额外上下文

        Returns:
            {
                "query": str,
                "intent": str,  # 新增：意图类型
                "results": [...],
                "paths": [...],
                "sources": {"bm25": N, "embedding": N, "llm": N},
                "weights_used": {...},
                "query_time": str,
            }
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Step 1: 意图分类
        intent = classify_intent(query)
        intent_adjustments = get_intent_weight_adjustment(intent)
        
        # Step 2: 根据意图调整权重
        adjusted_alpha = self.alpha * intent_adjustments["alpha"] / DEFAULT_ALPHA
        adjusted_beta = self.beta * intent_adjustments["beta"] / DEFAULT_BETA
        adjusted_gamma = self.gamma * intent_adjustments["gamma"] / DEFAULT_GAMMA
        # 归一化
        total = adjusted_alpha + adjusted_beta + adjusted_gamma
        adjusted_weights = {
            "alpha": adjusted_alpha / total,
            "beta": adjusted_beta / total,
            "gamma": adjusted_gamma / total,
        }

        results = {"bm25": [], "embedding": [], "llm": []}
        sources = {"bm25": 0, "embedding": 0, "llm": 0}

        # Step 3: 三路召回
        if use_bm25:
            query_terms = self.bm25_scorer._tokenize(query)
            bm25_results = self._bm25_search(query_terms, top_k * 2, node_types)
            results["bm25"] = bm25_results
            sources["bm25"] = len(bm25_results)

        if use_embedding:
            emb_results = self._embedding_search(query, top_k * 2, node_types)
            results["embedding"] = emb_results
            sources["embedding"] = len(emb_results)

        if use_llm:
            llm_results = self._llm_infer(query, top_k, context)
            results["llm"] = llm_results
            sources["llm"] = len(llm_results)

        # Step 4: 融合排序（带复合评分）
        fused_results = self._fuse_with_composite(
            results,
            weights=adjusted_weights,
            top_k=top_k,
        )

        # Step 5: 构建关联路径
        paths = self._build_paths(fused_results)

        # Step 6: 记录检索历史（Harness反馈闭环）
        self._log_retrieval(query, intent, timestamp, sources, len(fused_results))

        return {
            "query": query,
            "intent": intent,
            "results": fused_results,
            "paths": paths,
            "sources": sources,
            "weights_used": adjusted_weights,
            "query_time": timestamp,
        }

    def _bm25_search(
        self,
        query_terms: List[str],
        top_k: int,
        node_types: Optional[List[str]],
    ) -> List[Dict[str, Any]]:
        """BM25关键词检索"""
        scored = []
        for search_dir in [MEMORY_DIR, KNOWLEDGE_DIR]:
            if not search_dir.exists():
                continue
            for node_file in search_dir.rglob("*.json"):
                try:
                    with open(node_file, "r", encoding="utf-8") as f:
                        node = json.load(f)
                    
                    if node_types and node.get("node_type") not in node_types:
                        continue
                    
                    bm25_score = self.bm25_scorer.score(node, query_terms)
                    if bm25_score > 0:
                        # 归一化到0-1（BM25分数无上界）
                        norm_score = min(bm25_score / 10.0, 1.0)
                        
                        recency = compute_recency_score(node.get("last_accessed"))
                        importance = min((node.get("importance", 5) or 5) / 10.0, 1.0)
                        
                        # 复合评分
                        composite = compute_composite_score(
                            norm_score, recency, importance,
                            alpha=0.50, beta=0.25, gamma=0.25
                        )
                        
                        scored.append({
                            "node": node,
                            "bm25_score": bm25_score,
                            "norm_score": norm_score,
                            "recency": recency,
                            "importance": importance,
                            "composite": composite,
                            "match_type": "bm25",
                        })
                except Exception:
                    continue
        
        scored.sort(key=lambda x: x["composite"], reverse=True)
        return scored[:top_k]

    def _embedding_search(
        self,
        query: str,
        top_k: int,
        node_types: Optional[List[str]],
    ) -> List[Dict[str, Any]]:
        """Embedding语义检索（带缓存）"""
        from .vector_indexer import get_vector_indexer
        
        # 检查缓存
        query_hash = hash_text(query)
        cached_emb = get_cached_embedding(query_hash)
        
        try:
            indexer = get_vector_indexer()
            if cached_emb:
                query_embedding = cached_emb
            else:
                query_embedding = indexer.embed_query(query)
                if query_embedding:
                    cache_embedding(query_hash, query_embedding)
            
            if not query_embedding:
                return []
            
            candidates = indexer.search_vectors(query_embedding, top_k * 3)
            
            results = []
            for node_id, similarity in candidates:
                node = self._get_node_by_id(node_id)
                if node and (not node_types or node.get("node_type") in node_types):
                    recency = compute_recency_score(node.get("last_accessed"))
                    importance = min((node.get("importance", 5) or 5) / 10.0, 1.0)
                    
                    composite = compute_composite_score(
                        similarity, recency, importance,
                        alpha=0.40, beta=0.30, gamma=0.30
                    )
                    
                    results.append({
                        "node": node,
                        "embedding_score": similarity,
                        "recency": recency,
                        "importance": importance,
                        "composite": composite,
                        "match_type": "embedding",
                    })
            
            results.sort(key=lambda x: x["composite"], reverse=True)
            return results[:top_k]
            
        except Exception:
            return []

    def _llm_infer(
        self,
        query: str,
        top_k: int,
        context: Optional[Dict],
    ) -> List[Dict[str, Any]]:
        """LLM推理关联检索"""
        from .minimax_integration import call_llm
        
        # 先用embedding找候选
        emb_candidates = self._embedding_search(query, top_k * 3, None)
        if not emb_candidates:
            return []
        
        candidate_context = "\n".join([
            f"- {r['node'].get('title', r['node'].get('node_id', 'unknown'))}: {r['node'].get('summary', r['node'].get('content', ''))[:200]}"
            for r in emb_candidates[:5]
        ])
        
        prompt = f"""用户查询：{query}

相关候选记忆：
{candidate_context}

请判断哪些候选与查询相关，返回JSON数组格式：
[{{"node_id": "...", "relevance": 0.0-1.0, "reason": "简短理由"}}]

只返回JSON，不要其他文字。"""
        
        try:
            response = call_llm(prompt, max_tokens=1000)
            parsed = json.loads(response)
            
            results = []
            node_map = {r["node"]["node_id"]: r for r in emb_candidates}
            for item in parsed:
                if item.get("node_id") in node_map and item.get("relevance", 0) > 0.3:
                    r = node_map[item["node_id"]]
                    r["llm_relevance"] = item["relevance"]
                    r["llm_reason"] = item.get("reason", "")
                    r["composite"] = item["relevance"] * 0.7 + r.get("composite", 0) * 0.3
                    results.append(r)
            
            results.sort(key=lambda x: x["composite"], reverse=True)
            return results[:top_k]
        except Exception:
            return emb_candidates[:top_k]

    def _fuse_with_composite(
        self,
        results: Dict[str, List],
        weights: Dict[str, float],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        """用复合评分融合三路结果"""
        all_results = {}
        
        # BM25贡献
        for r in results.get("bm25", []):
            node_id = r["node"]["node_id"]
            if node_id not in all_results:
                all_results[node_id] = {
                    "node": r["node"],
                    "scores": {"bm25": 0, "embedding": 0, "llm": 0},
                    "composite": 0,
                }
            all_results[node_id]["scores"]["bm25"] = r.get("norm_score", 0)
            all_results[node_id]["composite"] += weights["alpha"] * r.get("norm_score", 0)
        
        # Embedding贡献
        for r in results.get("embedding", []):
            node_id = r["node"]["node_id"]
            if node_id not in all_results:
                all_results[node_id] = {
                    "node": r["node"],
                    "scores": {"bm25": 0, "embedding": 0, "llm": 0},
                    "composite": 0,
                }
            all_results[node_id]["scores"]["embedding"] = r.get("embedding_score", 0)
            all_results[node_id]["composite"] += weights["beta"] * r.get("embedding_score", 0)
        
        # LLM贡献
        for r in results.get("llm", []):
            node_id = r["node"]["node_id"]
            if node_id not in all_results:
                all_results[node_id] = {
                    "node": r["node"],
                    "scores": {"bm25": 0, "embedding": 0, "llm": 0},
                    "composite": 0,
                }
            all_results[node_id]["scores"]["llm"] = r.get("llm_relevance", 0)
            all_results[node_id]["composite"] += weights["gamma"] * r.get("llm_relevance", 0)
        
        # 加入recency和importance的隐式权重（在各路中已计算）
        fused = []
        for node_id, data in all_results.items():
            node = data["node"]
            recency = compute_recency_score(node.get("last_accessed"))
            importance = min((node.get("importance", 5) or 5) / 10.0, 1.0)
            
            # 复合评分完整版：语义贡献 + 时效×0.15 + 重要性×0.15
            data["composite"] = data["composite"] + 0.15 * recency + 0.15 * importance
            data["recency"] = recency
            data["importance"] = importance
            data["quality_score"] = compute_node_quality_score(node)
            fused.append(data)
        
        fused.sort(key=lambda x: x["composite"], reverse=True)
        return fused[:top_k]

    def _get_node_by_id(self, node_id: str) -> Optional[Dict]:
        """通过节点ID获取节点"""
        for search_dir in [MEMORY_DIR, KNOWLEDGE_DIR]:
            if not search_dir.exists():
                continue
            for node_file in search_dir.rglob("*.json"):
                if node_file.stem == node_id:
                    try:
                        with open(node_file, "r", encoding="utf-8") as f:
                            return json.load(f)
                    except Exception:
                        pass
        return None

    def _build_paths(self, results: List[Dict]) -> List[Dict]:
        """构建关联路径描述"""
        paths = []
        for r in results[:5]:
            node = r.get("node", {})
            node_id = node.get("node_id", "")
            
            path_parts = []
            if node.get("layer"):
                path_parts.append(f"L{node['layer']}")
            if node.get("node_type"):
                path_parts.append(node["node_type"])
            if node.get("title"):
                path_parts.append(node["title"][:20])
            
            paths.append({
                "node_id": node_id,
                "path": " → ".join(path_parts) if path_parts else node_id,
                "composite_score": r.get("composite", 0),
            })
        return paths

    def _log_retrieval(
        self,
        query: str,
        intent: str,
        timestamp: str,
        sources: Dict[str, int],
        result_count: int,
    ):
        """记录检索历史（Harness反馈闭环）"""
        RETRIEVAL_HISTORY.parent.mkdir(parents=True, exist_ok=True)
        
        log_entry = {
            "timestamp": timestamp,
            "query": query,
            "intent": intent,
            "sources": sources,
            "result_count": result_count,
        }
        
        with open(RETRIEVAL_HISTORY, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")

    def retrieve_by_node_id(self, node_id: str) -> Optional[Dict]:
        """通过节点ID直接获取"""
        return self._get_node_by_id(node_id)

    def retrieve_by_association(
        self,
        seed_node_id: str,
        depth: int = 2,
        relation_filter: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """通过关联关系检索（图遍历）"""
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


# =============================================================================
# 惰性单例
# =============================================================================
_retriever_instance = None

def get_retriever() -> Retriever:
    """获取Retriever单例"""
    global _retriever_instance
    if _retriever_instance is None:
        _retriever_instance = Retriever()
    return _retriever_instance
