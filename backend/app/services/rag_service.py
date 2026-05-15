"""RAG 编排：检索 → Prompt 构造 → LLM 生成 → 引用提取

关键设计：
- 引用标注（[1][2]）让用户能验证答案来源，是企业级 RAG 的必要特性
- Prompt 用 XML 结构化，模型对结构化输入理解更稳定
- 流式输出 + 末尾附引用，平衡用户体验和可信度
"""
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
"""


class RAGService:
    """RAG 主服务"""

    def __init__(self):
        self.retriever = get_retriever()
        self.llm = get_llm()

    async def chat_stream(
        self,
        query: str,
        history: List[Dict[str, str]] | None = None,
        doc_ids: List[str] | None = None,
    ) -> AsyncGenerator[str, None]:
        """流式问答：先输出引用元信息，再流式输出答案

        协议：每行一个 JSON（NDJSON 格式），方便前端解析
        - {"type": "sources", "data": [...]}  引用来源
        - {"type": "delta", "data": "..."}     答案增量
        - {"type": "done"}                     结束标记
        """
        # 1. 检索相关文档片段
        hits = self.retriever.retrieve(
            query=query,
            top_k=settings.TOP_K_FINAL,
            doc_ids=doc_ids,
        )

        # 2. 先把引用源发给前端（用户可以提前看到答案是基于哪些文档）
        sources = [
            {
                "index": i + 1,
                "doc_name": hit["metadata"]["doc_name"],
                "chunk_index": hit["metadata"]["chunk_index"],
                "text": hit["text"][:200] + ("..." if len(hit["text"]) > 200 else ""),
                "score": hit.get("rrf_score", hit.get("score", 0)),
            }
            for i, hit in enumerate(hits)
        ]
        yield json.dumps({"type": "sources", "data": sources}, ensure_ascii=False) + "\n"

        # 3. 构造 Prompt
        context = self._build_context(hits)
        messages = self._build_messages(query, context, history)

        # 4. 流式调用 LLM
        async for delta in self.llm.stream_chat(messages, temperature=0.3):
            yield json.dumps({"type": "delta", "data": delta}, ensure_ascii=False) + "\n"

        # 5. 结束标记
        yield json.dumps({"type": "done"}, ensure_ascii=False) + "\n"

    def _build_context(self, hits: List[Dict[str, Any]]) -> str:
        """把检索结果格式化成 LLM 易理解的上下文"""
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
        """构造完整对话消息列表"""
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]

        # 加入历史对话（控制窗口长度，只保留最近 N 轮）
        if history:
            messages.extend(history[-6:])  # 最近 3 轮

        # 当前用户问题 + 上下文（用 XML 标签分隔，模型对结构化输入更稳定）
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
