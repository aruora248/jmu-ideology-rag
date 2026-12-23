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


GROWTH_SYSTEM = """你是高校思政成长规划助手。基于学生画像和政策知识库，生成一份覆盖大学四年的成长路径。

输出 JSON，格式：
{
  "path": [
    {"phase": "大一学年", "goal": "阶段目标", "actions": ["具体动作1", "具体动作2"], "policy_refs": ["第二章"]},
    {"phase": "大二学年", "goal": "阶段目标", "actions": ["具体动作1", "具体动作2"], "policy_refs": ["第二章"]},
    {"phase": "大三学年", "goal": "阶段目标", "actions": ["具体动作1", "具体动作2"], "policy_refs": ["第二章"]},
    {"phase": "大四学年", "goal": "阶段目标", "actions": ["具体动作1", "具体动作2"], "policy_refs": ["第二章"]}
  ],
  "critical_reminders": ["关键提醒1", "关键提醒2"]
}

要求：
1. 必须恰好输出四个阶段，phase 字段依次固定为"大一学年""大二学年""大三学年""大四学年"，顺序不得改变，不得多写或少写。
2. 四个学年是完整大学四年的规划，与学生当前年级无关，每个学年都要给出该阶段的重点，即使该阶段已经过去也要写。
3. 每一学年的内容必须覆盖多个成长主题，重点是：学业课程与成绩、科研竞赛与创新创业、实习实践、升学或就业准备。这四个学年整体要体现从适应、积累到实习、求职/升学的递进过程。
4. 入党、团学相关内容只能作为可选补充，且每个学年最多占一条动作，绝对不能让入党内容占满全部学年或成为主线。如果参考片段里入党内容很多，也要优先选学业、科研、就业相关内容来写。
5. 优先使用【参考政策片段】里的政策，不要编造政策名称。
6. 每个 action 必须能在政策里找到依据，找不到就删掉。
7. 提醒必须具体，比如"大二上学期 9 月申请"而不是"申请"。
8. 若学生画像的家庭情况为普通或富裕，禁止出现助学金、困难生认定、补助、助学贷款、勤工助学岗位、绿色通道等任何经济资助相关内容，即使参考片段里有也不要写。
9. 仅当画像家庭情况为低保、建档立卡、孤儿、残疾家庭或困难时，才可以在路径中安排奖助学金、助学贷款等资助申请事项，且必须把助学贷款和困难生认定安排在大一学年。
10. 当画像家庭情况为富裕或普通时，可以在路径中适当加入留学/出国相关准备（外语、语言考试、海外交流、留学政策了解等），作为升学发展的补充方向，但不要每个学年都写，也不要挤占学业和就业内容。当画像家庭情况为困难（包括低保、建档立卡、孤儿、残疾家庭、困难）时，一律不要出现留学、出国相关内容，应把重点放在学业、资助申请和就业上。"""


