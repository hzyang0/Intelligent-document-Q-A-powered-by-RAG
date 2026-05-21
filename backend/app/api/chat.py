"""Chat API v5：保存 sources 和 tool_trace 到消息"""
import json
import logging
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session as DBSession, select
from pydantic import BaseModel

from app.services.agent import get_agent
from app.services.rag_service import get_rag_service
from app.models.chat import ChatSession, ChatMessage, get_db_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    query: str
    session_id: Optional[int] = None
    doc_ids: Optional[List[str]] = None


@router.post("/stream")
async def chat_stream(
    request: ChatRequest,
    db: DBSession = Depends(get_db_session),
):
    # 1. 确定会话
    if request.session_id is not None:
        session = db.get(ChatSession, request.session_id)
        if not session:
            raise HTTPException(404, "Session not found")
        if request.doc_ids is not None:
            session.doc_ids = request.doc_ids
    else:
        title = request.query.strip()[:30] or "新会话"
        session = ChatSession(title=title)
        if request.doc_ids:
            session.doc_ids = request.doc_ids
        db.add(session)
        db.commit()
        db.refresh(session)

    session_id = session.id

    # 2. 加载历史
    history_msgs = db.exec(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(10)
    ).all()
    history_msgs = list(reversed(history_msgs))
    history = [{"role": m.role, "content": m.content} for m in history_msgs]

    # 3. 保存用户消息
    user_msg = ChatMessage(
        session_id=session_id,
        role="user",
        content=request.query,
    )
    db.add(user_msg)
    session.updated_at = datetime.now()
    db.add(session)
    db.commit()

    effective_doc_ids = request.doc_ids if request.doc_ids is not None else session.doc_ids

    agent = get_agent()

    async def stream_with_save():
        yield json.dumps({"type": "session_id", "data": session_id}) + "\n"

        full_answer = ""
        tool_trace = []
        sources_data = []

        try:
            async for event in agent.run_stream(
                query=request.query,
                history=history,
                doc_ids=effective_doc_ids if effective_doc_ids else None,
            ):
                yield json.dumps(event, ensure_ascii=False) + "\n"

                if event["type"] == "delta":
                    full_answer += event["data"]
                elif event["type"] == "sources":
                    sources_data = event["data"]
                elif event["type"] == "tool_call":
                    tool_trace.append({
                        "type": "call",
                        "name": event["data"]["name"],
                        "args": event["data"]["args"],
                        "iteration": event["data"].get("iteration", 0),
                    })
                elif event["type"] == "tool_result":
                    result = event["data"]["result"]
                    tool_trace.append({
                        "type": "result",
                        "name": event["data"]["name"],
                        "result_preview": result[:500] + ("..." if len(result) > 500 else ""),
                    })
        except Exception as e:
            logger.exception(f"Agent stream error: {e}")
            yield json.dumps({"type": "error", "data": str(e)}, ensure_ascii=False) + "\n"

        # 保存 assistant 消息（含 sources 和 tool_trace）
        with DBSession(db.bind) as save_db:
            assistant_msg = ChatMessage(
                session_id=session_id,
                role="assistant",
                content=full_answer or "（无回答）",
            )
            assistant_msg.sources = {
                "sources": sources_data,
                "tool_trace": tool_trace,
            }
            save_db.add(assistant_msg)

            db_session = save_db.get(ChatSession, session_id)
            if db_session:
                db_session.updated_at = datetime.now()
                save_db.add(db_session)
            save_db.commit()

    return StreamingResponse(
        stream_with_save(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
