# =============================================================================
# 集美大学 · 智能思政 RAG 助手 — Dockerfile
# 用于 Render.com / Railway.app 部署
# =============================================================================
FROM python:3.13-slim

# --- 系统级优化 ---
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# --- 1. 先装依赖（利用 Docker 缓存层） ---
COPY backend/requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

# --- 2. 复制后端源码 ---
COPY backend/app /app/app
COPY backend/data/knowledge /app/data/knowledge
# numpy 向量库持久化目录（含预打包的 .npz 索引，容器启动即有索引）
COPY backend/data/storage /app/data/storage

# --- 3. 复制前端静态产物（FastAPI 根路径托管） ---
COPY frontend/dist /app/frontend/dist

# --- 4. 端口 & 健康检查 ---
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health').read()" || exit 1

# --- 5. 启动 ---
# Render/Railway 注入 PORT 环境变量（默认 8000），uvicorn 监听 $PORT
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
