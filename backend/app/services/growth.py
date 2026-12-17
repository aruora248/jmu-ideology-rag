"""学生画像 + 成长路径生成。

画像字段（可扩展）：
  - 姓名 / 学号 / 性别 / 年级 / 专业
  - 家庭情况（是否低保 / 建档立卡）
  - 政治面貌（团员/入党积极分子/预备/党员）
  - 学业状态（挂科、奖学金获得情况）
  - 求职意向 / 海外意向 / 保研意向

成长路径：基于画像字段组合 + 政策知识库检索匹配，生成结构化建议。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from ..core.logger import log
from .llm import LLMService
from .rag import RAGService
from .vector_store import VectorStore


GROWTH_SYSTEM = """你是高校思政成长规划助手。基于学生画像和政策知识库，生成一份简明的成长路径建议。

输出 JSON，格式：
{
  "path": [
    {
      "phase": "第一学期 / 第二学年 ...",
      "goal": "阶段目标",
      "actions": ["具体动作1", "具体动作2"],
      "policy_refs": ["相关政策章节号，如 第二章"]
    }
  ],
  "critical_reminders": ["关键提醒1", "关键提醒2"]
}

要求：
1. 优先使用【参考政策片段】里的政策，不要编造政策名称。
2. 每个 action 必须能在政策里找到依据，找不到就删掉。
3. 提醒必须具体，比如"大二上学期 9 月申请助学金"而不是"申请助学金"。"""


GROWTH_USER_TMPL = """学生画像：
{profile_json}

参考政策片段：
{context}

请生成成长路径。"""


@dataclass
class StudentProfile:
    name: str = ""
    student_id: str = ""
    grade: str = ""            # 大一/大二/大三/大四/研一...
    major: str = ""
    political_status: str = ""  # 团员/入党积极分子/预备/党员/群众
    family_status: str = ""    # 低保/建档立卡/普通
    academic_status: str = ""  # 学业情况简述
    career_intent: str = ""    # 求职方向/保研/出国
    extra: dict[str, Any] | None = None


class GrowthService:
    def __init__(self, rag: RAGService, llm: LLMService, vs: VectorStore):
        self.rag = rag
        self.llm = llm
        self.vs = vs

    def generate(self, profile: StudentProfile) -> dict:
        """检索相关政策 → 喂给 LLM 生成结构化成长路径。"""
        # 把画像字段拼成检索 query
        query_parts = [
            profile.political_status + " 政策" if profile.political_status else "",
            profile.family_status + " 资助政策" if profile.family_status else "",
            profile.grade + " 成长规划" if profile.grade else "",
            profile.career_intent + " 政策" if profile.career_intent else "",
        ]
        query = " ".join(q for q in query_parts if q) or "大学生成长政策"

        hits, _ = self.rag._retrieve(query)  # 复用检索逻辑
        if not hits:
            return {"path": [], "critical_reminders": ["暂未检索到匹配政策，请先补充知识库。"]}

        context = self.rag._build_context(hits)
        user_prompt = GROWTH_USER_TMPL.format(
            profile_json=asdict(profile), context=context,
        )
        raw = self.llm.chat(GROWTH_SYSTEM, user_prompt)

        # 尝试解析 JSON（LLM 偶尔会包 ```json```）
        import json as _json
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.lower().startswith("json"):
                raw = raw[4:]
        try:
            data = _json.loads(raw)
        except Exception as e:
            log.warning("成长路径 JSON 解析失败，返回原文：{}", e)
            data = {"path": [], "critical_reminders": [raw]}
        return data
