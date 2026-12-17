@echo off
chcp 65001 >nul
echo ========================================
echo   智能思政 RAG 助手 - 一键启动 (Windows)
echo ========================================

cd /d "%~dp0"

:: ---------- 后端 ----------
echo.
echo [1/2] 安装后端依赖...
cd backend
if not exist .env (
    copy .env.example .env
    echo 已从 .env.example 创建 .env，请填入 API Key
)
python -m pip install -r requirements.txt -q
if errorlevel 1 (
    echo 依赖安装失败，请检查 Python/pip
    cd ..
    pause
    exit /b 1
)

echo.
echo [2/2] 启动 FastAPI 后端（端口 8000）...
start "后端 FastAPI" cmd /c "python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

:: ---------- 等后端起来 ----------
timeout /t 4 /nobreak >nul

:: ---------- 前端 ----------
cd ..
if exist frontend (
    cd frontend
    if not exist node_modules (
        echo.
        echo 安装前端依赖...
        call npm install
    )
    echo.
    echo 启动 Vue3 前端（端口 5173）...
    start "前端 Vue3" cmd /c "npm run dev"
    cd ..
)

echo.
echo ========================================
echo  前端: http://localhost:5173
echo  后端 API 文档: http://localhost:8000/docs
echo  首次使用请先访问前端 → 知识库面板 → 点"全量重建索引"
echo ========================================
pause
