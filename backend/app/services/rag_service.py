"""RAG 服务 v5：sources 返回 doc_id + page_number 给前端"""
import json
import logging
from typing import AsyncGenerator, List, Dict, Any

from sqlmodel import Session as DBSession, select

from app.services.retriever import get_retriever
from app.services.llm import get_llm
from app.services.router import get_router
from app.models.chat import Document, get_engine
from app.core.config import settings

logger = logging.getLogger(__name__)


SYSTEM_PROMPT_DETAIL = """你是一个严谨的文档问答助手。请遵循以下规则回答用户问题：

1. 严格基于提供的上下文回答，不要编造信息
2. 在引用上下文的地方，用 [1]、[2] 等标注来源编号
3. 如果上下文中没有相关信息，明确告诉用户"根据提供的文档，无法回答这个问题"
4. 回答要简洁、结构化
5. 用中文回答，除非用户用其他语言提问
"""

SYSTEM_PROMPT_SUMMARY = """你是一个文档问答助手。用户问的是宏观/总结类问题，请基于下面的文档摘要和大纲回答。

回答要求：
1. 简洁清晰、有条理
2. 适当引用文档名（不要带 [1][2] 编号，这种宏观问题不需要细粒度引用）
3. 用中文回答
4. 不要编造摘要中没有的信息
"""

CHITCHAT_RESPONSE = (
    "我是文档问答助手，专门帮你分析上传的文档。"
    "请提一个与文档相关的问题吧，比如「这份文档讲了什么」或者具体的细节问题。"
)


class RAGService:
    def __init__(self):
        self.retriever = get_retriever()
        self.llm = get_llm()
        self.router = get_router()

    async def chat_stream(
        self,
        query: str,
        history: List[Dict[str, str]] | None = None,
        doc_ids: List[str] | None = None,
    ) -> AsyncGenerator[str, None]:
        route_type = await self.router.route(query)
        yield json.dumps({"type": "route", "data": route_type}, ensure_ascii=False) + "\n"

        if route_type == "chitchat":
            yield json.dumps({"type": "sources", "data": []}, ensure_ascii=False) + "\n"
            for ch in CHITCHAT_RESPONSE:
                yield json.dumps({"type": "delta", "data": ch}, ensure_ascii=False) + "\n"
            yield json.dumps({"type": "done"}, ensure_ascii=False) + "\n"
            return

        if route_type == "summary":
            async for line in self._answer_with_summary(query, history, doc_ids):
                yield line
            return

        async for line in self._answer_with_rag(query, history, doc_ids):
            yield line

    async def _answer_with_summary(self, query, history, doc_ids):
        with DBSession(get_engine()) as db:
            stmt = select(Document)
            if doc_ids:
                stmt = stmt.where(Document.doc_id.in_(doc_ids))
            stmt = stmt.where(Document.summary_status == "done")
            docs = db.exec(stmt).all()

        if not docs:
            logger.info("No summary available, fallback to RAG")
            async for line in self._answer_with_rag(query, history, doc_ids):
                yield line
            return

        sources = [
            {
                "index": i + 1,
                "doc_id": d.doc_id,
                "doc_name": d.doc_name,
                "chunk_index": -1,
                "page_number": None,
                "text": (d.summary[:200] + "...") if d.summary and len(d.summary) > 200 else (d.summary or ""),
                "score": 1.0,
                "is_summary": True,
            }
            for i, d in enumerate(docs)
        ]
        yield json.dumps({"type": "sources", "data": sources}, ensure_ascii=False) + "\n"

        context_parts = []
        for d in docs:
            part = f"=== 文档：{d.doc_name} ===\n"
            part += f"【摘要】\n{d.summary or '(无摘要)'}\n"
            if d.outline:
                part += f"\n【章节大纲】\n{d.outline}\n"
            if d.keywords:
                part += f"\n【关键词】{', '.join(d.keywords)}\n"
            context_parts.append(part)

        context = "\n\n".join(context_parts)

        messages = [{"role": "system", "content": SYSTEM_PROMPT_SUMMARY}]
        if history:
            messages.extend(history[-4:])
        user_msg = f"""<documents>
{context}
</documents>

<question>
{query}
</question>

请基于以上文档摘要回答用户问题。"""
        messages.append({"role": "user", "content": user_msg})

        async for delta in self.llm.stream_chat(messages, temperature=0.3):
            yield json.dumps({"type": "delta", "data": delta}, ensure_ascii=False) + "\n"
        yield json.dumps({"type": "done"}, ensure_ascii=False) + "\n"

    async def _answer_with_rag(self, query, history, doc_ids):
        hits = await self.retriever.retrieve_async(
            query=query,
            top_k=settings.TOP_K_FINAL,
            doc_ids=doc_ids,
            use_multi_query=True,
        )

        sources = [
            {
                "index": i + 1,
                "doc_id": hit["metadata"].get("doc_id"),
                "doc_name": hit["metadata"]["doc_name"],
                "chunk_index": hit["metadata"]["chunk_index"],
                "page_number": hit["metadata"].get("page_number"),
                "text": hit["text"][:200] + ("..." if len(hit["text"]) > 200 else ""),
                "score": hit.get("score", 0),
                "is_summary": False,
            }
            for i, hit in enumerate(hits)
        ]
        yield json.dumps({"type": "sources", "data": sources}, ensure_ascii=False) + "\n"

        context = self._build_context(hits)
        messages = self._build_messages(query, context, history)

        async for delta in self.llm.stream_chat(messages, temperature=0.3):
            yield json.dumps({"type": "delta", "data": delta}, ensure_ascii=False) + "\n"
        yield json.dumps({"type": "done"}, ensure_ascii=False) + "\n"

    def _build_context(self, hits):
        if not hits:
            return "（未检索到相关内容）"
        parts = []
        for i, hit in enumerate(hits):
            doc_name = hit["metadata"]["doc_name"]
            text = hit["text"]
            parts.append(f"[{i + 1}] 来源：{doc_name}\n{text}")
        return "\n\n---\n\n".join(parts)

    def _build_messages(self, query, context, history):
        messages = [{"role": "system", "content": SYSTEM_PROMPT_DETAIL}]
        if history:
            messages.extend(history[-6:])
        user_message = f"""<context>
{context}
</context>

<question>
{query}
</question>

请基于上述 context 回答 question，记得用 [1][2] 这样的格式标注引用。"""
        messages.append({"role": "user", "content": user_message})
        return messages


_rag_service: RAGService | None = None


def get_rag_service() -> RAGService:
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService()
    return _rag_service
