"""Rerank 重排（可选）。

用 bge-reranker 对向量检索回来的候选做精排，提升最终上下文质量。
未配置时跳过，返回原始结果。
"""
from __future__ import annotations

from typing import List

from ..config import settings
from ..core.logger import log

_reranker = None


def _ensure_reranker():
    global _reranker
    if _reranker is not None:
        return _reranker
    try:
        from sentence_transformers import CrossEncoder  # type: ignore
        _reranker = CrossEncoder(settings.rerank_model)
        log.info("Reranker 加载成功：{}", settings.rerank_model)
    except Exception as e:
        log.warning("Reranker 加载失败，将跳过重排：{}", e)
        _reranker = False  # 哨兵值表示不可用
    return _reranker


def rerank(query: str, candidates: List[dict], top_n: int | None = None) -> List[dict]:
    """输入候选列表，返回重排后的前 top_n 条。"""
    if not settings.rerank_enabled or not candidates:
        return candidates
    model = _ensure_reranker()
    if not model:  # 加载失败
        return candidates

    top_n = top_n or settings.rerank_top_n
    pairs = [[query, c["text"]] for c in candidates]
    scores = model.predict(pairs)
    for i, c in enumerate(candidates):
        c["rerank_score"] = float(scores[i])
    candidates.sort(key=lambda x: x["rerank_score"], reverse=True)
    return candidates[:top_n]
