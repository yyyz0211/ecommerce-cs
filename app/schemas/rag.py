"""RAG 调试接口的数据结构。"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class RAGDebugRequest(BaseModel):
    """RAG 调试请求。"""

    query: str = Field(..., min_length=1)
    category: Optional[str] = None
    top_k: int = Field(default=3, ge=1, le=10)
    dense_top_k: int = Field(default=20, ge=1, le=50)
    preview_chars: int = Field(default=180, ge=40, le=500)
