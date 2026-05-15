"""向量化服务：Embedding 模型 + ChromaDB 操作"""
import logging
from typing import List, Dict, Any
from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from app.core.config import settings

logger = logging.getLogger(__name__)


@lru_cache
def get_embedding_model() -> SentenceTransformer:
    """加载 Embedding 模型（单例，避免重复加载占内存）"""
    logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL}")
    model = SentenceTransformer(
        settings.EMBEDDING_MODEL,
        device=settings.EMBEDDING_DEVICE,
    )
    return model


class VectorStore:
    """ChromaDB 向量库封装"""

    def __init__(self):
        self.client = chromadb.PersistentClient(
            path=settings.CHROMA_PERSIST_DIR,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = self.client.get_or_create_collection(
            name=settings.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},  # 余弦相似度
        )
        self.embedder = get_embedding_model()

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """批量向量化"""
        embeddings = self.embedder.encode(
            texts,
            batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,  # L2 归一化，提升余弦相似度计算速度
        )
        return embeddings.tolist()

    def add_chunks(
        self,
        chunks: List[str],
        doc_id: str,
        doc_name: str,
    ) -> int:
        """添加文档分片到向量库"""
        if not chunks:
            return 0

        embeddings = self.embed_texts(chunks)
        ids = [f"{doc_id}_chunk_{i}" for i in range(len(chunks))]
        metadatas = [
            {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "chunk_index": i,
            }
            for i in range(len(chunks))
        ]

        self.collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=chunks,
            metadatas=metadatas,
        )
        logger.info(f"Added {len(chunks)} chunks for doc {doc_name}")
        return len(chunks)

    def search(
        self,
        query: str,
        top_k: int = 10,
        doc_ids: List[str] | None = None,
    ) -> List[Dict[str, Any]]:
        """向量检索"""
        query_embedding = self.embed_texts([query])[0]

        # 支持按文档 ID 过滤（用户可指定在哪些文档中检索）
        where = None
        if doc_ids:
            where = {"doc_id": {"$in": doc_ids}}

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
        )

        # 重整结果格式
        hits = []
        if results["ids"] and results["ids"][0]:
            for i in range(len(results["ids"][0])):
                hits.append({
                    "id": results["ids"][0][i],
                    "text": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "score": 1 - results["distances"][0][i],  # cosine distance → similarity
                })
        return hits

    def delete_document(self, doc_id: str) -> None:
        """删除某文档的所有分片"""
        self.collection.delete(where={"doc_id": doc_id})
        logger.info(f"Deleted all chunks for doc {doc_id}")

    def list_documents(self) -> List[Dict[str, Any]]:
        """列出所有已索引文档"""
        all_data = self.collection.get()
        docs = {}
        for meta in all_data["metadatas"]:
            doc_id = meta["doc_id"]
            if doc_id not in docs:
                docs[doc_id] = {
                    "doc_id": doc_id,
                    "doc_name": meta["doc_name"],
                    "chunk_count": 0,
                }
            docs[doc_id]["chunk_count"] += 1
        return list(docs.values())


_vector_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """全局单例"""
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store
