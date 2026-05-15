"""聊天 API：流式问答"""
import logging
from typing import List, Dict

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.rag_service import get_rag_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    query: str
    history: List[ChatMessage] = []
    doc_ids: List[str] | None = None  # 限定在哪些文档中检索


@router.post("/stream")
async def chat_stream(request: ChatRequest):
    """流式聊天接口

    返回 NDJSON 流，每行一个 JSON 对象：
    - {"type": "sources", "data": [...]} 引用源
    - {"type": "delta", "data": "..."}    答案增量
    - {"type": "done"}                    结束
    """
    rag_service = get_rag_service()
    history = [{"role": m.role, "content": m.content} for m in request.history]

    return StreamingResponse(
        rag_service.chat_stream(
            query=request.query,
            history=history,
            doc_ids=request.doc_ids,
        ),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # nginx 不要缓冲
        },
    )
