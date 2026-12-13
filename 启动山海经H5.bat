@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 山海经异兽录 H5 启动器

echo ==========================================
echo        山海经异兽录 H5 - 本地启动器
echo ==========================================

if not exist "node_modules" (
  echo [1/2] 首次运行，正在安装依赖...
  call npm.cmd install
  if errorlevel 1 (
    echo 依赖安装失败，请检查 Node.js 与 npm 环境。
    pause
    exit /b 1
  )
)

echo [2/2] 正在启动 Vite 开发服务器并打开浏览器 (http://localhost:5173)...
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://localhost:5173"
call npm.cmd run dev
if errorlevel 1 (
  echo 开发服务器异常退出。
  pause
)