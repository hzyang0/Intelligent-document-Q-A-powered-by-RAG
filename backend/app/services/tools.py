"""Agent 工具系统 v3

修复：get_document_summary 在摘要未就绪时，明确指示 Agent 改用 search_documents，
避免 LLM 顺着"正在生成中"编出"请稍等"的废话。
"""
import json
import logging
from typing import Dict, Any, List, Optional
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


class Tool(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def description(self) -> str: ...

    @property
    @abstractmethod
    def parameters(self) -> Dict[str, Any]: ...

    @abstractmethod
    async def execute(self, **kwargs) -> str: ...

    def to_openai_schema(self) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class SearchDocumentsTool(Tool):
    @property
    def name(self) -> str:
        return "search_documents"

    @property
    def description(self) -> str:
        return (
            "在已上传的文档库中搜索具体内容片段。"
            "适用于回答细节问题，也可用于宏观问题（当摘要不可用时）。"
            "返回最相关的文档片段。"
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "doc_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "限定文档（doc_id 列表）",
                },
                "top_k": {"type": "integer", "description": "默认 5", "default": 5},
            },
            "required": ["query"],
        }

    async def execute(self, query: str, doc_ids: Optional[List[str]] = None, top_k: int = 5, **kwargs) -> str:
        result = await self.execute_detailed(query=query, doc_ids=doc_ids, top_k=top_k)
        return result["text"]

    async def execute_detailed(
        self,
        query: str,
        doc_ids: Optional[List[str]] = None,
        top_k: int = 5,
        **kwargs,
    ) -> Dict[str, Any]:
        from app.services.retriever import get_retriever

        retriever = get_retriever()
        hits = await retriever.retrieve_async(
            query=query,
            top_k=top_k,
            doc_ids=doc_ids,
            use_multi_query=False,
        )

        if not hits:
            return {"text": "未检索到相关内容", "hits": []}

        results = []
        for i, hit in enumerate(hits):
            score = hit.get("score", 0)
            doc_name = hit["metadata"]["doc_name"]
            page_num = hit["metadata"].get("page_number")
            page_info = f" 第{page_num}页" if page_num else ""
            text = hit["text"]
            results.append(
                f"[结果 {i + 1}] 来源：{doc_name}{page_info} (相关度 {score:.2f})\n{text}"
            )

        return {"text": "\n\n---\n\n".join(results), "hits": hits}


class GetDocumentSummaryTool(Tool):
    @property
    def name(self) -> str:
        return "get_document_summary"

    @property
    def description(self) -> str:
        return (
            "获取已上传文档的整体摘要、关键词和章节大纲。"
            "适用于宏观问题，如：'这份文档讲了什么'、'核心贡献是'、'总结一下'。"
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "doc_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "doc_id 列表，不提供则返回所有文档",
                },
            },
            "required": [],
        }

    async def execute(self, doc_ids: Optional[List[str]] = None, **kwargs) -> str:
        from sqlmodel import Session as DBSession, select
        from app.models.chat import Document, get_engine

        with DBSession(get_engine()) as db:
            stmt = select(Document)
            if doc_ids:
                stmt = stmt.where(Document.doc_id.in_(doc_ids))
            docs = db.exec(stmt).all()

        if not docs:
            return "未找到指定文档。请改用 search_documents 工具直接检索原文回答。"

        results = []
        any_ready = False
        for d in docs:
            part = f"=== 文档：{d.doc_name} ===\n"
            if d.summary_status == "done" and d.summary:
                any_ready = True
                part += f"摘要：{d.summary}\n"
                if d.keywords:
                    part += f"关键词：{', '.join(d.keywords)}\n"
                if d.outline:
                    part += f"大纲：\n{d.outline}\n"
            else:
                # ⭐ 摘要未就绪：明确指示 Agent 改用检索，不要编"稍等"
                part += (
                    "【摘要尚未就绪】请不要回复用户'稍等'或'正在生成'，"
                    "而是立即改用 search_documents 工具检索这份文档的原文内容来回答用户问题。\n"
                )
            results.append(part)

        footer = ""
        if not any_ready:
            footer = (
                "\n\n⚠️ 重要指示：以上文档摘要都还没生成好。"
                "你必须立即调用 search_documents 工具，用用户问题作为 query 去检索原文，"
                "然后基于检索到的真实内容回答。绝对不要回复'稍等'、'正在生成'这类话术。"
            )

        return "\n".join(results) + footer


