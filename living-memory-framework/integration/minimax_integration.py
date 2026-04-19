"""
MiniMax集成模块
用于LLM推理判断（检索器第三路调用）
"""

import json
import os
import urllib.request
import urllib.error
from typing import Optional, Dict, Any

MINIMAX_API = "https://api.minimax.chat/v1/text/chatcompletion_pro"  # MiniMax ChatCompletion API
DEFAULT_MODEL = "MiniMax-Text-01"


def call_llm(
    prompt: str,
    model: str = DEFAULT_MODEL,
    max_tokens: int = 2048,
    temperature: float = 0.3,
) -> str:
    """
    调用MiniMax LLM

    Args:
        prompt: 输入prompt
        model: 模型名称
        max_tokens: 最大token数
        temperature: 温度参数

    Returns:
        LLM响应文本
    """
    api_key = os.environ.get("MINIMAX_API_KEY"  # ⚠️ REQUIRED: Your MiniMax API Key, "")
    group_id = os.environ.get("MINIMAX_GROUP_ID"  # ⚠️ REQUIRED: Your MiniMax Group ID, "")

    if not api_key or not group_id:
        return '{"error": "API key not configured"}'

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    payload = {
        "model": model,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }

    url = f"{MINIMAX_API}?GroupId={group_id}"

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))

        choices = result.get("choices", [])
        if choices:
            return choices[0].get("message", {}).get("content", "")
        return ""

    except urllib.error.HTTPError as e:
        return f'{{"error": "HTTP {e.code}", "message": "{e.reason}"}}'
    except Exception as e:
        return f'{{"error": "{str(e)}"}}'


def call_llm_json(
    prompt: str,
    model: str = DEFAULT_MODEL,
    max_tokens: int = 2048,
) -> Optional[Dict[str, Any]]:
    """调用LLM并尝试解析JSON响应"""
    response = call_llm(prompt, model, max_tokens)
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        return None
