@echo off
chcp 65001 >nul
title 山海夜行 · 停止全功能单机版 (8810/8811)
echo 正在停止 8810 / 8811（并清理残留 8820 / 8821）...
for %%P in (8810 8811 8820 8821) do (
  for /f "tokens=5" %%I in ('netstat -ano ^| findstr /C:":%%P " ^| findstr LISTENING') do taskkill /F /PID %%I >nul 2>&1
)
echo 已停止。
timeout /t 2 >nul
exit /b 0
