@echo off
chcp 65001 >nul
echo ========================================
echo   智能思政 RAG 助手 - 一键启动 (Windows)
echo ========================================

cd /d "%~dp0"

:: ---------- 定位已安装后端依赖的 Python ----------
:: PATH 中的 python 可能指向不带 uvicorn 的运行时，优先选真正装了依赖的解释器
set "PY="
py -3 -c "import uvicorn" >nul 2>&1 && set "PY=py -3"
if not defined PY (
    for %%V in (Python313 Python312 Python311 Python310) do (
        if exist "%LOCALAPPDATA%\Programs\Python\%%V\python.exe" (
            "%LOCALAPPDATA%\Programs\Python\%%V\python.exe" -c "import uvicorn" >nul 2>&1 && set "PY=%LOCALAPPDATA%\Programs\Python\%%V\python.exe"
        )
    )
)
if not defined PY (
    python -c "import uvicorn" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" (
        set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    ) else (
        set "PY=python"
    )
)
echo 使用 Python: %PY%

:: ---------- 后端 ----------
echo.
echo [1/2] 安装后端依赖...
cd backend
if not exist .env (
    copy .env.example .env
    echo 已从 .env.example 创建 .env，请填入 API Key
)
%PY% -m pip install -r requirements.txt -q
if errorlevel 1 (
    echo 依赖安装失败，请检查 Python/pip
    cd ..
    pause
    exit /b 1
)

echo.
echo [2/2] 启动 FastAPI 后端（端口 8000）...
start "后端 FastAPI" cmd /c "%PY% -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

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
