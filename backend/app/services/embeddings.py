"""Embedding 封装：OpenAI 兼容接口（硅基流动/通义/DeepSeek 都支持）。

延迟初始化，避免无网络/无 Key 时 import 崩溃。
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from openai import AsyncOpenAI, OpenAI

from ..config import settings
from ..core.logger import log


class EmbeddingService:
    def __init__(self):
        self._client: OpenAI | None = None
        self._async_client: AsyncOpenAI | None = None

    def _resolve_api_key(self) -> str:
        """Embedding Key 缺省时回退到 LLM Key（硅基流动一个 Key 通吃）。"""
        key = (settings.embedding_api_key or "").strip()
        if not key:
            key = (settings.llm_api_key or "").strip()
        return key

    def _ensure(self):
        if self._client is None:
            key = self._resolve_api_key()
            if not key:
                raise RuntimeError("EMBEDDING_API_KEY 与 LLM_API_KEY 均未配置")
            self._client = OpenAI(
                api_key=key,
                base_url=settings.embedding_base_url,
            )
        return self._client

    def ensure_async(self):
        if self._async_client is None:
            key = self._resolve_api_key()
            if not key:
                raise RuntimeError("EMBEDDING_API_KEY 与 LLM_API_KEY 均未配置")
            self._async_client = AsyncOpenAI(
                api_key=key,
                base_url=settings.embedding_base_url,
            )
        return self._async_client

    # ---------- 同步 ----------
    def embed(self, text: str | List[str]) -> List[float] | List[List[float]]:
        client = self._ensure()
        resp = client.embeddings.create(input=text, model=settings.embedding_model)
        if isinstance(text, str):
            return resp.data[0].embedding
        return [d.embedding for d in resp.data]

    # ---------- 异步 ----------
    async def aembed(self, text: str | List[str]) -> List[float] | List[List[float]]:
        client = self.ensure_async()
        resp = await client.embeddings.create(input=text, model=settings.embedding_model)
        if isinstance(text, str):
            return resp.data[0].embedding
        return [d.embedding for d in resp.data]


@lru_cache(maxsize=1)
def get_embedding() -> EmbeddingService:
    log.info("EmbeddingService 就绪，model={}", settings.embedding_model)
    return EmbeddingService()
