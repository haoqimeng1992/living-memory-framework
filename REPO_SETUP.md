# 环境配置指南

> ⚠️ **重要**：本框架需要以下API凭证才能完整运行。请按照以下步骤配置。

---

## 必填凭证

### 1. MiniMax API（LLM推理）

**获取地址**：https://www.minimax.io/

```bash
export MINIMAX_API_KEY="your_minimax_api_key_here"
export MINIMAX_GROUP_ID="your_minimax_group_id_here"
```

> 📍 MiniMax集成模块位于 `integration/minimax_integration.py`
> - 用于第三路LLM推理判断
> - 模型：`MiniMax-Text-01`（默认）

---

### 2. Zhipu AI（向量模型）

**获取地址**：https://open.bigmodel.cn/

```bash
export ZHIPU_API_KEY="your_zhipu_api_key_here"
```

> 📍 Zhipu向量索引位于 `engine/vector_indexer.py`
> - 模型：`embedding-3`（1024维）
> - API：`https://open.bigmodel.cn/api/paas/v4/embeddings`
> - Rerank模型（可选）：`rerank-2`

---

## 可选凭证

### 3. 飞书（消息推送）

**获取地址**：https://www.feishu.cn/

```bash
export FEISHU_APP_ID="your_feishu_app_id_here"
export FEISHU_APP_SECRET="your_feishu_app_secret_here"
```

> 📍 飞书模块位于 `productivity/feishu-integration/`（需额外实现）
> - 用于消息推送通知
> - 不是框架核心功能

---

## 凭证安全规范

| 规范 | 说明 |
|------|------|
| 🔒 绝不提交到Git | `.env` 和 `*.key` 已加入 `.gitignore` |
| 🔒 绝不传给第三方 | 凭证只存储在本地，不上传任何服务器 |
| 🔒 绝不写在代码里 | 所有凭证通过 `os.environ.get()` 读取 |
| ✅ 本地备份 | 凭证存储在 `~/.hermes/config/` 等本地目录 |
| ✅ 定期轮换 | 建议定期更换API Key |

---

## 验证配置

```python
import os

# 验证必填凭证
required = ["MINIMAX_API_KEY", "MINIMAX_GROUP_ID", "ZHIPU_API_KEY"]
missing = [k for k in required if not os.environ.get(k)]

if missing:
    print(f"❌ Missing: {', '.join(missing)}")
else:
    print("✅ All required credentials configured!")
```
