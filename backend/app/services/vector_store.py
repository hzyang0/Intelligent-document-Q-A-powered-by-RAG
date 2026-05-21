"""向量存储 v2：metadata 加 page_number 字段"""
import logging
from typing import List, Dict, Any
from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from app.core.config import settings
from app.services.document_parser import extract_page_number

logger = logging.getLogger(__name__)


@lru_cache
def get_embedding_model() -> SentenceTransformer:
    logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL}")
    return SentenceTransformer(
        settings.EMBEDDING_MODEL,
        device=settings.EMBEDDING_DEVICE,
    )


class VectorStore:
    def __init__(self):
        self.client = chromadb.PersistentClient(
            path=settings.CHROMA_PERSIST_DIR,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = self.client.get_or_create_collection(
            name=settings.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        self.embedder = get_embedding_model()

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        embeddings = self.embedder.encode(
            texts,
            batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return embeddings.tolist()

    def add_chunks(
        self,
        chunks: List[str],
        doc_id: str,
        doc_name: str,
    ) -> int:
        if not chunks:
            return 0

        embeddings = self.embed_texts(chunks)
        ids = [f"{doc_id}_chunk_{i}" for i in range(len(chunks))]

        metadatas = []
        for i, chunk in enumerate(chunks):
            page_num = extract_page_number(chunk)
            meta = {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "chunk_index": i,
            }
            if page_num is not None:
                meta["page_number"] = page_num
            metadatas.append(meta)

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
        query_embedding = self.embed_texts([query])[0]

        where = None
        if doc_ids:
            where = {"doc_id": {"$in": doc_ids}}

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
        )

        hits = []
        if results["ids"] and results["ids"][0]:
            for i in range(len(results["ids"][0])):
                hits.append({
                    "id": results["ids"][0][i],
                    "text": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "score": 1 - results["distances"][0][i],
                })
        return hits

    def delete_document(self, doc_id: str) -> None:
        self.collection.delete(where={"doc_id": doc_id})
        logger.info(f"Deleted all chunks for doc {doc_id}")

    def list_documents(self) -> List[Dict[str, Any]]:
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
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store
