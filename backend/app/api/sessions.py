"""会话管理 API v3：兼容 sources 的新旧格式

新格式：sources_json = {"sources": [...], "tool_trace": [...]}
旧格式：sources_json = [...]  (直接是 list)
"""
import logging
from typing import List, Optional, Any, Union
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session as DBSession, select
from pydantic import BaseModel

from app.models.chat import ChatSession, ChatMessage, get_db_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["sessions"])


class SessionBrief(BaseModel):
    id: int
    title: str
    doc_ids: List[str]
    created_at: datetime
    updated_at: datetime
    message_count: int


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    # 改成 Any，兼容 list（旧）和 dict（新）两种格式
    sources: Any = None
    created_at: datetime


class SessionDetail(BaseModel):
    id: int
    title: str
    doc_ids: List[str]
    created_at: datetime
    updated_at: datetime
    messages: List[MessageOut]


class CreateSessionRequest(BaseModel):
    title: Optional[str] = None
    doc_ids: Optional[List[str]] = None


class UpdateSessionRequest(BaseModel):
    title: Optional[str] = None
    doc_ids: Optional[List[str]] = None


@router.get("/", response_model=List[SessionBrief])
async def list_sessions(db: DBSession = Depends(get_db_session)):
    sessions = db.exec(
        select(ChatSession).order_by(ChatSession.updated_at.desc())
    ).all()

    result = []
    for s in sessions:
        count = len(db.exec(
            select(ChatMessage).where(ChatMessage.session_id == s.id)
        ).all())
        result.append(SessionBrief(
            id=s.id,
            title=s.title,
            doc_ids=s.doc_ids,
            created_at=s.created_at,
            updated_at=s.updated_at,
            message_count=count,
        ))
    return result


@router.post("/", response_model=SessionBrief)
async def create_session(
    req: CreateSessionRequest,
    db: DBSession = Depends(get_db_session),
):
    session = ChatSession(title=req.title or "新会话")
    if req.doc_ids:
        session.doc_ids = req.doc_ids
    db.add(session)
    db.commit()
    db.refresh(session)
    return SessionBrief(
        id=session.id,
        title=session.title,
        doc_ids=session.doc_ids,
        created_at=session.created_at,
        updated_at=session.updated_at,
        message_count=0,
    )


@router.get("/{session_id}", response_model=SessionDetail)
async def get_session(
    session_id: int,
    db: DBSession = Depends(get_db_session),
):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    messages = db.exec(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    ).all()

    return SessionDetail(
        id=session.id,
        title=session.title,
        doc_ids=session.doc_ids,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=[
            MessageOut(
                id=m.id,
                role=m.role,
                content=m.content,
                sources=m.sources,  # 不再约束类型，原样透传
                created_at=m.created_at,
            )
            for m in messages
        ],
    )


@router.patch("/{session_id}", response_model=SessionBrief)
async def update_session(
    session_id: int,
    req: UpdateSessionRequest,
    db: DBSession = Depends(get_db_session),
):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    if req.title is not None:
        session.title = req.title[:100]
    if req.doc_ids is not None:
        session.doc_ids = req.doc_ids

    session.updated_at = datetime.now()
    db.add(session)
    db.commit()
    db.refresh(session)

    count = len(db.exec(
        select(ChatMessage).where(ChatMessage.session_id == session_id)
    ).all())

    return SessionBrief(
        id=session.id,
        title=session.title,
        doc_ids=session.doc_ids,
        created_at=session.created_at,
        updated_at=session.updated_at,
        message_count=count,
    )


@router.delete("/{session_id}")
async def delete_session(
    session_id: int,
    db: DBSession = Depends(get_db_session),
):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    messages = db.exec(
        select(ChatMessage).where(ChatMessage.session_id == session_id)
    ).all()
    for m in messages:
        db.delete(m)

    db.delete(session)
    db.commit()
    return {"message": "Session deleted"}
