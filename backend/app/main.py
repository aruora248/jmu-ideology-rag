"""FastAPI 入口：同时托管 API 和前端静态产物。"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .core.logger import log
from .api import chat, knowledge, profile

# 前端 dist 路径（相对于 backend/app/main.py 向上两级）
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"

app = FastAPI(
    title="智能思政 RAG 助手",
    description="对话式政策问答 · 检索增强 · 答案带出处",
    version="0.1.0",
)

# CORS（前端开发用，生产环境收紧）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 API 路由（必须在静态文件 mount 之前，否则 /api 会被静态吞）
app.include_router(chat.router)
app.include_router(knowledge.router)
app.include_router(profile.router)


# ---------- 根路径：返回前端首页 ----------
@app.get("/", response_class=HTMLResponse, tags=["root"])
def serve_index():
    idx = FRONTEND_DIST / "index.html"
    if idx.exists():
        return idx.read_text(encoding="utf-8")
    return "<h1>⚠️ 前端未构建</h1><p>请先 <code>cd frontend && npm run build</code></p>"


@app.get("/health", tags=["root"])
def health():
    return {"status": "ok"}


# ---------- 静态资源（JS / CSS）----------
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.on_event("startup")
def _startup():
    log.info("=" * 50)
    log.info("智能思政 RAG 助手启动")
    log.info("LLM Provider: {}  Model: {}", settings.llm_provider, settings.llm_model)
    log.info("Embedding   : {}", settings.embedding_model)
    log.info("Chroma      : {} (dir={})", settings.collection_name, settings.chroma_persist_dir)
    log.info("Knowledge   : {}", settings.knowledge_dir)
    log.info("前端静态    : {}", FRONTEND_DIST if FRONTEND_DIST.exists() else "(未构建)")
    log.info("Docs        : http://localhost:{}/docs", settings.server_port)
    log.info("访问入口    : http://localhost:{}", settings.server_port)
    log.info("=" * 50)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app",
                host=settings.server_host,
                port=settings.server_port,
                reload=True)
