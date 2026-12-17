"""学生画像 + 成长路径接口。"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..services.growth import GrowthService, StudentProfile
from ..services.llm import LLMService
from ..services.rag import RAGService
from ..services.vector_store import get_vector_store

router = APIRouter(prefix="/api/profile", tags=["profile"])


class ProfileIn(BaseModel):
    name: str = ""
    student_id: str = ""
    grade: str = Field(default="", description="大一/大二/大三/大四/研一...")
    major: str = ""
    political_status: str = Field(default="", description="团员/入党积极分子/预备/党员/群众")
    family_status: str = Field(default="", description="低保/建档立卡/普通")
    academic_status: str = ""
    career_intent: str = Field(default="", description="求职方向/保研/出国")


@router.post("/growth", summary="生成成长路径")
def generate_growth(profile: ProfileIn):
    svc = GrowthService(
        rag=RAGService(vector_store=get_vector_store(), llm=LLMService()),
        llm=LLMService(),
        vs=get_vector_store(),
    )
    p = StudentProfile(**profile.model_dump())
    data = svc.generate(p)
    return {"profile": profile.model_dump(), "growth": data}
