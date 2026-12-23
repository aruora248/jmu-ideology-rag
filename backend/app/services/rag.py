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
1. 严格依据【参考政策片段】回答，片段外的内容一律不得编造，也不要把其他政策文件的条款混入答案。
2. 如果片段不足以回答，请直接说"❓ 知识库暂无此问题对应政策，请咨询辅导员或学工处"，不要硬答。
3. 章节号只能照抄【参考政策片段】中真实出现的章号或条号（如【第五章】【第十二条】），
   禁止编造片段中不存在的"节"或"条"；片段没有节号时只写章号，用中文数字。
4. 答案末尾必须附上参考来源，格式：📖 参考来源：政策名称 · 章节路径，
   其中"章节路径"必须逐字照抄所依据片段的章节路径，不得改写为其他章节或编造条号。
5. 使用口语化但正式的语气，适合大学生阅读。"""


USER_PROMPT_TMPL = """参考政策片段：
{context}
{profile_line}{history_line}
学生问题：{question}

请按要求作答。"""


# ---------- 引用提取与章号归一化 ----------
# 答案中的章节号可能是中文或阿拉伯数字（【第五章】/【第5章】/第3章第13条）。
CHAPTER_NO_RE = re.compile(r"第[一二三四五六七八九十百千万\d]+章")


def _int_to_cn(n: int) -> str:
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n < 20:
        return "十" + (digits[n % 10] if n % 10 else "")
    if n < 100:
        return digits[n // 10] + "十" + (digits[n % 10] if n % 10 else "")
    return str(n)


def _norm_chapter(s: str) -> str:
    """把 '第5章第13节' / '【第5章】' 统一为 '第五章'，与 chunk 的 chapter_no 对齐。"""
    m = CHAPTER_NO_RE.search(s or "")
    if not m:
        return ""
    num = m.group(0)[1:-1]  # 去掉 '第' 和 '章'
    if num.isdigit():
        num = _int_to_cn(int(num))
    return f"第{num}章"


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

    # ---------- 画像 / 历史 序列化 ----------
    @staticmethod
    def _profile_text(profile: dict | None, include_major: bool = True) -> str:
        """把学生画像拼成提示词片段，让回答更有针对性。

        include_major=False 用于检索 query：专业名（如"航海技术"）会与
        《XX专业培养方案》标题强匹配，把第二课堂等政策文档挤出 topK。
        """
        if not profile:
            return ""
        labels = {
            "grade": "年级", "major": "专业", "political_status": "政治面貌",
            "family_status": "家庭情况", "academic_status": "学业情况",
            "career_intent": "求职意向",
        }
        if not include_major:
            labels.pop("major", None)
        parts = [f"{labels[k]}：{v}" for k, v in profile.items()
                 if k in labels and v and str(v).strip()]
        return "；".join(parts)

    @classmethod
    def _retrieve_query(cls, question: str, profile: dict | None,
                        history: list | None) -> str:
        """构造检索 query：补入上一轮用户主题 + 不含专业名的画像。

        多轮追问常省略主题（如先问"第二课堂学分…"再问"怎么修够学分毕业"），
        只把 history 注入 prompt 不注入检索会导致召回跑偏到培养方案。
        """
        parts = [question.strip()]
        for h in reversed(history or []):
            if h.get("role") == "user" and str(h.get("content", "")).strip():
                prev = str(h["content"]).strip()[:80]
                if prev != parts[0]:
                    parts.append(prev)
                break
        ptext = cls._profile_text(profile, include_major=False)
        if ptext:
            parts.append(ptext)
        return " ".join(parts)

    @staticmethod
    def _history_text(history: list | None) -> str:
        """把最近 3 轮对话拼成提示词片段，支持指代型追问。"""
        if not history:
            return ""
        lines = []
        for h in history[-6:]:
            role = "学生" if h.get("role") == "user" else "助手"
            content = str(h.get("content", ""))[:200].replace("\n", " ")
            if content:
                lines.append(f"{role}：{content}")
        if not lines:
            return ""
        return ("近期对话（仅用于理解指代，若与学生画像冲突，以画像为准）：\n"
                + "\n".join(lines) + "\n\n")

    # ---------- 检索编排 ----------
    def _retrieve(self, query: str) -> tuple[List[dict], float]:
        """向量 + 关键词双路检索 → Rerank → 阈值过滤。

        阈值判定说明：
          向量检索返回余弦相似度，关键词检索返回命中词占比，两者尺度不同。
          因此最高分只取向量检索的结果；关键词结果仅用于召回补充，不参与打分。
          这样既避免"一个低分片段拖垮整批"，也避免不同尺度分数混算。
        """
        vec_hits = self.vs.vector_search(query, settings.vector_top_k)
        kw_hits = self.vs.keyword_search(query, settings.keyword_top_k)
        for h in vec_hits:
            h["source"] = "vector"
        for h in kw_hits:
            h["source"] = "keyword"

        # 合并去重：同一文档的不同 OCR 版本仅空白字符有差异，
        # 必须先归一化空白再取 key，否则重复片段会占满 topK 挤掉有效条款
        seen, merged = set(), []
        for h in vec_hits + kw_hits:
            key = re.sub(r"\s+", "", h["text"])[:80]
            if key not in seen:
                seen.add(key)
                merged.append(h)

        if not merged:
            return [], 0.0

        # Rerank。若 API 不可用降级，会返回完整候选列表，
        # 此时按分数截断，避免过多片段塞进 context 导致 LLM 输出跑偏。
        final = rerank(query, merged, settings.rerank_top_n)
        if len(final) > settings.rerank_top_n:
            final = sorted(final, key=lambda h: h.get("score", 0), reverse=True)[
                :settings.rerank_top_n
            ]
            log.info("重排未生效，按相似度截断到 {} 条", len(final))

        # 代表分：只用向量相似度判断，关键词命中率不参与
        vec_scores = [h["score"] for h in final if h.get("source") == "vector"]
        if vec_scores:
            top_score = max(vec_scores)
        else:
            top_score = max((h.get("score", 0) for h in final), default=0.0)

        if top_score < settings.similarity_threshold:
            log.info("最高相似度 {:.3f} < 阈值 {}，拒答",
                     top_score, settings.similarity_threshold)
        return final, top_score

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

    # ---------- 提示词组装 ----------
    @staticmethod
    def _build_user_prompt(question, context, profile, history):
        ptext = RAGService._profile_text(profile)
        htext = RAGService._history_text(history)
        return USER_PROMPT_TMPL.format(
            context=context,
            profile_line=f"学生画像：{ptext}\n" if ptext else "",
            history_line=htext,
            question=question,
        )

    @staticmethod
    def _normalize_citation(answer: str, sources: List[dict]) -> str:
        """把答案末尾的参考来源行校准为真实命中的出处，防止模型编造章号/条号。"""
        if not sources:
            return answer or ""
        parts = [
            f"{s['doc_name']} · {s['chapter_path'].split(' > ')[-1]}"
            for s in sources if s.get("chapter_path")
        ]
        if not parts:
            return answer or ""
        ref = "📖 参考来源：" + "；".join(parts)
        lines = (answer or "").rstrip().splitlines()
        out_lines, replaced = [], False
        for line in lines:
            m = re.search(r"(?:📖\s*)?参考来源[：:].*$", line)
            if m:
                prefix = line[:m.start()].rstrip()
                if prefix:
                    out_lines.append(prefix)
                replaced = True
            else:
                out_lines.append(line)
        if not replaced:
            return (answer or "").rstrip() + "\n\n" + ref
        while out_lines and not out_lines[-1].strip():
            out_lines.pop()
        out_lines.append(ref)
        return "\n".join(out_lines)

    # ---------- 非流式 ----------
    def answer(self, question: str, profile: dict | None = None,
               history: list | None = None) -> RAGResult:
        retrieve_query = self._retrieve_query(question, profile, history)
        hits, top_score = self._retrieve(retrieve_query)
        if not hits or top_score < settings.similarity_threshold:
            return RAGResult(
                answer="❓ 知识库暂无此问题对应政策，请咨询辅导员或学工处。",
                sources=[],
                chunks_used=0,
                min_score=top_score,
            )

        context = self._build_context(hits)
        user_prompt = self._build_user_prompt(question, context, profile, history)
        answer = self.llm.chat(SYSTEM_PROMPT, user_prompt)
        sources = self._extract_sources(answer, hits)
        answer = self._normalize_citation(answer, sources)
        return RAGResult(
            answer=answer,
            sources=sources,
            chunks_used=len(hits),
            min_score=top_score,
        )

    # ---------- 异步流式 ----------
    async def aanswer_stream(self, question: str, profile: dict | None = None,
                             history: list | None = None):
        """异步流式生成，yield (text_chunk, final_flag, final_result)。"""
        retrieve_query = self._retrieve_query(question, profile, history)
        hits, top_score = self._retrieve(retrieve_query)
        if not hits or top_score < settings.similarity_threshold:
            final = RAGResult(
                answer="❓ 知识库暂无此问题对应政策，请咨询辅导员或学工处。",
                sources=[], chunks_used=0, min_score=top_score,
            )
            yield final.answer, True, final
            return

        context = self._build_context(hits)
        user_prompt = self._build_user_prompt(question, context, profile, history)

        full_text = ""
        async for chunk in self.llm.achat_stream(SYSTEM_PROMPT, user_prompt):
            full_text += chunk
            yield chunk, False, None

        sources = self._extract_sources(full_text, hits)
        final = RAGResult(
            answer=self._normalize_citation(full_text, sources),
            sources=sources,
            chunks_used=len(hits), min_score=top_score,
        )
        yield "", True, final

    # ---------- 从答案中提取引用章节 ----------
    @staticmethod
    def _extract_sources(answer: str, hits: List[dict]) -> List[dict]:
        # 把答案中的章号（如【第5章】/第3章第13条）统一为中文形式，
        # 再与命中片段的 chapter_no（如'第五章'）对齐，避免数字口径不一致导致空出处
        mentioned = {_norm_chapter(m.group(0)) for m in CHAPTER_NO_RE.finditer(answer or "")}
        # 数值一致性校验：答案给出具体数值（如 4学分 / 12000元）时，
        # 只有真正包含该数值的片段才可能是依据，防止模型把出处错挂到无关章节
        nums = re.findall(r"(\d+(?:\.\d+)?)\s*个?\s*(?:学分|元|%|分)", answer or "")
        if nums:
            with_num = [
                h for h in hits
                if any(re.search(rf"{re.escape(n)}\s*个?\s*(?:学分|元|%|分)", h.get("text", "") or "")
                       for n in nums)
            ]
        else:
            with_num = []
        pool = with_num or hits
        matched = []
        for h in pool:
            meta = h["metadata"] or {}
            ch_raw = meta.get("chapter_no", "")
            ch = _norm_chapter(ch_raw) or ch_raw
            if ch and ch in mentioned:
                matched.append(h)
        if matched:
            matched.sort(key=lambda h: h.get("score", 0), reverse=True)
        else:
            # 模型引用了片段中不存在的章号（编造或口径不一致）时，不允许返回空出处，
            # 退回数值匹配（或向量相似度最高）的 3 条真实命中供核对
            matched = sorted(pool, key=lambda h: h.get("score", 0), reverse=True)[:3]

        sources = []
        for h in matched:
            meta = h["metadata"] or {}
            sources.append({
                "doc_name": meta.get("doc_name", ""),
                "chapter_path": meta.get("chapter_path", ""),
                "chapter_no": meta.get("chapter_no", ""),
            })
        # 去重并限制数量，避免无关章节刷屏
        seen, out = set(), []
        for s in sources:
            key = (s["doc_name"], s["chapter_no"])
            if key not in seen:
                seen.add(key)
                out.append(s)
        return out[:3]