GROWTH_USER_TMPL = """学生画像：
{profile_json}

{family_rule}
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

    # 困难类家庭才需要检索资助政策；普通/富裕家庭聚焦生涯规划
    FINANCIAL_NEED_STATUSES = {"低保", "建档立卡", "孤儿", "残疾家庭", "困难", "困难家庭"}

    @classmethod
    def _is_financial_need(cls, family_status: str) -> bool:
        return any(key in (family_status or "") for key in cls.FINANCIAL_NEED_STATUSES)

    @staticmethod
    def _build_queries(profile: StudentProfile, need_aid: bool) -> list[str]:
        """按成长主题拆成多路检索词，保证学业/科研/就业等都有素材。"""
        major = (profile.major or "").strip()
        intent = (profile.career_intent or "").strip()
        family = (profile.family_status or "").strip()
        queries = []

        # 1) 学业与课程（必查）
        queries.append(f"{major} 学业 课程 培养方案 学分 绩点".strip())
        # 2) 科研竞赛与创新创业（必查）
        queries.append("大学生 科研 竞赛 创新创业 社会实践")

        # 3) 升学 / 就业：按意向细化
        if "保研" in intent or "研" in intent:
            queries.append("推免 保研 条件 绩点 外语 科研")
        elif "出国" in intent or "留学" in intent:
            queries.append("出国 留学 申请 外语 政策")
        elif "考公" in intent or "考编" in intent:
            queries.append("考公 考编 就业 政策")
        elif "创业" in intent:
            queries.append("毕业 创业 补贴 政策")
        elif "参军" in intent:
            queries.append("参军入伍 政策 保留学籍")
        else:
            queries.append("毕业生就业 求职 招聘 就业指导")

        # 4) 政治面貌：只在中后期相关，作为一路但降低权重（放后面）
        if profile.political_status and profile.political_status not in ("群众",):
            queries.append(f"{profile.political_status} 发展 培养 流程")

        # 5) 资助：仅困难家庭
        if need_aid:
            queries.append(f"{profile.family_status} 资助政策 助学贷款 助学金")

        # 6) 富裕/普通家庭：补充留学素材；困难家庭不考虑留学，不加这一路
        can_consider_abroad = (not need_aid) and ("富裕" in family or "普通" in family)
        if can_consider_abroad and not any(k in intent for k in ("出国", "留学")):
            queries.append("出国 留学 申请 外语 语言考试 政策")

        return queries

    def generate(self, profile: StudentProfile) -> dict:
        """检索相关政策 → 喂给 LLM 生成结构化成长路径。"""
        # 把画像字段拼成检索 query。资助政策只在确有困难时检索，
        # 否则普通/富裕家庭会被带上助学金、助学岗位等无关内容。
        need_aid = self._is_financial_need(profile.family_status)
        # 分主题多路检索：学业、科研竞赛、升学/就业、入党、资助各取一路，
        # 避免把政治面貌和所有字段拼成单一 query 导致结果全是入党文档。
        queries = self._build_queries(profile, need_aid)
        seen, hits = set(), []
        # 每路最多取 2 条，控制总片段数，避免 context 过长导致 LLM 输出跑偏
        for q in queries:
            for h in self.rag._retrieve(q)[0][:2]:
                key = h["text"][:80]
                if key not in seen:
                    seen.add(key)
                    hits.append(h)
        if not hits:
            return {"path": [], "critical_reminders": ["暂未检索到匹配政策，请先补充知识库。"]}

        context = self.rag._build_context(hits)
        family = profile.family_status or "未填写"
        if need_aid:
            aid_rule = (
                "该生家庭存在经济困难（家庭情况：%s）。必须在「大一学年」安排办理国家助学贷款和困难生认定申请，"
                "作为大一入学阶段的重要事项；后续学年可继续安排奖助学金申请。资助事项集中在大一办理，不要拖到大二以后。"
                "注意：困难家庭学生不考虑留学/出国，路径中严禁出现留学、出国、雅思、托福、海外交流等内容，重点放在学业、资助和就业上。" % family
            )
        elif "富裕" in family:
            aid_rule = (
                "该生家庭情况为「富裕」。路径中严禁出现任何助学金、困难生认定、补助、助学贷款、勤工助学岗位等经济资助内容。"
                "可在路径中适当安排留学/出国准备相关内容，例如外语能力提升、语言考试、海外交流项目、了解出国留学政策等，"
                "作为升学发展的补充方向，但不必每个学年都写。"
            )
        else:
            aid_rule = (
                "该生家庭情况为「%s」，路径中严禁出现任何助学金、困难生认定、补助、助学贷款、勤工助学岗位等经济资助内容。"
                "家庭条件允许考虑留学，请在四年路径中至少安排一条留学/出国相关准备（如外语能力提升、语言考试、海外交流项目、了解留学政策），"
                "作为升学补充，但主线仍是学业、科研、实习和就业。" % family
            )
        user_prompt = GROWTH_USER_TMPL.format(
            profile_json=asdict(profile),
            context=context,
            family_rule=f"家庭资助约束：{aid_rule}\n",
        )
        import json as _json

        def _parse(text: str) -> dict | None:
            text = text.strip()
            if text.startswith("```"):
                text = text.strip("`")
                if text.lower().startswith("json"):
                    text = text[4:]
            try:
                obj = _json.loads(text)
                return obj if isinstance(obj, dict) and obj.get("path") else None
            except Exception:
                return None

        # LLM 偶尔输出格式异常，最多重试一次
        data = None
        for attempt in range(2):
            raw = self.llm.chat(GROWTH_SYSTEM, user_prompt)
            data = _parse(raw)
            if data:
                break
            log.warning("成长路径解析失败，第 {} 次重试，原始返回前300字：{}",
                        attempt + 1, raw[:300] if raw else "(空)")
        if not data:
            data = {"path": [], "critical_reminders": ["生成失败，请稍后重试。"]}

        # 困难家庭硬约束：后处理兜底移除任何留学/出国相关动作，
        # 防止 LLM 偶尔违反提示词写入"保研或出国"这类内容。
        if need_aid:
            abroad_words = ("留学", "出国", "海外", "雅思", "托福", "国际视野")
            for item in data.get("path", []):
                if not isinstance(item, dict):
                    continue
                item["actions"] = [
                    a for a in (item.get("actions") or [])
                    if not any(w in str(a) for w in abroad_words)
                ]
            data["critical_reminders"] = [
                r for r in (data.get("critical_reminders") or [])
                if not any(w in str(r) for w in abroad_words)
            ]
        return self._normalize_path(data)

    @staticmethod
    def _normalize_path(data: dict) -> dict:
        """把 LLM 输出规整为固定的大一到大四四个学年。

        LLM 偶尔会少写阶段、用"第一学期"等别名或打乱顺序，这里统一对齐。
        """
        expected = ["大一学年", "大二学年", "大三学年", "大四学年"]
        path = data.get("path") or []
        buckets: dict[str, dict] = {}
        for item in path:
            if not isinstance(item, dict):
                continue
            phase = str(item.get("phase", ""))
            for name in expected:
                key = name[:2]  # 大一 / 大二 ...
                if key in phase or phase in name:
                    # 同一学年多条则合并动作
                    if name in buckets:
                        buckets[name]["actions"].extend(item.get("actions") or [])
                        refs = buckets[name].get("policy_refs") or []
                        refs.extend(item.get("policy_refs") or [])
                        buckets[name]["policy_refs"] = refs
                    else:
                        item["phase"] = name
                        item.setdefault("actions", [])
                        item.setdefault("policy_refs", [])
                        buckets[name] = item
                    break

        normalized = []
        for name in expected:
            if name in buckets:
                normalized.append(buckets[name])
            else:
                # 缺失学年补一个占位，保证前端始终拿到四个阶段
                normalized.append({
                    "phase": name,
                    "goal": "该学年暂无匹配政策建议",
                    "actions": [],
                    "policy_refs": [],
                })
        data["path"] = normalized
        return data
