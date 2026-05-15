"""混合检索：向量检索 + BM25 关键词检索，用 RRF 算法融合结果

为什么要混合检索？
- 向量检索擅长语义匹配，但对专有名词、产品型号、数字等不敏感
- BM25 擅长关键词精确匹配，但理解不了同义改写
- 两者互补，工业界 RAG 系统标配
"""
import logging
from typing import List, Dict, Any
import jieba
from rank_bm25 import BM25Okapi

from app.services.vector_store import get_vector_store
from app.core.config import settings

logger = logging.getLogger(__name__)


class HybridRetriever:
    """混合检索器：向量 + BM25 + RRF 融合"""

    def __init__(self):
        self.vector_store = get_vector_store()

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        doc_ids: List[str] | None = None,
    ) -> List[Dict[str, Any]]:
        """主入口：混合检索"""
        # Step 1: 向量召回
        vector_hits = self.vector_store.search(
            query=query,
            top_k=settings.TOP_K_VECTOR,
            doc_ids=doc_ids,
        )

        # Step 2: BM25 召回（从向量结果池中再做一次关键词排序）
        # 工程上 BM25 应该建独立索引，但对小规模 demo 此方案足够
        bm25_hits = self._bm25_rerank(query, vector_hits)

        # Step 3: RRF（Reciprocal Rank Fusion）融合两路结果
        fused = self._rrf_fusion(vector_hits, bm25_hits, k=60)

        return fused[:top_k]

    def _tokenize(self, text: str) -> List[str]:
        """分词：中英文混合，用 jieba 处理"""
        return list(jieba.cut_for_search(text.lower()))

    def _bm25_rerank(
        self,
        query: str,
        candidates: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """对候选集做 BM25 重排"""
        if not candidates:
            return []

        corpus = [self._tokenize(c["text"]) for c in candidates]
        bm25 = BM25Okapi(corpus)
        query_tokens = self._tokenize(query)
        scores = bm25.get_scores(query_tokens)

        # 把 BM25 分数附上，并按分数排序
        for i, hit in enumerate(candidates):
            hit["bm25_score"] = float(scores[i])

        return sorted(candidates, key=lambda x: x["bm25_score"], reverse=True)

    def _rrf_fusion(
        self,
        list1: List[Dict[str, Any]],
        list2: List[Dict[str, Any]],
        k: int = 60,
    ) -> List[Dict[str, Any]]:
        """RRF 融合：score = sum(1 / (k + rank_i))

        k=60 是论文推荐值，控制头部结果的权重衰减速度
        """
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

        # 按 RRF 分数排序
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
