"""数据模型 v6：Document 表加 mindmap 字段

注意：新增字段后，已存在的数据库表会自动添加列吗？
SQLModel.metadata.create_all() 不会修改已有表！
所以我们需要在 get_engine() 里做一次 ALTER TABLE 兼容
"""
from datetime import datetime
from typing import Optional, List
import json
import logging

from sqlmodel import SQLModel, Field, create_engine, Session as DBSession
from sqlalchemy import Column, Text, text

logger = logging.getLogger(__name__)


class ChatSession(SQLModel, table=True):
    __tablename__ = "chat_sessions"

    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(default="新会话", max_length=100)
    doc_ids_json: str = Field(default="[]", sa_column=Column(Text))
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    @property
    def doc_ids(self) -> List[str]:
        try:
            return json.loads(self.doc_ids_json)
        except Exception:
            return []

    @doc_ids.setter
    def doc_ids(self, value: List[str]):
        self.doc_ids_json = json.dumps(value or [])


class ChatMessage(SQLModel, table=True):
    __tablename__ = "chat_messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="chat_sessions.id", index=True)
    role: str
    content: str = Field(sa_column=Column(Text))
    sources_json: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=datetime.now)

    @property
    def sources(self):
        if not self.sources_json:
            return []
        try:
            return json.loads(self.sources_json)
        except Exception:
            return []

    @sources.setter
    def sources(self, value):
        self.sources_json = json.dumps(value, ensure_ascii=False) if value else None


class Document(SQLModel, table=True):
    __tablename__ = "documents"

    doc_id: str = Field(primary_key=True)
    doc_name: str
    chunk_count: int = 0

    summary: Optional[str] = Field(default=None, sa_column=Column(Text))
    keywords_json: Optional[str] = Field(default=None, sa_column=Column(Text))
    outline: Optional[str] = Field(default=None, sa_column=Column(Text))

    # ⭐ 新增：思维导图（Mermaid 语法字符串）
    mindmap: Optional[str] = Field(default=None, sa_column=Column(Text))

    summary_status: str = Field(default="pending", max_length=20)
    summary_error: Optional[str] = Field(default=None, sa_column=Column(Text))

    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    @property
    def keywords(self) -> List[str]:
        if not self.keywords_json:
            return []
        try:
            return json.loads(self.keywords_json)
        except Exception:
            return []

    @keywords.setter
    def keywords(self, value: List[str]):
        self.keywords_json = json.dumps(value or [], ensure_ascii=False)


_engine = None


def _ensure_columns(engine):
    """确保新增字段在已有表里存在（兼容老数据库）

    SQLModel 的 create_all 只建新表不改老表，所以我们手动 ALTER TABLE
    """
    with engine.connect() as conn:
        # 检查 documents 表的列
        try:
            result = conn.execute(text("PRAGMA table_info(documents)"))
            existing_cols = {row[1] for row in result}

            # 缺少哪些列就 ALTER 加上
            new_cols = {
                "mindmap": "TEXT",
            }
            for col_name, col_type in new_cols.items():
                if col_name not in existing_cols:
                    logger.info(f"Adding column {col_name} to documents table")
                    conn.execute(text(f"ALTER TABLE documents ADD COLUMN {col_name} {col_type}"))
                    conn.commit()
        except Exception as e:
            logger.warning(f"_ensure_columns failed (probably table not exist yet): {e}")


def get_engine():
    global _engine
    if _engine is None:
        import os
        os.makedirs("./data", exist_ok=True)
        db_url = "sqlite:///./data/chat.db"
        _engine = create_engine(
            db_url,
            echo=False,
            connect_args={"check_same_thread": False},
        )
        SQLModel.metadata.create_all(_engine)
        # 兼容老数据库：ALTER 加字段
        _ensure_columns(_engine)
    return _engine


def get_db_session():
    with DBSession(get_engine()) as session:
        yield session
