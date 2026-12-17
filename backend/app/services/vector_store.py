"""Chroma 向量库封装。

- 延迟初始化 + 延迟导入（首次调用时才 import chromadb）
  避免 Chroma 顶层导入强制拉入 grpc 导致 Windows DLL 加载失败
- 持久化到磁盘
- 向量检索 + 关键词检索双路兜底
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, List

from ..config import settings
from ..core.logger import log
from .document_loader import DocChunk
from .embeddings import get_embedding


class VectorStore:
    def __init__(self):
        self._client: Any = None  # chromadb.PersistentClient
        self._collection = None
        self._chromadb = None
        self._ChromaSettings = None

    def _lazy_import(self):
        """延迟导入 chromadb，避免 import time 触发 grpc DLL 加载。"""
        if self._chromadb is not None:
            return
        import chromadb as _chromadb
        from chromadb.config import Settings as _CS
        self._chromadb = _chromadb
        self._ChromaSettings = _CS

    def _ensure(self):
        if self._client is None:
            self._lazy_import()
            persist_dir = Path(settings.chroma_persist_dir)
            persist_dir.mkdir(parents=True, exist_ok=True)
            self._client = self._chromadb.PersistentClient(
                path=str(persist_dir),
                settings=self._ChromaSettings(anonymized_telemetry=False),
            )
            self._collection = self._client.get_or_create_collection(
                name=settings.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            log.info("Chroma 向量库就绪，collection={}, count={}",
                     settings.collection_name, self._collection.count())
        return self._collection

    # ---------- 写入 ----------
    def upsert_chunks(self, chunks: List[DocChunk]):
        if not chunks:
            return
        coll = self._ensure()
        emb = get_embedding()
        texts = [c.content for c in chunks]
        vectors = emb.embed(texts)  # type: ignore
        ids = [f"{c.doc_name}::{c.chapter_no}::{i}" for i, c in enumerate(chunks)]
        metadatas = [{
            "doc_name": c.doc_name,
            "chapter_path": c.chapter_path,
            "chapter_no": c.chapter_no,
        } for c in chunks]
        coll.upsert(ids=ids, documents=texts, embeddings=vectors, metadatas=metadatas)
        log.info("写入/更新 {} 个 chunk 到 Chroma", len(chunks))

    def clear(self):
        if self._client is None:
            self._ensure()
        coll = self._collection
        if coll and coll.count() > 0:
            coll.delete(ids=coll.get()["ids"])
        log.info("向量库已清空")

    def count(self) -> int:
        coll = self._ensure()
        return coll.count()

    # ---------- 检索 ----------
    def vector_search(self, query: str, top_k: int | None = None) -> List[dict]:
        """向量相似度检索，返回 [{'text', 'metadata', 'score'}, ...]"""
        coll = self._ensure()
        emb = get_embedding()
        q_vec = emb.embed(query)
        top_k = top_k or settings.vector_top_k
        res = coll.query(query_embeddings=[q_vec], n_results=top_k,
                         include=["documents", "metadatas", "distances"])
        out = []
        for i in range(len(res["ids"][0])):
            # Chroma cosine distance → 相似度 = 1 - distance
            dist = res["distances"][0][i]
            out.append({
                "text": res["documents"][0][i],
                "metadata": res["metadatas"][0][i],
                "score": 1 - dist,
            })
        log.debug("向量检索 query='{}' → {} 条", query, len(out))
        return out

    def keyword_search(self, query: str, top_k: int | None = None) -> List[dict]:
        """关键词模糊匹配（兜底用，断网时至少能工作）。"""
        coll = self._ensure()
        top_k = top_k or settings.keyword_top_k
        # 分词：简单拆字 + jieba（可选）
        try:
            import jieba  # type: ignore
            tokens = [t.strip() for t in jieba.cut(query) if t.strip()]
        except Exception:
            tokens = list(query)
        # Chroma 的 $contains 过滤：取所有候选再本地打分
        all_docs = coll.get(include=["documents", "metadatas"])
        scored = []
        for i, doc_text in enumerate(all_docs["documents"] or []):
            hit = sum(1 for t in tokens if t and t in doc_text)
            if hit:
                scored.append({
                    "text": doc_text,
                    "metadata": all_docs["metadatas"][i],
                    "score": hit / max(len(tokens), 1),  # 归一化
                })
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]


_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
