@echo off
chcp 65001 >nul
title 山海夜行 · 手机外网版停止服务
echo 正在停止 cloudflared 与 8810 / 8811 / 8820 / 8821 ...
taskkill /F /IM cloudflared.exe >nul 2>&1
for %%P in (8810 8811 8820 8821) do (
  for /f "tokens=5" %%I in ('netstat -ano ^| findstr /C:":%%P " ^| findstr LISTENING') do taskkill /F /PID %%I >nul 2>&1
)
echo 已停止。
timeout /t 2 >nul
exit /b 0
