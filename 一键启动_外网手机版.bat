@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
for %%I in ("%~dp0.") do set "DIR=%%~fI"
set "PY="
if exist "C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe" (
  set "PY=C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe"
) else if exist "D:\SSD-Apps\DSH-Home\dsh-runtimes\dsh-plugin-desktop-primary-runtime\dependencies\python\python.exe" (
  set "PY=D:\SSD-Apps\DSH-Home\dsh-runtimes\dsh-plugin-desktop-primary-runtime\dependencies\python\python.exe"
) else (
  for /f "delims=" %%P in ('where python 2^>nul') do if not defined PY set "PY=%%P"
)
if not defined PY (
  echo [X] 未找到 Python 解释器，请安装 Python 3.12 或检查 PATH。
  pause
  exit /b 1
)
if not exist "%DIR%\tools\cloudflared.exe" (
  echo [X] 未找到 %DIR%\tools\cloudflared.exe
  pause
  exit /b 1
)

set "HTTP_PROXY="
set "HTTPS_PROXY="
set "ALL_PROXY="
set "NO_PROXY=localhost,127.0.0.1,::1"
set "SHJ_ALLOW_UPSTREAM=1"
title 山海夜行 · 手机外网版一键启动

echo [1/4] 清理旧服务与隧道进程 ...
taskkill /F /IM cloudflared.exe >nul 2>&1
for %%P in (8810 8811 8820 8821) do (
  for /f "tokens=5" %%I in ('netstat -ano ^| findstr /C:":%%P " ^| findstr LISTENING') do taskkill /F /PID %%I >nul 2>&1
)

echo [2/4] 启动 HTTP(0.0.0.0:8810) + WS(127.0.0.1:8811) ...
start "shj-ws" /min "%PY%" -u "%DIR%\mockserver\mock_ws.py" --host 127.0.0.1 --port 8811
start "shj-center" /min "%PY%" -u "%DIR%\mockserver\mock_center.py" --host 0.0.0.0 --port 8810 --ws-port 8811

echo [3/4] 等待本地服务就绪 ...
set /a N=0
:wait_http
timeout /t 1 >nul
powershell -NoProfile -Command "try{(Invoke-WebRequest -Uri 'http://127.0.0.1:8810/index_nav.html' -UseBasicParsing -TimeoutSec 2)|Out-Null;exit 0}catch{exit 1}" >nul 2>&1
if %errorlevel%==0 goto start_tunnel
set /a N+=1
if %N% lss 20 goto wait_http
echo [X] 本地服务启动超时，请检查 Python 或端口占用。
pause
exit /b 1

:start_tunnel
echo [4/4] 启动 Cloudflare 公网隧道 ...
if exist "%DIR%\mockserver\cloudflared.log" del /f /q "%DIR%\mockserver\cloudflared.log" >nul 2>&1
start "shj-tunnel" /min "%DIR%\tools\cloudflared.exe" tunnel --url http://127.0.0.1:8810 --protocol http2 --no-autoupdate --logfile "%DIR%\mockserver\cloudflared.log"

set "PUBURL="
set /a T=0
:wait_tunnel
timeout /t 1 >nul
for /f "usebackq delims=" %%U in (`powershell -NoProfile -Command "$c = Get-Content -Raw -ErrorAction SilentlyContinue '%DIR%\mockserver\cloudflared.log'; if($c -match 'https://[a-zA-Z0-9-]+\.trycloudflare\.com'){ $matches[0] }"`) do set "PUBURL=%%U"
if defined PUBURL goto ready
set /a T+=1
if %T% lss 30 goto wait_tunnel

echo [!] 隧道仍在连接中，请稍后查看 %DIR%\mockserver\cloudflared.log
goto show_lan

:ready
echo.
echo ============================================================
echo   手机外网游玩地址: %PUBURL%
echo   (支持 HTTPS + WSS + PWA + 右上角「📦 缓存」一键下载资源)
echo ============================================================

:show_lan
for /f "usebackq delims=" %%A in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } | Select-Object -First 1).IPAddress"`) do set "LANIP=%%A"
if defined LANIP (
  echo   同 Wi-Fi 局域网地址: http://%LANIP%:8810
)
echo.
echo 关闭本窗口不会停止服务；要停服务请双击「一键停止_外网手机版.bat」。
pause
exit /b 0
