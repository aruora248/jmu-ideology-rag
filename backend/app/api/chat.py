"""对话接口：非流式 + SSE 流式。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..services.llm import LLMService
from ..services.rag import RAGService
from ..services.vector_store import get_vector_store
from ..core.logger import log

router = APIRouter(prefix="/api/chat", tags=["chat"])


# ---------- 依赖注入 ----------
def _get_rag() -> RAGService:
    return RAGService(vector_store=get_vector_store(), llm=LLMService())


# ---------- Schema ----------
class ChatRequest(BaseModel):
    question: str
    profile: Optional[dict] = None  # 学生画像（可选）
    history: list[dict[str, str]] = []  # 最近对话，支持多轮追问


class SourceOut(BaseModel):
    doc_name: str
    chapter_path: str
    chapter_no: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceOut]
    chunks_used: int
    min_score: float


# ---------- 非流式 ----------
@router.post("", response_model=ChatResponse, summary="问答（非流式）")
def chat(req: ChatRequest):
    rag = _get_rag()
    result = rag.answer(req.question, req.profile, req.history)
    return ChatResponse(
        answer=result.answer,
        sources=[SourceOut(**s) for s in result.sources],
        chunks_used=result.chunks_used,
        min_score=result.min_score,
    )


# ---------- SSE 流式 ----------
@router.post("/stream", summary="问答（SSE 流式）")
async def chat_stream(req: ChatRequest, request: Request):
    rag = _get_rag()

    async def event_generator():
        accumulated = ""
        async for chunk, is_final, result in rag.aanswer_stream(
            req.question, req.profile, req.history
        ):
            # 客户端主动断开（用户点"停止"）时立即停止生成，避免继续消耗 token
            if await request.is_disconnected():
                break
            # 拒答时 rag.aanswer_stream 直接 yield (final.answer, True, final)，
            # 没有 delta 事件；先累加 chunk，保证 done.answer 不为空字符串。
            if chunk:
                accumulated += chunk
            if is_final and result is not None:
                payload = _j({
                    "type": "done",
                    "answer": accumulated or result.answer,
                    "sources": result.sources,
                    "chunks_used": result.chunks_used,
                    "min_score": result.min_score,
                })
            else:
                payload = _j({"type": "delta", "delta": chunk})
            # SSE 规范：事件必须以 data: 开头 + \n\n 结尾
            # JSON 必须整行，前端只解析 data: 后的第一行
            yield f"data: {payload}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


def _j(obj):
    """单行 JSON 序列化。"""
    import json
    return json.dumps(obj, ensure_ascii=False)
