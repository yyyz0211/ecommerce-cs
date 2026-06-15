"""RAG 调试路由。"""

from fastapi import APIRouter, Depends

from app.models.user import User
from app.schemas.rag import RAGDebugRequest
from app.services.auth_service import get_current_user
from app.rag.service import debug_faq_knowledge

router = APIRouter(prefix="/api/rag", tags=["RAG 调试"])


@router.post("/debug")
async def debug_rag(
    req: RAGDebugRequest,
    current_user: User = Depends(get_current_user),
):
    """执行一次 RAG 调试检索，返回完整阶段 trace。"""
    return await debug_faq_knowledge(
        req.query,
        category=req.category,
        top_k=req.top_k,
        dense_top_k=req.dense_top_k,
        preview_chars=req.preview_chars,
    )
