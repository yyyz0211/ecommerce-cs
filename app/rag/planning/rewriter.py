"""基于 LLM 的 query 改写。

目标不是生成答案，而是把口语化用户问题改写成更适合 FAQ 检索和 rerank 的
检索表达。LLM 调用失败时返回 None，由 planner 自动回退到规则分析结果。
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from openai import AsyncOpenAI

from app.config import settings
from app.rag.schemas import QueryAnalysis

logger = logging.getLogger("agent")

ALLOWED_CATEGORIES = {"售后政策", "物流配送", "支付发票", "账户管理"}


async def rewrite_query_with_llm(analysis: QueryAnalysis) -> Optional[dict]:
    """调用 LLM 改写 query，失败时返回 None。"""
    if not settings.RAG_QUERY_REWRITE_ENABLED:
        return None
    if not settings.RAG_QUERY_REWRITE_API_KEY:
        return None

    try:
        content = await _call_rewrite_llm(analysis)
        return parse_rewrite_payload(content)
    except Exception as exc:  # pragma: no cover - 外部 LLM 失败不应中断 RAG
        logger.warning("LLM query 改写失败，回退到规则 query: %s", exc)
        return None


def parse_rewrite_payload(content: str) -> Optional[dict]:
    """解析 LLM 返回的 JSON，并过滤掉不稳定字段。"""
    data = _load_json_object(content)
    if not isinstance(data, dict):
        return None

    rewrite_query = _clean_text(data.get("rewrite_query"))
    if not rewrite_query:
        return None

    category = _clean_text(data.get("category"))
    if category not in ALLOWED_CATEGORIES:
        category = None

    keywords = []
    raw_keywords = data.get("keywords")
    if isinstance(raw_keywords, list):
        for item in raw_keywords:
            keyword = _clean_text(item)
            if keyword and keyword not in keywords:
                keywords.append(keyword)

    result = {"rewrite_query": rewrite_query, "keywords": keywords}
    if category:
        result["category"] = category
    return result


async def _call_rewrite_llm(analysis: QueryAnalysis) -> str:
    """向兼容 OpenAI 协议的模型发送 query 改写请求。"""
    client = AsyncOpenAI(
        api_key=settings.RAG_QUERY_REWRITE_API_KEY,
        base_url=settings.RAG_QUERY_REWRITE_BASE_URL,
    )
    response = await client.chat.completions.create(
        model=settings.RAG_QUERY_REWRITE_MODEL,
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": (
                    "你是电商客服 FAQ 检索 query 改写器。"
                    "只输出 JSON，不要输出 Markdown。"
                    "你的任务是把用户口语化问题改写成适合检索的中文短句，"
                    "并补全隐含意图，例如“不要了”可表达拒收、退货或申请售后。"
                    "不要编造订单号、政策结论或答案。"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "raw_query": analysis.raw_query,
                        "normalized_query": analysis.normalized_query,
                        "rule_category": analysis.category,
                        "rule_keywords": analysis.keywords,
                        "output_schema": {
                            "rewrite_query": "适合检索的中文问题，最长 80 字",
                            "category": "售后政策/物流配送/支付发票/账户管理/空字符串",
                            "keywords": ["3 到 8 个关键词"],
                        },
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        timeout=settings.RAG_QUERY_REWRITE_TIMEOUT_SECONDS,
    )
    return response.choices[0].message.content or ""


def _load_json_object(content: str) -> Any:
    """兼容模型误包裹代码块或前后多输出文本的情况。"""
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _clean_text(value: Any) -> Optional[str]:
    """把 LLM 字段清洗成单行短文本。"""
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None