class ListDocumentsTool(Tool):
    @property
    def name(self) -> str:
        return "list_documents"

    @property
    def description(self) -> str:
        return "列出当前已上传的所有文档，包括 doc_id、文档名和分片数。"

    @property
    def parameters(self) -> Dict[str, Any]:
        return {"type": "object", "properties": {}}

    async def execute(self, **kwargs) -> str:
        from sqlmodel import Session as DBSession, select
        from app.models.chat import Document, get_engine

        with DBSession(get_engine()) as db:
            docs = db.exec(select(Document)).all()

        if not docs:
            return "当前没有已上传的文档"

        lines = [f"共 {len(docs)} 份文档："]
        for d in docs:
            emoji = {"done": "✓", "generating": "⏳", "pending": "⏸", "failed": "✗"}.get(d.summary_status, "?")
            lines.append(f"- [{emoji}] doc_id={d.doc_id} | 名称={d.doc_name} | {d.chunk_count} 分片")
        return "\n".join(lines)


class CompareDocumentsTool(Tool):
    @property
    def name(self) -> str:
        return "compare_documents"

    @property
    def description(self) -> str:
        return "对比两份或多份文档在某个维度上的异同。"

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "doc_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "至少 2 个 doc_id",
                    "minItems": 2,
                },
                "aspect": {"type": "string", "description": "对比角度"},
            },
            "required": ["doc_ids", "aspect"],
        }

    async def execute(self, doc_ids: List[str], aspect: str, **kwargs) -> str:
        summary_tool = GetDocumentSummaryTool()
        search_tool = SearchDocumentsTool()
        summaries = await summary_tool.execute(doc_ids=doc_ids)
        details = await search_tool.execute(query=aspect, doc_ids=doc_ids, top_k=3)
        return f"=== 摘要对比 ===\n{summaries}\n\n=== 关于「{aspect}」 ===\n{details}"


class ExtractKeywordsTool(Tool):
    @property
    def name(self) -> str:
        return "extract_keywords"

    @property
    def description(self) -> str:
        return "获取指定文档的关键词列表。"

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {"doc_id": {"type": "string", "description": "文档 ID"}},
            "required": ["doc_id"],
        }

    async def execute(self, doc_id: str, **kwargs) -> str:
        from sqlmodel import Session as DBSession
        from app.models.chat import Document, get_engine

        with DBSession(get_engine()) as db:
            doc = db.get(Document, doc_id)

        if not doc:
            return f"未找到文档 {doc_id}"
        if not doc.keywords:
            return f"文档「{doc.doc_name}」暂无关键词，请改用 search_documents 检索原文。"
        return f"文档「{doc.doc_name}」的关键词：{', '.join(doc.keywords)}"


class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, Tool] = {}

    def register(self, tool: Tool):
        self._tools[tool.name] = tool
        logger.info(f"已注册工具: {tool.name}")

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def list_all(self) -> List[Tool]:
        return list(self._tools.values())

    def get_schemas(self) -> List[Dict[str, Any]]:
        return [t.to_openai_schema() for t in self._tools.values()]


_registry: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
        _registry.register(SearchDocumentsTool())
        _registry.register(GetDocumentSummaryTool())
        _registry.register(ListDocumentsTool())
        _registry.register(CompareDocumentsTool())
        _registry.register(ExtractKeywordsTool())
    return _registry
