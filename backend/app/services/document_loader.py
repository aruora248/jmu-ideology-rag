"""文档处理：把 txt/md/pdf/docx 政策文档切成带章节号的 chunk。

章节切片策略：
- 先按"第X章/第X节/一、二、/（一）（二）/1. 2."等标题切分
- 每个 chunk 保留所属"文档名 + 章节路径 + 章节号"作为 metadata
- 单段过长（>800字）再二次切分，保证检索粒度合适
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from ..core.logger import log


# ---------- 文本提取 ----------
def extract_text(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    try:
        if suffix in (".txt", ".md"):
            return file_path.read_text(encoding="utf-8", errors="ignore")
        elif suffix == ".pdf":
            import pypdf  # type: ignore
            reader = pypdf.PdfReader(str(file_path))
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        elif suffix == ".docx":
            from docx import Document  # type: ignore
            doc = Document(str(file_path))
            return "\n".join(p.text for p in doc.paragraphs)
        else:
            log.warning("不支持的文件类型，跳过：{}", file_path)
            return ""
    except Exception as e:
        log.error("提取文本失败 {}: {}", file_path, e)
        return ""


# ---------- 章节识别 ----------
# 匹配：第X章 / 第X节 / 第一/二/三...章 / 一、二、三、/ （一）（二）
CHAPTER_RE = re.compile(r"^(第[一二三四五六七八九十百千万\d]+[章章节部分篇]|[一二三四五六七八九十]+[、．.])")


@dataclass
class DocChunk:
    doc_name: str           # 文件名（不含后缀）
    chapter_path: str       # 章节完整路径，如 "第一章 总则 > 第一节 目的"
    chapter_no: str         # 章节号，如 "第一章"
    content: str            # 切片正文
    extra_meta: dict = field(default_factory=dict)


def _split_long(text: str, max_len: int = 800) -> List[str]:
    """超长文本按句号/换行二次切分。"""
    if len(text) <= max_len:
        return [text]
    chunks, cur = [], ""
    for para in re.split(r"[。！？\n]+", text):
        para = para.strip()
        if not para:
            continue
        if len(cur) + len(para) + 1 <= max_len:
            cur += para + "。"
        else:
            if cur:
                chunks.append(cur)
            cur = para + "。"
    if cur:
        chunks.append(cur)
    return chunks


def chunk_document(file_path: Path) -> List[DocChunk]:
    """把单个文档切成带章节号的 chunk 列表。"""
    text = extract_text(file_path)
    if not text:
        return []

    doc_name = file_path.stem
    lines = text.split("\n")

    chunks: List[DocChunk] = []
    cur_chapter_path = doc_name
    cur_chapter_no = "前言"
    buffer = []

    def flush():
        nonlocal buffer
        body = "\n".join(buffer).strip()
        if not body:
            return
        for sub in _split_long(body):
            chunks.append(DocChunk(
                doc_name=doc_name,
                chapter_path=cur_chapter_path,
                chapter_no=cur_chapter_no,
                content=sub,
            ))
        buffer = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        m = CHAPTER_RE.match(stripped)
        if m and len(stripped) < 40:  # 短标题才视为章节
            flush()
            title = m.group(1)
            cur_chapter_no = title
            cur_chapter_path = f"{doc_name} > {stripped}"
        else:
            buffer.append(stripped)
    flush()

    log.info("文档切片完成：{} → {} 个 chunk", file_path.name, len(chunks))
    return chunks


def chunk_directory(dir_path: Path) -> List[DocChunk]:
    """扫描目录下所有支持的文档，统一切片。"""
    exts = {".txt", ".md", ".pdf", ".docx"}
    files = [p for p in dir_path.rglob("*") if p.is_file() and p.suffix.lower() in exts]
    log.info("扫描知识库目录 {}，发现 {} 个文档", dir_path, len(files))
    all_chunks: List[DocChunk] = []
    for fp in files:
        all_chunks.extend(chunk_document(fp))
    log.info("总计生成 {} 个 chunk", len(all_chunks))
    return all_chunks
