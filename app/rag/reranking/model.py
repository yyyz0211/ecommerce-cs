"""模型重排器：把召回候选交给 rerank 模型做语义排序。"""

from __future__ import annotations

from typing import Any, Optional, Protocol

import httpx

from app.config import settings
from app.rag.schemas import RetrievalCandidate


class RerankClient(Protocol):
    """模型重排客户端协议，便于测试和后续替换供应商。"""

    def rerank(self, query: str, documents: list[str]) -> list[tuple[int, float]]:
        """返回 (原始文档下标, 相关性分数)。"""


class DashScopeRerankClient:
    """DashScope 文本重排 API 客户端。

    当前只封装评测需要的最小能力：query + documents -> index/score。
    """

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        endpoint: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        http_client: Optional[Any] = None,
    ):
        self.api_key = api_key or settings.RERANK_API_KEY
        self.endpoint = endpoint or settings.RERANK_ENDPOINT
        self.model = model or settings.RERANK_MODEL
        self.timeout_seconds = timeout_seconds or settings.RERANK_TIMEOUT_SECONDS
        self.http_client = http_client or httpx.Client()

    def rerank(self, query: str, documents: list[str]) -> list[tuple[int, float]]:
        if not documents:
            return []
        if not self.api_key:
            raise RuntimeError("未配置 RERANK_API_KEY，无法调用模型 rerank。")

        response = self.http_client.post(
            self.endpoint,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "input": {"query": query, "documents": documents},
                "parameters": {"return_documents": False},
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        results = payload.get("output", {}).get("results", [])
        return [
            (int(item["index"]), float(item["relevance_score"]))
            for item in results
            if "index" in item and "relevance_score" in item
        ]


def text_for_model_rerank(candidate: RetrievalCandidate) -> str:
    """组织给 rerank 模型看的文档文本。

    模型重排关注 query 和候选整体是否匹配，因此把分类、标题、关键词和正文都给它。
    这里不加入分数，避免模型被检索阶段的分数污染。
    """
    parts = [
        f"分类：{candidate.category}",
        f"问题：{candidate.question}",
    ]
    if candidate.section_title:
        parts.append(f"段落：{candidate.section_title}")
    if candidate.keywords:
        parts.append(f"关键词：{'、'.join(candidate.keywords)}")
    parts.append(f"内容：{candidate.text}")
    return "\n".join(parts)


def rerank_candidates_with_model(
    query: str,
    candidates: list[RetrievalCandidate],
    *,
    client: Optional[RerankClient] = None,
) -> list[RetrievalCandidate]:
    """使用模型重排候选，并把模型分数写入 final_score。

    候选池必须由 Dense/BM25 先召回；模型 rerank 只负责排序，不能补召回。
    """
    if not candidates:
        return []

    rerank_client = client or DashScopeRerankClient()
    documents = [text_for_model_rerank(candidate) for candidate in candidates]
    scores = rerank_client.rerank(query, documents)
    score_by_index = {index: score for index, score in scores}

    ranked: list[RetrievalCandidate] = []
    for index, candidate in enumerate(candidates):
        score = score_by_index.get(index, 0.0)
        ranked.append(
            candidate.model_copy(
                update={
                    "final_score": round(score, 6),
                    "rerank_reasons": [f"model_rerank:{score:.6f}"],
                }
            )
        )

    return sorted(
        ranked,
        key=lambda item: (
            item.final_score or 0.0,
            item.dense_score or 0.0,
            item.sparse_score or 0.0,
        ),
        reverse=True,
    )
