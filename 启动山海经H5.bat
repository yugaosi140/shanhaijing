@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 山海经 H5 - 本地启动器

echo ==========================================
echo          山海经 H5 - 本地启动器
echo ==========================================

where node >nul 2>nul
if errorlevel 1 (
  echo [错误] 未检测到 Node.js，请先安装 Node.js 18+ 后重试。
  pause
  exit /b 1
)

if not exist "node_modules" (
  echo [1/3] 首次运行，正在安装依赖...
  call npm.cmd install
  if errorlevel 1 (
    echo [错误] 依赖安装失败，请检查网络连接与 npm 配置。
    pause
    exit /b 1
  )
) else (
  echo [1/3] 依赖环境已就绪。
)

echo [2/3] 正在检查 5173 端口状态...
netstat -ano | findstr ":5173 " | findstr "LISTENING" >nul
if not errorlevel 1 (
  echo [提示] 检测到 5173 端口已被占用，正在直接打开 http://localhost:5173 ...
  start "" "http://localhost:5173"
  pause
  exit /b 0
)

echo [3/3] 正在启动 Vite 开发服务器并打开浏览器 (http://localhost:5173)...
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:5173"
call npm.cmd run dev
if errorlevel 1 (
  echo [错误] 开发服务器异常退出，请查看上方日志。
  pause
)
