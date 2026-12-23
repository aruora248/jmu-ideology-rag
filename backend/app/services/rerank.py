"""Rerank 重排（走硅基流动 API）。

原实现用 sentence_transformers.CrossEncoder 本地加载模型，但 Windows
AppControl 会拦截 sklearn 自带的 _vector_sentinel.pyd，导致导入直接失败。
这里改为调用硅基流动的 /rerank 接口，复用项目已有的 API Key 与 base_url，
既绕开本地 DLL 限制，也不用下载 2GB 模型。

API 不可用时会优雅降级为不重排，不影响问答主流程。
"""
from __future__ import annotations

import json
import urllib.request
from typing import List

from ..config import settings
from ..core.logger import log

_rerank_available: bool | None = None


def _call_rerank_api(query: str, texts: List[str], top_n: int | None = None) -> List[float] | None:
    """调用 OpenAI 兼容的 /rerank 接口，返回每个 document 的相关度分数。

    注意：接口只返回 top_n 条结果，未返回的文档拿不到分数。
    因此这里默认请求 len(texts) 条（即全部候选），保证 scores 与候选一一对应、
    排序是真实的全量排序。最终保留几条由 rerank() 决定。
    """
    key = settings.llm_api_key or settings.embedding_api_key
    if not key:
        return None
    base = (settings.llm_base_url or "https://api.siliconflow.cn/v1").rstrip("/")
    want = top_n or len(texts)
    payload = {
        "model": settings.rerank_model,
        "query": query,
        "documents": texts,
        "top_n": min(want, len(texts)),
    }
    req = urllib.request.Request(
        base + "/rerank",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        log.warning("Rerank API 调用失败，将跳过重排：{}", e)
        return None

    # 接口只返回 top_n 条结果，其余按 0 分补齐，保证下标对齐
    scores = [0.0] * len(texts)
    for item in data.get("results", []):
        idx = item.get("index")
        if isinstance(idx, int) and 0 <= idx < len(scores):
            scores[idx] = float(item.get("relevance_score", 0.0))
    return scores


def rerank(query: str, candidates: List[dict], top_n: int | None = None) -> List[dict]:
    """输入候选列表，返回重排后的前 top_n 条。"""
    global _rerank_available
    if not settings.rerank_enabled or not candidates:
        return candidates
    if _rerank_available is False:  # 本进程已确认不可用，不再重试
        return candidates

    top_n = top_n or settings.rerank_top_n
    texts = [c["text"] for c in candidates]
    # 请求全量分数，避免"只返回 top_n 条、其余补 0"把候选排序截断
    scores = _call_rerank_api(query, texts)
    if scores is None:
        _rerank_available = False
        return candidates

    _rerank_available = True
    for i, c in enumerate(candidates):
        c["rerank_score"] = scores[i]
    ranked = sorted(candidates, key=lambda x: x["rerank_score"], reverse=True)
    log.info("Rerank API 完成，候选 {} 条 → 保留 {} 条（最高分 {:.3f}）",
             len(candidates), min(top_n, len(ranked)), ranked[0]["rerank_score"])
    return ranked[:top_n]
