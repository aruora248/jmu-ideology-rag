"""知识库管理接口：上传、重建索引、清空、统计。"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Header, Depends
from pydantic import BaseModel

from ..config import settings
from ..core.logger import log
from ..services.document_loader import chunk_directory, chunk_document
from ..services.vector_store import get_vector_store

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


def _check_admin(x_admin_token: str | None = Header(default=None)):
    """管理接口鉴权。未配置 ADMIN_TOKEN 时（本地开发）直接放行。"""
    if settings.admin_token and x_admin_token != settings.admin_token:
        raise HTTPException(status_code=403, detail="无管理权限")


class RebuildResp(BaseModel):
    chunks_indexed: int
    message: str


@router.post("/rebuild", response_model=RebuildResp, summary="全量重建索引")
def rebuild_index(token: str | None = Depends(_check_admin)):
    """扫描知识库目录下所有支持的文档 → 切片 → 向量化 → 写入 numpy 向量库。"""
    vs = get_vector_store()
    know_dir = Path(settings.knowledge_dir)
    if not know_dir.exists():
        know_dir.mkdir(parents=True, exist_ok=True)
        raise HTTPException(status_code=400, detail=f"知识库目录不存在，已创建空目录：{know_dir}")
    try:
        chunks = chunk_directory(know_dir)
    except Exception as e:
        log.exception("文档切片失败: {}", e)
        raise HTTPException(status_code=500, detail=f"文档切片失败: {e}")
    if not chunks:
        return RebuildResp(chunks_indexed=0, message="目录内无可索引文档。请放入 txt/md/pdf/docx 后重建。")
    try:
        vs.clear()
        vs.upsert_chunks(chunks)
    except Exception as e:
        log.exception("向量写入失败: {}", e)
        raise HTTPException(status_code=500, detail=f"向量写入失败: {e}")
    return RebuildResp(chunks_indexed=len(chunks), message=f"索引重建完成，共 {len(chunks)} 个 chunk")


@router.post("/upload", summary="上传单个文档 → 追加索引")
async def upload_document(file: UploadFile = File(...), token: str | None = Depends(_check_admin)):
    allowed = {".txt", ".md", ".pdf", ".docx"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型：{suffix}")
    save_dir = Path(settings.knowledge_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    save_path = save_dir / (file.filename or f"upload_{suffix}")
    content = await file.read()
    save_path.write_bytes(content)

    # 切片 + 增量写入
    chunks = chunk_document(save_path)
    vs = get_vector_store()
    if chunks:
        vs.upsert_chunks(chunks)
    return {"filename": save_path.name, "chunks": len(chunks), "message": "上传并索引成功"}


@router.delete("/clear", summary="清空向量库")
def clear_index(token: str | None = Depends(_check_admin)):
    vs = get_vector_store()
    vs.clear()
    return {"message": "向量库已清空"}


@router.get("/stats", summary="统计信息")
def stats():
    vs = get_vector_store()
    know_dir = Path(settings.knowledge_dir)
    doc_count = 0
    if know_dir.exists():
        exts = {".txt", ".md", ".pdf", ".docx"}
        doc_count = sum(1 for p in know_dir.rglob("*") if p.is_file() and p.suffix.lower() in exts)
    return {
        "indexed_chunks": vs.count(),
        "knowledge_docs": doc_count,
        "collection": settings.collection_name,
        "persist_dir": settings.chroma_persist_dir,
        "similarity_threshold": settings.similarity_threshold,  # 下发前端统一口径
    }
