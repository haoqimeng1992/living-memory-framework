"""
向量索引构建器 VectorIndexer
职责：使用Zhipu embedding-3为所有节点生成向量，建立向量检索索引
永不删除原则：向量只增不减，旧向量保留用于版本对比
"""

import json
import struct
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import hashlib

BASE = Path.home() / ".hermes" / "living-memory"
KNOWLEDGE_DIR = BASE / "knowledge"
MEMORY_DIR = BASE / "memory"
EMBEDDING_DIR = KNOWLEDGE_DIR / "embedding"

# Zhipu embedding-3 配置
ZHIPU_API = "https://open.bigmodel.cn/api/paas/v4/embeddings"  # Zhipu Embedding API
ZHIPU_MODEL = "embedding-3"
DEFAULT_DIMENSIONS = 1024
MAX_BATCH_SIZE = 100


class VectorIndexer:
    """向量索引器：节点文本 → 向量 → 二进制向量库"""

    def __init__(self, dimensions: int = DEFAULT_DIMENSIONS):
        self.dimensions = dimensions
        self._ensure_dirs()
        self.api_key = self._load_api_key()

    def build_index(
        self,
        node_dirs: List[Path] = None,
        force_rebuild: bool = False,
    ) -> Dict[str, Any]:
        """
        为所有节点构建向量索引

        Args:
            node_dirs: 要索引的目录列表，默认[memory, knowledge]
            force_rebuild: 是否强制重建

        Returns:
            索引构建结果统计
        """
        if node_dirs is None:
            node_dirs = [
                MEMORY_DIR / "L1-core",
                KNOWLEDGE_DIR / "entities",
            ]

        # 检查是否已有索引
        index_meta = EMBEDDING_DIR / "meta.json"
        if index_meta.exists() and not force_rebuild:
            with open(index_meta, "r", encoding="utf-8") as f:
                meta = json.load(f)
            return {
                "status": "already_exists",
                "total_vectors": meta.get("total_vectors", 0),
                "dimensions": meta.get("dimensions", 0),
                "last_updated": meta.get("last_updated", ""),
            }

        # 收集所有待向量化的文本
        all_texts = []
        all_node_refs = []

        for node_dir in node_dirs:
            if not node_dir.exists():
                continue

            for node_file in node_dir.rglob("*.json"):
                with open(node_file, "r", encoding="utf-8") as f:
                    node = json.load(f)

                if node.get("embedding") is not None:
                    continue  # 已有向量，跳过

                # 组合标题+摘要+标签作为向量化文本
                text_to_embed = self._prepare_text(node)
                if text_to_embed:
                    all_texts.append(text_to_embed)
                    all_node_refs.append({
                        "node_id": node["node_id"],
                        "node_type": node.get("node_type", "unknown"),
                        "path": str(node_file),
                        "text": text_to_embed,
                    })

        # 批量向量化
        if not all_texts:
            return {"status": "no_new_texts", "total_vectors": 0}

        vectors = self._embed_batch(all_texts)

        # 保存向量
        vector_bin_path = EMBEDDING_DIR / f"vectors_{self.dimensions}.bin"
        index_path = EMBEDDING_DIR / f"index_{self.dimensions}.json"

        # 追加到二进制向量库
        self._append_vectors(vector_bin_path, vectors)

        # 保存索引（node_id → 向量偏移量）
        index_data = self._build_index_data(vector_bin_path, all_node_refs, vectors)
        with open(index_path, "w", encoding="utf-8") as f:
            json.dump(index_data, f, ensure_ascii=False, indent=2)

        # 更新元数据
        self._update_meta(len(vectors))

        # 更新节点的embedding字段
        self._update_node_embeddings(all_node_refs, vectors)

        return {
            "status": "success",
            "total_vectors": len(vectors),
            "dimensions": self.dimensions,
            "timestamp": datetime.now().strftime("%Y%m%d_%H%M%S"),
        }

    def add_vector(
        self,
        node_id: str,
        text: str,
        node_path: str = "",
    ) -> Optional[str]:
        """
        为单个节点添加向量
        """
        vector = self._embed_single(text)
        if not vector:
            return None

        vector_id = self._append_single_vector(vector)

        # 更新节点文件
        if node_path:
            with open(node_path, "r", encoding="utf-8") as f:
                node = json.load(f)
            node["embedding"] = vector_id
            node["vector_dimensions"] = self.dimensions
            with open(node_path, "w", encoding="utf-8") as f:
                json.dump(node, f, ensure_ascii=False, indent=2)

        # 追加到索引
        index_path = EMBEDDING_DIR / f"index_{self.dimensions}.json"
        if index_path.exists():
            with open(index_path, "r", encoding="utf-8") as f:
                index_data = json.load(f)
        else:
            index_data = {}

        index_data[vector_id] = {
            "node_id": node_id,
            "offset": self._get_offset(len(vector)),  # 需要追踪
        }

        return vector_id

    def search_similar(
        self,
        query: str,
        top_k: int = 5,
        node_types: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        语义相似度搜索

        Args:
            query: 查询文本
            top_k: 返回前K个结果
            node_types: 限定节点类型

        Returns:
            相似节点列表（含相似度分数）
        """
        # 向量化查询
        query_vector = self._embed_single(query)
        if not query_vector:
            return []

        # 加载索引
        index_path = EMBEDDING_DIR / f"index_{self.dimensions}.json"
        vector_bin_path = EMBEDDING_DIR / f"vectors_{self.dimensions}.bin"

        if not index_path.exists() or not vector_bin_path.exists():
            return []

        with open(index_path, "r", encoding="utf-8") as f:
            index_data = json.load(f)

        # 计算与所有向量的相似度
        similarities = []
        for vector_id, info in index_data.items():
            node_type = info.get("node_type", "unknown")
            if node_types and node_type not in node_types:
                continue

            # 从二进制文件读取向量
            vector = self._read_vector(vector_bin_path, info["offset"])
            if vector:
                sim = self._cosine_similarity(query_vector, vector)
                similarities.append({
                    "node_id": info["node_id"],
                    "node_type": node_type,
                    "similarity": sim,
                    "vector_id": vector_id,
                })

        # 排序返回top_k
        similarities.sort(key=lambda x: x["similarity"], reverse=True)
        return similarities[:top_k]

    def _embed_single(self, text: str) -> Optional[List[float]]:
        """调用Zhipu embedding-3向量化单条文本"""
        import urllib.request
        import urllib.error

        payload = {
            "model": ZHIPU_MODEL,
            "input": text[:8000],  # 限制长度
            "dimensions": self.dimensions,
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        try:
            req = urllib.request.Request(
                ZHIPU_API,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode("utf-8"))

            return result.get("data", [{}])[0].get("embedding", [])

        except Exception as e:
            print(f"[VectorIndexer] Embedding failed: {e}")
            return None

    def _embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量向量化"""
        vectors = []
        for i in range(0, len(texts), MAX_BATCH_SIZE):
            batch = texts[i:i + MAX_BATCH_SIZE]
            batch_vectors = self._embed_batch_api(batch)
            vectors.extend(batch_vectors)
        return vectors

    def _embed_batch_api(self, texts: List[str]) -> List[List[float]]:
        """调用批量向量化API"""
        import urllib.request

        payload = {
            "model": ZHIPU_MODEL,
            "input": [t[:8000] for t in texts],
            "dimensions": self.dimensions,
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

        try:
            req = urllib.request.Request(
                ZHIPU_API,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read().decode("utf-8"))

            return [item.get("embedding", []) for item in result.get("data", [])]

        except Exception as e:
            print(f"[VectorIndexer] Batch embedding failed: {e}")
            return [[] for _ in texts]

    def _prepare_text(self, node: Dict) -> str:
        """准备向量化文本"""
        parts = [
            node.get("title", ""),
            node.get("summary", ""),
            " ".join(node.get("tags", [])),
            node.get("node_type", ""),
        ]
        return " | ".join(p for p in parts if p)

    def _append_vectors(self, bin_path: Path, vectors: List[List[float]]):
        """追加向量到二进制文件"""
        mode = "ab" if bin_path.exists() else "wb"
        with open(bin_path, mode) as f:
            for vector in vectors:
                # 序列化为紧凑二进制
                data = struct.pack(f"{len(vector)}f", *vector)
                f.write(data)

    def _append_single_vector(self, vector: List[float]) -> Optional[str]:
        """追加单个向量，返回vector_id"""
        if not vector:
            return None

        vector_id = f"vec_{hashlib.md5(str(vector).encode()).hexdigest()[:12]}"

        vector_bin_path = EMBEDDING_DIR / f"vectors_{self.dimensions}.bin"
        self._append_vectors(vector_bin_path, [vector])

        return vector_id

    def _read_vector(self, bin_path: Path, offset: int) -> Optional[List[float]]:
        """从二进制文件读取向量"""
        try:
            with open(bin_path, "rb") as f:
                f.seek(offset)
                data = f.read(self.dimensions * 4)
                return list(struct.unpack(f"{self.dimensions}f", data))
        except Exception:
            return None

    def _get_offset(self, vector_len: int) -> int:
        """计算向量在二进制文件中的偏移量"""
        # 简化：每次追加都记在文件末尾
        # 实际应该维护一个偏移表
        vector_bin_path = EMBEDDING_DIR / f"vectors_{self.dimensions}.bin"
        if vector_bin_path.exists():
            return vector_bin_path.stat().st_size
        return 0

    def _build_index_data(
        self,
        bin_path: Path,
        node_refs: List[Dict],
        vectors: List[List[float]],
    ) -> Dict:
        """构建索引数据"""
        index = {}
        current_offset = bin_path.stat().st_size if bin_path.exists() else 0

        for ref, vector in zip(node_refs, vectors):
            vector_id = f"vec_{hashlib.md5(str(vector).encode()).hexdigest()[:12]}"
            index[vector_id] = {
                "node_id": ref["node_id"],
                "node_type": ref["node_type"],
                "offset": current_offset,
                "dimensions": len(vector),
            }
            current_offset += len(vector) * 4  # float32 = 4 bytes

        return index

    def _update_meta(self, new_count: int):
        """更新元数据"""
        meta_path = EMBEDDING_DIR / "meta.json"

        meta = {}
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

        meta["total_vectors"] = meta.get("total_vectors", 0) + new_count
        meta["dimensions"] = self.dimensions
        meta["model"] = ZHIPU_MODEL
        meta["last_updated"] = datetime.now().strftime("%Y%m%d_%H%M%S")
        meta["api"] = ZHIPU_API

        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

    def _update_node_embeddings(
        self,
        node_refs: List[Dict],
        vectors: List[List[float]],
    ):
        """更新节点文件的embedding字段"""
        import hashlib

        for ref, vector in zip(node_refs, vectors):
            vector_id = f"vec_{hashlib.md5(str(vector).encode()).hexdigest()[:12]}"

            try:
                with open(ref["path"], "r", encoding="utf-8") as f:
                    node = json.load(f)
                node["embedding"] = vector_id
                node["vector_dimensions"] = self.dimensions
                node["vector_model"] = ZHIPU_MODEL
                with open(ref["path"], "w", encoding="utf-8") as f:
                    json.dump(node, f, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"[VectorIndexer] Failed to update node {ref['path']}: {e}")

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """计算余弦相似度"""
        dot = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = sum(a * a for a in vec1) ** 0.5
        norm2 = sum(b * b for b in vec2) ** 0.5
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot / (norm1 * norm2)

    def _load_api_key(self) -> str:
        """加载Zhipu API Key"""
        # 优先从环境变量读取
        api_key = os.environ.get("ZHIPU_API_KEY"  # ⚠️ REQUIRED: Your Zhipu AI API Key, "")
        if api_key:
            return api_key

        # 从配置文件读取
        config_path = Path.home() / ".hermes" / "config" / "zhipu.json"
        if config_path.exists():
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
                return config.get("api_key", "")

        return ""

    def _ensure_dirs(self):
        """确保目录存在"""
        EMBEDDING_DIR.mkdir(parents=True, exist_ok=True)


# 单例
_vector_indexer = None

def get_vector_indexer(dimensions: int = DEFAULT_DIMENSIONS) -> VectorIndexer:
    global _vector_indexer
    if _vector_indexer is None:
        _vector_indexer = VectorIndexer(dimensions)
    return _vector_indexer
