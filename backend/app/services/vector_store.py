"""纯 numpy 向量存储（替代 chromadb，无二进制依赖）。

- 持久化到磁盘上的 .npz 文件（numpy 原生格式，比 chromadb 稳）
- 写入 → upsert 模式（按 chunk_id 去重）
- 向量检索 → 纯 numpy cosine similarity
- 关键词检索 → jieba 分词兜底
- 彻底不依赖 chromadb / grpc / opentelemetry，免疫 Windows AppControl 拦截
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional

import numpy as np

from ..config import settings
from ..core.logger import log
from .document_loader import DocChunk
from .embeddings import get_embedding


class NumpyVectorStore:
    """基于 numpy + .npz 的极简向量存储。"""

    def __init__(self):
        persist_dir = Path(settings.chroma_persist_dir)
        persist_dir.mkdir(parents=True, exist_ok=True)
        self._store_path = persist_dir / f"{settings.collection_name}.npz"
        self._vectors: Optional[np.ndarray] = None       # (N, D)
        self._ids: list[str] = []
        self._texts: list[str] = []
        self._metadatas: list[dict] = []
        self._loaded = False

    # ---------- 持久化 ----------
    def _load(self):
        if self._loaded:
            return
        if self._store_path.exists():
            try:
                d = np.load(self._store_path, allow_pickle=True)
                self._vectors = d["vectors"].astype(np.float32)
                self._ids = list(d["ids"])
                self._texts = list(d["texts"])
                self._metadatas = [dict(m) for m in d["metadatas"]]
                self._loaded = True
                log.info("向量库加载完成，{} 条", len(self._ids))
            except Exception as e:
                log.warning("旧 .npz 损坏，重建: {}", e)
                self._reset()
        else:
            self._reset()
        if self._vectors is None:
            self._vectors = np.zeros((0, settings.embedding_dim), dtype=np.float32)

    def _reset(self):
        self._vectors = np.zeros((0, settings.embedding_dim), dtype=np.float32)
        self._ids = []
        self._texts = []
        self._metadatas = []
        self._loaded = True

    def _save(self):
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            self._store_path,
            vectors=self._vectors.astype(np.float32),
            ids=np.array(self._ids, dtype=object),
            texts=np.array(self._texts, dtype=object),
            metadatas=np.array(self._metadatas, dtype=object),
        )

    # ---------- 写入 ----------
    def upsert_chunks(self, chunks: List[DocChunk], batch_size: int = 32):
        """分批 embedding + upsert，避免免费层（512MB）OOM。

        原来一次性把全部 chunk（~1100 个）embedding 进内存，峰值 ~400MB+ 容易崩。
        改成每批 32 个，峰值 ~10MB，且每批用完即释放。
        """
        if not chunks:
            return
        self._load()
        emb = get_embedding()

        ids_all: list[str] = []
        metadatas_all: list[dict] = []
        texts_all: list[str] = []
        vectors_all: list[np.ndarray] = []

        for start in range(0, len(chunks), batch_size):
            batch = chunks[start:start + batch_size]
            texts = [c.content for c in batch]
            vectors = np.array(emb.embed(texts), dtype=np.float32)

            for i, c in enumerate(batch):
                ids_all.append(f"{c.doc_name}::{c.chapter_no}::{start + i}")
                metadatas_all.append({
                    "doc_name": c.doc_name,
                    "chapter_path": c.chapter_path,
                    "chapter_no": c.chapter_no,
                })
                texts_all.append(c.content)
            vectors_all.append(vectors)

            log.info("upsert 批次 {}/{} ({}/{} chunks)",
                     start // batch_size + 1,
                     (len(chunks) + batch_size - 1) // batch_size,
                     min(start + batch_size, len(chunks)), len(chunks))

        # 合并所有批次的向量
        vectors = np.vstack(vectors_all) if vectors_all else np.zeros((0, settings.embedding_dim), dtype=np.float32)

        # 先删除冲突的旧 id
        existing_ids = set(self._ids)
        new_idx_to_remove = [i for i, cid in enumerate(ids_all) if cid in existing_ids]
        # 同时也移除 _vectors 中对应的旧项
        old_remove_positions = [self._ids.index(ids_all[i]) for i in new_idx_to_remove]
        if old_remove_positions:
            mask = np.ones(len(self._ids), dtype=bool)
            mask[old_remove_positions] = False
            self._vectors = self._vectors[mask]
            self._ids = [self._ids[i] for i, m in enumerate(mask) if m]
            self._texts = [self._texts[i] for i, m in enumerate(mask) if m]
            self._metadatas = [self._metadatas[i] for i, m in enumerate(mask) if m]
            log.info("upsert: 替换 {} 个旧 chunk", len(old_remove_positions))

        # 过滤掉被替换的项
        keep_mask = np.ones(len(ids_all), dtype=bool)
        for i in new_idx_to_remove:
            keep_mask[i] = False
        vectors = vectors[keep_mask]
        ids_all = [ids_all[i] for i in range(len(ids_all)) if keep_mask[i]]
        texts_all = [texts_all[i] for i in range(len(texts_all)) if keep_mask[i]]
        metadatas_all = [metadatas_all[i] for i in range(len(metadatas_all)) if keep_mask[i]]

        self._vectors = np.vstack([self._vectors, vectors])
        self._ids.extend(ids_all)
        self._texts.extend(texts_all)
        self._metadatas.extend(metadatas_all)
        self._save()
        log.info("写入/更新 {} 个 chunk 到 numpy 向量库 (总计 {})", len(ids_all), len(self._ids))

    def clear(self):
        self._reset()
        if self._store_path.exists():
            self._store_path.unlink()
        log.info("向量库已清空")

    def count(self) -> int:
        self._load()
        return len(self._ids)

    # ---------- 向量检索 ----------
    def vector_search(self, query: str, top_k: int | None = None) -> List[dict]:
        """余弦相似度检索。"""
        self._load()
        if len(self._ids) == 0:
            log.warning("向量库为空，请先重建索引")
            return []
        emb = get_embedding()
        q_vec = np.array(emb.embed(query), dtype=np.float32).reshape(1, -1)
        top_k = min(top_k or settings.vector_top_k, len(self._ids))

        # cosine = dot(a,b) / (|a|*|b|)。向量已存可正则化版本。
        # 这里直接算：dot / (|q| * |v|)
        q_norm = np.linalg.norm(q_vec, axis=1, keepdims=True) + 1e-8
        v_norms = np.linalg.norm(self._vectors, axis=1, keepdims=True) + 1e-8
        dots = self._vectors @ q_vec.T  # (N, 1)
        cosines = (dots / (v_norms * q_norm)).ravel()  # (N,)

        # 取 top_k 最高的
        top_idx = np.argsort(cosines)[::-1][:top_k]
        out = []
        for i in top_idx:
            out.append({
                "text": self._texts[i],
                "metadata": self._metadatas[i],
                "score": float(cosines[i]),
            })
        log.debug("向量检索 query='{}' → {} 条 (最高 {:.3f})",
                  query, len(out), out[0]["score"] if out else 0)
        return out

    # ---------- 关键词检索（兜底） ----------
    def keyword_search(self, query: str, top_k: int | None = None) -> List[dict]:
        self._load()
        if len(self._ids) == 0:
            return []
        top_k = top_k or settings.keyword_top_k
        try:
            import jieba  # type: ignore
            tokens = [t.strip() for t in jieba.cut(query) if t.strip()]
        except Exception:
            tokens = list(query)
        scored = []
        for i, doc_text in enumerate(self._texts):
            hit = sum(1 for t in tokens if t and t in doc_text)
            if hit:
                scored.append({
                    "text": doc_text,
                    "metadata": self._metadatas[i],
                    "score": hit / max(len(tokens), 1),
                })
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]


# ---------- 兼容旧 import：VectorStore = NumpyVectorStore ----------
class VectorStore(NumpyVectorStore):
    pass


_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
