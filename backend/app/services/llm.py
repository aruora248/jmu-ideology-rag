"""大模型封装：支持同步/异步、流式/非流式。

统一走 OpenAI 兼容接口，国内大厂（硅基流动/阿里通义/DeepSeek/智谱）都有 OpenAI 兼容端点。
"""
from __future__ import annotations

import json
from typing import AsyncGenerator, Generator

from openai import AsyncOpenAI, OpenAI

from ..config import settings
from ..core.logger import log


class LLMService:
    def __init__(self):
        self._client: OpenAI | None = None
        self._async: AsyncOpenAI | None = None

    def _ensure(self):
        if self._client is None:
            if not settings.llm_api_key:
                raise RuntimeError("LLM_API_KEY 未配置")
            self._client = OpenAI(
                api_key=settings.llm_api_key,
                base_url=settings.llm_base_url,
                timeout=60,      # 单次请求最长 60 秒，避免无限等待
                max_retries=1,   # 失败最多重试一次
            )
        return self._client

    def _ensure_async(self):
        if self._async is None:
            if not settings.llm_api_key:
                raise RuntimeError("LLM_API_KEY 未配置")
            self._async = AsyncOpenAI(
                api_key=settings.llm_api_key,
                base_url=settings.llm_base_url,
                timeout=60,
                max_retries=1,
            )
        return self._async

    # ---------- 非流式 ----------
    def chat(self, system: str, user: str) -> str:
        client = self._ensure()
        resp = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.3,
        )
        return resp.choices[0].message.content or ""

    # ---------- 同步流式 ----------
    def chat_stream(self, system: str, user: str) -> Generator[str, None, None]:
        client = self._ensure()
        stream = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.3,
            stream=True,
        )
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    # ---------- 异步流式（给 SSE 用） ----------
    async def achat_stream(self, system: str, user: str) -> AsyncGenerator[str, None]:
        client = self._ensure_async()
        stream = await client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.3,
            stream=True,
        )
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
