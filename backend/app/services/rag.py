"""RAG 编排核心。

流程：
  用户问题
    → 向量检索 topK
    → 关键词检索兜底 topK（合并去重）
    → Rerank 重排 topN
    → 相似度阈值过滤（低于阈值直接拒答，不调 LLM）
    → 组装带引用的 Prompt
    → LLM 生成
    → 从答案中提取章节号引用 → 强制附带出处列表

防幻觉策略：
  1. 阈值过低 → 拒答
  2. Prompt 明确要求"不知道就说不知道"
  3. 答案末尾必须附带来源章节
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

from ..config import settings
from ..core.logger import log
from .llm import LLMService
from .rerank import rerank
from .vector_store import VectorStore


# ---------- Prompt 模板 ----------
SYSTEM_PROMPT = """你是高校思政政策智能助手，回答学生关于奖学金、助学金、入党、就业、课程、校纪等政策问题。

必须遵守：
1. 严格依据【参考政策片段】回答，片段外的内容一律不得编造。
2. 如果片段不足以回答，请直接说"❓ 知识库暂无此问题对应政策，请咨询辅导员或学工处"，不要硬答。
3. 答案中每一处涉及政策条款的地方，必须用【第X章】或【第X章第Y节】格式标注章节号。
4. 答案末尾必须附上参考来源，格式：📖 参考来源：政策名称 · 第X章。
5. 使用口语化但正式的语气，适合大学生阅读。"""


USER_PROMPT_TMPL = """参考政策片段：
{context}

学生问题：{question}

请按要求作答。"""


# ---------- 引用提取正则 ----------
# 匹配中文数字章节号，如 【第一章】 【第三节】 （一） 一、
CHAPTER_NO_RE = re.compile(r"【(第[一二三四五六七八九十百千万\d]+[章章节部分篇节])】")


@dataclass
class RAGResult:
    answer: str
    sources: List[dict]          # [{doc_name, chapter_path, chapter_no}]
    chunks_used: int              # 实际喂给 LLM 的 chunk 数
    min_score: float              # 命中片段最低相似度（低于阈值则拒答）


class RAGService:
    def __init__(self, vector_store: VectorStore, llm: LLMService):
        self.vs = vector_store
        self.llm = llm

    # ---------- 检索编排 ----------
    def _retrieve(self, query: str) -> tuple[List[dict], float]:
        """向量 + 关键词双路检索 → Rerank → 阈值过滤。"""
        vec_hits = self.vs.vector_search(query, settings.vector_top_k)
        kw_hits = self.vs.keyword_search(query, settings.keyword_top_k)

        # 合并去重（用 text 做 key）
        seen, merged = set(), []
        for h in vec_hits + kw_hits:
            key = h["text"][:80]
            if key not in seen:
                seen.add(key)
                merged.append(h)

        if not merged:
            return [], 0.0

        # Rerank
        final = rerank(query, merged, settings.rerank_top_n)

        # 阈值过滤（最低相似度）
        scores = [h.get("score", 0) for h in final]
        min_score = min(scores) if scores else 0.0
        if min_score < settings.similarity_threshold:
            log.info("检索相似度过低 min_score={} < threshold={}，拒答",
                     min_score, settings.similarity_threshold)
            return final, min_score

        return final, min_score

    # ---------- 构建上下文 ----------
    @staticmethod
    def _build_context(hits: List[dict]) -> str:
        parts = []
        for i, h in enumerate(hits, 1):
            meta = h["metadata"] or {}
            parts.append(
                f"[{i}] {meta.get('doc_name', '未知文档')} · {meta.get('chapter_path', '')}\n"
                f"{h['text']}"
            )
        return "\n\n".join(parts)

    # ---------- 非流式 ----------
    def answer(self, question: str, profile: dict | None = None) -> RAGResult:
        hits, min_score = self._retrieve(question)
        if not hits or min_score < settings.similarity_threshold:
            return RAGResult(
                answer="❓ 知识库暂无此问题对应政策，请咨询辅导员或学工处。",
                sources=[],
                chunks_used=0,
                min_score=min_score,
            )

        context = self._build_context(hits)
        user_prompt = USER_PROMPT_TMPL.format(context=context, question=question)
        answer = self.llm.chat(SYSTEM_PROMPT, user_prompt)
        sources = self._extract_sources(answer, hits)
        return RAGResult(
            answer=answer,
            sources=sources,
            chunks_used=len(hits),
            min_score=min_score,
        )

    # ---------- 异步流式 ----------
    async def aanswer_stream(self, question: str, profile: dict | None = None):
        """异步流式生成，yield (text_chunk, final_flag, final_result)。"""
        hits, min_score = self._retrieve(question)
        if not hits or min_score < settings.similarity_threshold:
            final = RAGResult(
                answer="❓ 知识库暂无此问题对应政策，请咨询辅导员或学工处。",
                sources=[], chunks_used=0, min_score=min_score,
            )
            yield final.answer, True, final
            return

        context = self._build_context(hits)
        user_prompt = USER_PROMPT_TMPL.format(context=context, question=question)

        full_text = ""
        async for chunk in self.llm.achat_stream(SYSTEM_PROMPT, user_prompt):
            full_text += chunk
            yield chunk, False, None

        sources = self._extract_sources(full_text, hits)
        final = RAGResult(
            answer=full_text, sources=sources,
            chunks_used=len(hits), min_score=min_score,
        )
        yield "", True, final

    # ---------- 从答案中提取引用章节 ----------
    @staticmethod
    def _extract_sources(answer: str, hits: List[dict]) -> List[dict]:
        matched = CHAPTER_NO_RE.findall(answer)
        sources = []
        for h in hits:
            meta = h["metadata"] or {}
            ch = meta.get("chapter_no", "")
            if ch in matched or (not matched):  # 兜底：LLM 没标章节号则全部附带
                sources.append({
                    "doc_name": meta.get("doc_name", ""),
                    "chapter_path": meta.get("chapter_path", ""),
                    "chapter_no": ch,
                })
        # 去重
        seen, out = set(), []
        for s in sources:
            key = (s["doc_name"], s["chapter_no"])
            if key not in seen:
                seen.add(key)
                out.append(s)
        return out
