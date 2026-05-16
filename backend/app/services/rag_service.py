"""RAG 编排 v3：接入 Multi-Query 异步检索"""
import json
import logging
from typing import AsyncGenerator, List, Dict, Any

from app.services.retriever import get_retriever
from app.services.llm import get_llm
from app.core.config import settings

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """你是一个严谨的文档问答助手。请遵循以下规则回答用户问题：

1. **严格基于提供的上下文回答**，不要编造信息
2. 在引用上下文的地方，用 [1]、[2] 等标注来源编号
3. 如果上下文中没有相关信息，明确告诉用户"根据提供的文档，无法回答这个问题"
4. 回答要简洁、结构化（适当使用列表、分段）
5. 用中文回答，除非用户用其他语言提问
6. 对于宽泛问题（如"这篇论文讲什么"），先给出整体概述再列要点
"""


class RAGService:
    def __init__(self):
        self.retriever = get_retriever()
        self.llm = get_llm()

    async def chat_stream(
        self,
        query: str,
        history: List[Dict[str, str]] | None = None,
        doc_ids: List[str] | None = None,
    ) -> AsyncGenerator[str, None]:
        # 1. 异步检索（启用 Multi-Query）
        hits = await self.retriever.retrieve_async(
            query=query,
            top_k=settings.TOP_K_FINAL,
            doc_ids=doc_ids,
            use_multi_query=True,
        )

        # 2. 引用源：返回原始向量分数作为相关度
        sources = [
            {
                "index": i + 1,
                "doc_name": hit["metadata"]["doc_name"],
                "chunk_index": hit["metadata"]["chunk_index"],
                "text": hit["text"][:200] + ("..." if len(hit["text"]) > 200 else ""),
                "score": hit.get("score", 0),  # 原始向量相关度（0-1）
                "rrf_score": hit.get("rrf_score", 0),  # 仅供调试
            }
            for i, hit in enumerate(hits)
        ]
        yield json.dumps({"type": "sources", "data": sources}, ensure_ascii=False) + "\n"

        # 3. 构造 Prompt + 流式生成
        context = self._build_context(hits)
        messages = self._build_messages(query, context, history)

        async for delta in self.llm.stream_chat(messages, temperature=0.3):
            yield json.dumps({"type": "delta", "data": delta}, ensure_ascii=False) + "\n"

        yield json.dumps({"type": "done"}, ensure_ascii=False) + "\n"

    def _build_context(self, hits: List[Dict[str, Any]]) -> str:
        if not hits:
            return "（未检索到相关内容）"

        parts = []
        for i, hit in enumerate(hits):
            doc_name = hit["metadata"]["doc_name"]
            text = hit["text"]
            parts.append(f"[{i + 1}] 来源：{doc_name}\n{text}")
        return "\n\n---\n\n".join(parts)

    def _build_messages(
        self,
        query: str,
        context: str,
        history: List[Dict[str, str]] | None,
    ) -> List[Dict[str, str]]:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]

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
