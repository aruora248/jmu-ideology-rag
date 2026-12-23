"""FastAPI 入口：同时托管 API 和前端静态产物。

⚠️ 顶层 patch：绕过 FastAPI 0.168 telemetry + opentelemetry + grpc DLL 链。
Windows AppControl 会阻止 cygrpc.dll 加载 → 阻止 opentelemetry → 阻止 FastAPI import。
这里在 import FastAPI 之前直接 mock 掉 fastapi.telemetry 包。
"""
from pathlib import Path
import sys as _sys
import types as _types

# ============== 临时屏蔽 fastapi.telemetry + opentelemetry ==============
def _mock_telemetry():
    """生成空 stub 模块 + 魔法 __getattr__，一劳永逸解决所有 import。"""
    def _make_stub(name, **extras):
        m = _types.ModuleType(name)
        m.__path__ = []
        # 关键：模块级 __getattr__ 让任何未定义属性都返回 None
        def _getattr(_name): return None
        m.__getattr__ = _getattr
        for k, v in extras.items():
            setattr(m, k, v)
        return m

    class _Noop:
        """同时支持装饰器 @_noop() 和上下文管理器 with _noop():"""
        def __init__(self, *a, **kw): self._a, self._kw = a, kw
        def __call__(self, func): return func           # 作为装饰器
        def __enter__(self): return self               # 作为上下文管理器
        def __exit__(self, *e): return False

    def _noop_ctx(*a, **kw): return _Noop(*a, **kw)   # 装饰器/上下文管理器版本

    def _run_sync_endpoint(*, function, arguments, **_kw):
        """被 run_in_threadpool 直接调用——必须真的执行 function(arguments)。"""
        return function(**arguments)

    from dataclasses import dataclass, field

    @dataclass
    class TelemetryData:
        request_span=None; response_span=None; body=None; query_params=None
        path_params=None; headers=None; status_code=None; exception=None
        events: list = field(default_factory=list)

    @dataclass
    class TelemetryConfig:
        enabled=False; service_name="fastapi"; exporter_otlp_endpoint=None
        _instance=None
        @classmethod
        def instance(cls):
            if cls._instance is None: cls._instance = cls()
            return cls._instance

    class _NoopMiddle:
        def __init__(self, app=None, *a, **kw): self.app = app
        def enabled(self): return False
        async def __call__(self, scope, receive, send):
            if self.app is not None: await self.app(scope, receive, send)

    # 顶层 fastapi.telemetry
    stub = _make_stub("fastapi.telemetry",
                      TelemetryData=TelemetryData,
                      TelemetryConfig=TelemetryConfig,
                      get_telemetry_data=lambda: None)

    # _api / _asgi / _runtime 子模块
    stub2 = _make_stub("fastapi.telemetry._api",
                       TelemetryData=TelemetryData,
                       TelemetryConfig=TelemetryConfig,
                       get_telemetry_data=lambda: None,
                       is_telemetry_enabled=lambda: False,
                       _operation=_noop_ctx,
                       _safe_operation=_noop_ctx,
                       _route_selected=_noop_ctx,
                       _run_sync_endpoint=_run_sync_endpoint,
                       _validation_failed=_noop_ctx,
                       _start_asgi=_noop_ctx,
                       _HTTP_METHODS=("GET","POST","PUT","DELETE","PATCH","HEAD","OPTIONS"),
                       _REQUEST_TELEMETRY_KEY=object(),
                       _RESPONSE_TELEMETRY_KEY=object(),
                       _RECORD_EXCEPTION=object())

    stub3 = _make_stub("fastapi.telemetry._asgi",
                       TelemetryMiddleware=_NoopMiddle,
                       ExceptionTelemetryMiddleware=_NoopMiddle,
                       NativeTelemetry=_NoopMiddle)

    stub4 = _make_stub("fastapi.telemetry._runtime",
                       TelemetryMiddleware=_NoopMiddle)

    # opentelemetry stub
    ot = _make_stub("opentelemetry")
    ot_ctx = _make_stub("opentelemetry.context", Context=type("Context", (), {}),
                        get_current=lambda: None,
                        attach=lambda _c: object(),
                        detach=lambda _t: None,
                        set_current=lambda _c: object(),
                        create_key=lambda n: object())

    # 全部塞进 sys.modules
    _sys.modules["fastapi.telemetry"] = stub
    _sys.modules["fastapi.telemetry._api"] = stub2
    _sys.modules["fastapi.telemetry._asgi"] = stub3
    _sys.modules["fastapi.telemetry._runtime"] = stub4
    _sys.modules["opentelemetry"] = ot
    _sys.modules["opentelemetry.context"] = ot_ctx

_mock_telemetry()
# ====================================================================

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .core.logger import log
from .api import chat, knowledge, profile

# 前端 dist 路径：兼容本地布局与 Docker 容器布局
# 本地: <root>/backend/app/main.py -> <root>/frontend/dist   (向上3级)
# 容器: /app/app/main.py            -> /app/frontend/dist    (向上2级)
_FRONTEND_CANDIDATES = [
    Path(__file__).resolve().parent.parent.parent / "frontend" / "dist",
    Path(__file__).resolve().parent.parent / "frontend" / "dist",
]
FRONTEND_DIST = next((p for p in _FRONTEND_CANDIDATES if p.exists()), _FRONTEND_CANDIDATES[0])

app = FastAPI(
    title="智能思政 RAG 助手",
    description="对话式政策问答 · 检索增强 · 答案带出处",
    version="0.1.0",
)

# CORS：收紧到实际使用的来源，不再使用通配符 + credentials 的组合
# 前端与后端同源部署在 8000 端口；开发时 Vite 默认 5173
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000", "http://127.0.0.1:8000",
        "http://localhost:5173", "http://127.0.0.1:5173",
    ],
    allow_credentials=False,  # 当前无 Cookie 需求
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Admin-Token"],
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
    log.info("VectorStore : {} (dir={})", settings.collection_name, settings.chroma_persist_dir)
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
