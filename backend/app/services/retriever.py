"""混合检索 v2：向量 + BM25 + Multi-Query 查询改写

新增能力：
- Multi-Query：让 LLM 把宽泛问题改写成多个具体的查询，分别检索后融合
  - 解决"这论文讲什么"这种宽泛问题召回参考文献的问题
  - 解决跨语言问题（中文问题查英文文档）
- 改写功能可通过参数开关，避免简单查询的额外开销
"""
import logging
import asyncio
from typing import List, Dict, Any
import jieba
from rank_bm25 import BM25Okapi

from app.services.vector_store import get_vector_store
from app.services.llm import get_llm
from app.core.config import settings

logger = logging.getLogger(__name__)


# Multi-Query 改写 Prompt
QUERY_REWRITE_PROMPT = """你是一个搜索查询改写专家。用户提出了一个问题，请把它改写成 3 个不同角度、更具体的搜索查询，用于在文档中检索相关内容。

要求：
1. 三个查询要覆盖不同角度（背景、方法、结论等）
2. 如果原问题是中文但文档可能是英文，给出 1 个英文查询
3. 提取关键专有名词、技术术语
4. 每个查询独立成行，不要编号，不要其他说明

用户问题：{query}

改写后的 3 个查询："""


class HybridRetriever:
    """混合检索器：向量 + BM25 + Multi-Query + RRF 融合"""

    def __init__(self):
        self.vector_store = get_vector_store()
        self.llm = None  # 懒加载，避免循环依赖

    def _get_llm(self):
        if self.llm is None:
            self.llm = get_llm()
        return self.llm

    async def retrieve_async(
        self,
        query: str,
        top_k: int = 5,
        doc_ids: List[str] | None = None,
        use_multi_query: bool = True,
    ) -> List[Dict[str, Any]]:
        """异步主入口：支持 Multi-Query"""
        queries = [query]

        if use_multi_query:
            try:
                rewrites = await self._rewrite_query(query)
                queries.extend(rewrites)
                logger.info(f"Multi-Query 改写: {queries}")
            except Exception as e:
                logger.warning(f"Multi-Query 改写失败，降级到单查询: {e}")

        # 对每个 query 都做混合检索，然后用 RRF 融合所有结果
        all_results_lists = []
        for q in queries:
            results = self._single_retrieve(q, doc_ids)
            all_results_lists.append(results)

        # 多路 RRF 融合
        fused = self._multi_rrf_fusion(all_results_lists, k=60)
        return fused[:top_k]

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        doc_ids: List[str] | None = None,
    ) -> List[Dict[str, Any]]:
        """同步接口：不启用 Multi-Query，保持向后兼容"""
        results = self._single_retrieve(query, doc_ids)
        return results[:top_k]

    def _single_retrieve(
        self,
        query: str,
        doc_ids: List[str] | None = None,
    ) -> List[Dict[str, Any]]:
        """单个 query 的混合检索（向量 + BM25 + RRF）"""
        # 向量召回
        vector_hits = self.vector_store.search(
            query=query,
            top_k=settings.TOP_K_VECTOR,
            doc_ids=doc_ids,
        )

        if not vector_hits:
            return []

        # BM25 重排
        bm25_hits = self._bm25_rerank(query, vector_hits)

        # RRF 融合两路
        return self._rrf_fusion(vector_hits, bm25_hits, k=60)

    async def _rewrite_query(self, query: str) -> List[str]:
        """用 LLM 改写查询"""
        llm = self._get_llm()
        messages = [{"role": "user", "content": QUERY_REWRITE_PROMPT.format(query=query)}]

        # 收集 LLM 流式输出
        full_response = ""
        async for chunk in llm.stream_chat(messages, temperature=0.5):
            full_response += chunk

        # 按行解析
        rewrites = [
            line.strip().lstrip("-*0123456789. ")
            for line in full_response.strip().split("\n")
            if line.strip() and len(line.strip()) > 2
        ]
        return rewrites[:3]  # 最多取 3 个

    def _tokenize(self, text: str) -> List[str]:
        return list(jieba.cut_for_search(text.lower()))

    def _bm25_rerank(
        self,
        query: str,
        candidates: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        if not candidates:
            return []

        corpus = [self._tokenize(c["text"]) for c in candidates]
        bm25 = BM25Okapi(corpus)
        query_tokens = self._tokenize(query)
        scores = bm25.get_scores(query_tokens)

        for i, hit in enumerate(candidates):
            hit["bm25_score"] = float(scores[i])

        return sorted(candidates, key=lambda x: x["bm25_score"], reverse=True)

    def _rrf_fusion(
        self,
        list1: List[Dict[str, Any]],
        list2: List[Dict[str, Any]],
        k: int = 60,
    ) -> List[Dict[str, Any]]:
        """RRF 融合两路结果"""
        rrf_scores: Dict[str, float] = {}
        items_by_id: Dict[str, Dict[str, Any]] = {}

        for rank, item in enumerate(list1):
            doc_id = item["id"]
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0) + 1 / (k + rank + 1)
            items_by_id[doc_id] = item

        for rank, item in enumerate(list2):
            doc_id = item["id"]
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0) + 1 / (k + rank + 1)
            items_by_id[doc_id] = item

        sorted_ids = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)
        result = []
        for doc_id in sorted_ids:
            item = items_by_id[doc_id]
            item["rrf_score"] = rrf_scores[doc_id]
            result.append(item)
        return result

    def _multi_rrf_fusion(
        self,
        result_lists: List[List[Dict[str, Any]]],
        k: int = 60,
    ) -> List[Dict[str, Any]]:
        """多路 RRF 融合：用于 Multi-Query 场景"""
        rrf_scores: Dict[str, float] = {}
        items_by_id: Dict[str, Dict[str, Any]] = {}

        for results in result_lists:
            for rank, item in enumerate(results):
                doc_id = item["id"]
                rrf_scores[doc_id] = rrf_scores.get(doc_id, 0) + 1 / (k + rank + 1)
                items_by_id[doc_id] = item

        sorted_ids = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)
        result = []
        for doc_id in sorted_ids:
            item = items_by_id[doc_id]
            item["rrf_score"] = rrf_scores[doc_id]
            result.append(item)
        return result


_retriever: HybridRetriever | None = None


def get_retriever() -> HybridRetriever:
    global _retriever
    if _retriever is None:
        _retriever = HybridRetriever()
    return _retriever
