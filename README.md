# Living Memory Framework（活体记忆框架）

> 让AI拥有"活"的记忆——永不删除、全量关联、动态调用、自驱动进化。

**作者**：时梦奇（基于Hermes Agent框架）
**灵感来源**：MemPalace记忆宫殿 + Harness感知闭环 + LLM Wiki三层架构 + 动态混合检索

---

## 核心特性

| 特性 | 说明 |
|------|------|
| **永不删除** | 所有内容标记归档而非删除，错误信息是矿不是垃圾 |
| **五仓分立** | RAW/MEMORY/KNOWLEDGE/SKILLS/EXPERIENCE 分类存储 |
| **四谱关联** | Memory/Knowledge/Skill/Experience 节点全连通图谱 |
| **三路检索** | BM25关键词 + Zhipu Embedding语义 + LLM推理混合 |
| **感知闭环** | 感知→存储→关联→反思→成长 完整自循环 |
| **Harness护栏** | Guides前馈 + Sensors反馈 双机制约束AI行为 |
| **版本链** | migrated_to指向新版本，历史可追溯 |
| **活力衰减** | Ebbinghaus遗忘曲线计算，重要记忆自动强化 |

---

## 目录结构

```
living-memory/
├── L0-core/                    # L0核心层（永不删除）
│   ├── identity.soul           # AI身份锚
│   ├── identity.user           # 用户画像
│   ├── identity.iron-laws     # 铁律（Token安全等）
│   ├── core-graph.json        # 核心关系图谱
│   └── op-log.lifetime        # 终身操作日志
├── engine/                     # 六大引擎
│   ├── perceive.py            # 感知器（9种节点类型）
│   ├── encode.py              # 编码器（结构化节点生成）
│   ├── associate.py           # 关联器（边网构建，≥1条边/节点）
│   ├── retrieve.py            # 检索器（三路混合召回）
│   ├── reflect.py             # 反思器（隐性知识提炼）
│   ├── grow.py                # 成长器（规则激活/技能升级）
│   └── vector_indexer.py      # 向量索引器（Zhipu embedding-3）
├── integration/
│   └── minimax_integration.py  # MiniMax LLM推理集成
├── harness/                    # Harness约束系统
│   ├── guides/active_guides.json  # 活跃规则集
│   └── sensors/harness_sensors.py # 5类传感器
├── knowledge/                  # 知识仓库
│   └── embedding/             # 向量索引（1024维）
├── memory/                     # 记忆仓库（L1-L4分层）
├── experience/                 # 经验仓库（correction/failure/success）
├── skills/
│   └── registry.json          # Skills注册表
└── graph/                     # 图谱仓库
    └── edges/                 # 边存储
```

---

## 快速开始

### 环境要求

- Python 3.9+
- [Zhipu AI](https://open.bigmodel.cn/) API Key（用于embedding-3向量化）
- [MiniMax](https://www.minimax.io/) API Key（用于LLM推理）
- [飞书](https://www.feishu.cn/) App（用于消息推送，可选）

### 安装

```bash
# 克隆仓库
git clone <repo-url>
cd living-memory-framework

# 设置环境变量（必填）
export MINIMAX_API_KEY="your_minimax_api_key_here"
export MINIMAX_GROUP_ID="your_minimax_group_id_here"
export ZHIPU_API_KEY="your_zhipu_api_key_here"

# 可选：飞书集成
export FEISHU_APP_ID="your_feishu_app_id"
export FEISHU_APP_SECRET="your_feishu_app_secret"
```

### 基础使用

```python
from living_memory import LivingMemory

lm = LivingMemory()
lm.initialize()

# 感知输入
lm.perceive(source="user_input", content="用户说的话", tags=["创作"])

# 检索记忆
results = lm.retrieve("食梦阁怎么写开头")

# 感知纠正（触发Harness闭环）
lm.perceive_correction(
    user_feedback="不对，不是这种感觉",
    original_content="上一版内容",
    context={"task": "写开头"}
)

# 感知任务结果
lm.perceive_task_result(
    task="视频生成",
    result="成功生成",
    success=True
)
```

### 构建向量索引

```python
lm.build_vector_index(force=True)
```

---

## API文档

### LivingMemory 主入口

| 方法 | 说明 |
|------|------|
| `perceive()` | 感知入口，接收输入触发完整流程 |
| `perceive_correction()` | 感知用户纠正，触发Harness闭环 |
| `perceive_task_result()` | 感知任务执行结果 |
| `retrieve()` | 三路混合检索 |
| `retrieve_by_association()` | 通过关联关系（图遍历）检索 |
| `reflect()` | 触发反思 |
| `build_vector_index()` | 构建向量索引 |
| `get_stats()` | 获取框架统计 |

### 六大引擎

| 引擎 | 职责 |
|------|------|
| **Perceiver** | 接收所有输入，触发存储流程 |
| **Encoder** | 原始内容 → 结构化节点 |
| **Associator** | 为节点创建关联边（≥1条/节点） |
| **Retriever** | BM25 + Embedding + LLM 三路混合召回 |
| **Reflector** | 从记忆中提炼规律 |
| **Grower** | 将反思结果转化为系统更新 |

---

## 三路检索融合

```
用户查询
    │
    ├─── 第一路：BM25 关键词精确匹配
    │         权重：DEFAULT_ALPHA = 0.25
    │
    ├─── 第二路：Zhipu embedding-3 语义检索
    │         权重：DEFAULT_BETA = 0.35
    │
    └─── 第三路：MiniMax LLM 推理关联
              权重：DEFAULT_GAMMA = 0.40
                         │
                    加权融合排序
                         │
                         ▼
                   Top-K 结果
```

**权重动态调整**：
- 短查询/关键词 → 提高BM25权重
- 模糊概念 → 提高Embedding权重
- 有上下文 → 提高LLM权重

---

## Harness约束机制

```
┌──────────────────────────────────────┐
│         Guides（前馈护栏）            │
│  品牌禁区 + 内容禁区 + 视觉规范 + 调性 │
├──────────────────────────────────────┤
│         Sensors（反馈检测）           │
│  完读率 + 错别字 + 点击率 + 用户反馈  │
├──────────────────────────────────────┤
│           反馈闭环                   │
│  每次"不对"→记录+情境+隐性标准→存记忆│
└──────────────────────────────────────┘
```

**隐性知识挖掘四步**：
1. 关键事件：记录用户说"不对"的具体场景
2. 对比逼近：通过A vs B对比，让用户选出哪个对
3. 反事实：如果当时选另一个会怎样
4. Laddering：从具体选择往上抽象出判断标准

---

## 版本与更新

- **v1.0** (2026-04-20) — 初始版本，六大引擎落地
- **v2.0** (规划中) — MemPalace版本链 + Ebbinghaus衰减 + LLM Wiki Lint工具

---

## 许可证

MIT License

---

## 致谢

灵感来源：
- [MemPalace](https://github.com/sergeyche/ memory-palace) — 空间化记忆结构
- Harness Engineering — AI约束系统设计
- Karpathy LLM Wiki — 三层知识架构
- 动态混合检索 — BM25 + 向量 + LLM融合
