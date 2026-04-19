# Living Memory Framework v2.0

> 让AI拥有"活"的记忆——永不删除、全量关联、动态调用、自驱动进化。

基于MemPalace记忆宫殿 + Harness感知闭环 + LLM Wiki三层 + 动态混合检索（BM25 + Zhipu Embedding-3 + LLM判断）五层合一。

---

## 核心特性

- **永不删除**：删除→标记+归档，修改→新版本+旧版入L4，版本链追踪所有变更
- **五层索引**：时间/类型/语义全索引，所有文本节点生成embedding-3向量（1024维）
- **自循环闭环**：感知→存储→关联→检索→反思→成长 完整闭环
- **Ebbinghaus驱动**：活力分数自动衰减，访问即回升，层级动态调整
- **AAAK压缩**：长内容自动压缩（30倍），保留原文同时生成精简版
- **Lint质检**：10项质量检查确保知识图谱健康度
- **版本链**：节点修改旧版不删除，标记migrated_to追踪版本历史

---

## 架构图

```
┌─────────────────────────────────────────────────────┐
│              LivingMemory Facade                      │
│                                                      │
│   perceive → encode → associate                      │
│             → retrieve → reflect → grow              │
└─────────────────────────────────────────────────────┘

retrieve.py   意图路由器 · BM25 · 复合评分 · Ebbinghaus · 向量缓存
encode.py     AAAK压缩(30x) · 分块 · 质量评分 · 活力分数
associate.py  版本链机制 · follow_version_chain · 边迁移
reflect.py    Lint检查(10项) · lint_batch · lint_all
grow.py       Ebbinghaus动态分层 · consolidate_all_nodes
vector_indexer.py  Zhipu embedding-3 · cosine相似度检索
```

---

## 目录结构

```
living-memory-framework/
├── L0-core/           # 核心身份层（永不删除）
│   ├── identity.soul  # 核心人格
│   └── identity.user   # 核心用户画像
├── engine/             # 六大核心引擎
│   ├── retrieve.py     # 意图路由 + BM25 + 复合评分 + Ebbinghaus + 缓存
│   ├── encode.py       # AAAK压缩 + 分块 + 质量评分 + 活力分数
│   ├── associate.py    # 版本链 + follow_version_chain + 边迁移
│   ├── reflect.py      # Lint检查(10项) + lint_batch + lint_all
│   ├── grow.py         # Ebbinghaus动态分层 + consolidate_all_nodes
│   ├── perceive.py     # 感知器（9种节点类型）
│   └── vector_indexer.py  # Zhipu embedding-3 向量索引
├── harness/            # Harness感知闭环
│   ├── guides/         # 活跃规则集
│   └── sensors/        # 传感器（反馈检测）
├── integration/        # MiniMax LLM集成
└── skills/             # Skills注册表
```

---

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/haoqimeng1992/living-memory-framework.git
cd living-memory-framework
```

### 2. 配置环境变量

```bash
export MINIMAX_API_KEY="your_minimax_api_key"
export ZHIPU_API_KEY="your_zhipu_api_key"  # 可选，向量功能需要
```

### 3. 安装依赖

```bash
pip install numpy scipy
```

### 4. 初始化

```python
import sys
sys.path.insert(0, ".")
from engine import LivingMemory

lm = LivingMemory()

# 感知
lm.perceive(source="user_input", content="用户说的话", tags=["创作"])

# 检索
results = lm.retrieve("之前提到的那个记忆")

# 反思失败
lm.reflect_on_failure(task="视频生成", error="RPM limit")

# 批量建向量索引
lm.build_vector_index()
```

---

## 核心模块详解

### retrieve.py — 意图路由器 + BM25 + 复合评分

**意图分类**（4类型）：
- `temporal`：时间查询（"之前"/"recent"/"latest"）
- `causal`：因果查询（"why"/"原因"）
- `exploratory`：探索查询（"方案"/"compare"）
- `general`：通用

**BM25公式**：
```
score(D,Q) = Σ IDF(qi) × (tf(qi,D) × (k+1)) / (tf(qi,D) + k × (1-b+b×|D|/avgdl))
k1=1.5, b=0.75
```

**复合评分**：
```
composite = α×语义 + β×时效 + γ×重要性
α=0.40, β=0.30, γ=0.30（可自适应调整）
```

**Ebbinghaus遗忘曲线**：
```
decay = 0.5^(days_elapsed / half_life_days)
30天前 → 0.5（半衰）
60天前 → 0.25
90天前 → 0.125
```

---

### encode.py — AAAK压缩 + 分块 + 质量评分

**AAAK格式**：`[类型]|[关键实体]|[核心事件]|[结论/影响]`

**质量评分10维度**：
- 有标题 +0.1
- ≥2个标签 +0.1
- 重要性≥7 +0.1
- 有摘要 +0.1
- 有来源 +0.1
- 有AAAK压缩 +0.1
- 有分块 +0.1
- 内容>500字 +0.1
- 有UUID +0.1

**活力分数**：
```
vitality = importance × decay × min(access_count/10, 1.0)
```

---

### associate.py — 版本链机制

```
修改节点时：
1. 创建新节点，标记 version_of=旧节点ID
2. 更新旧节点，标记 migrated_to=新节点ID（不是删除！）
3. 迁移旧节点的边到新节点

查询时：follow_version_chain() 自动追踪到最新版本
```

---

### reflect.py — Lint质量检查

**10项检查**：
1. 必填字段（node_id/node_type/content/created_at）
2. 内容长度（<20字警告，>50000字警告）
3. 标签数量（0个警告，>20个警告）
4. 重要性值（应为1-10整数）
5. 摘要存在性
6. 节点一致性
7. 向量化检查
8. 关联边数量（≥1条）
9. 版本链冲突检查
10. AAAK压缩检查（长内容≥500字）

---

### grow.py — Ebbinghaus动态分层

**层级决策**：
- importance=10 → L0（永不降级）
- vitality>0.7 → L1（7天内高频）
- vitality 0.3-0.7 → L2（30天内）
- vitality 0.1-0.3 → L3（90天以上）
- vitality<0.1 → L4归档（永不删除）

**consolidate_all_nodes()**：每日cron调用，全量扫描，更新活力分数和层级

---

## 向量检索（Zhipu embedding-3）

```python
# 初始化向量索引
indexer = get_vector_indexer()
indexer.initialize_vector_index()

# 批量建索引
indexer.batch_index_nodes(node_ids=[...])

# 语义检索
results = indexer.search_by_embedding("食梦阁怎么写", top_k=5)
```

- 模型：Zhipu embedding-3（1024维）
- 成本：¥0.5/百万Token（建库约¥0.1）
- 存储：`vectors_1024.bin`（二进制）+ `meta.json`（元数据）

---

## License

MIT
