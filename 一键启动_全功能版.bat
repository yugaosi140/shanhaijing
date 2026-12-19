@echo off
chcp 65001 >nul
setlocal
for %%I in ("%~dp0.") do set "DIR=%%~fI"
cd /d "%DIR%"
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

set "HTTP_PROXY="
set "HTTPS_PROXY="
set "ALL_PROXY="
set "NO_PROXY=localhost,127.0.0.1,::1"
set "SHJ_ALLOW_UPSTREAM=1"
title 山海夜行 · 全功能单机版 (8810/8811)

echo [1/4] 清理端口 8810 / 8811 / 8820 / 8821 ...
for %%P in (8810 8811 8820 8821) do (
  for /f "tokens=5" %%I in ('netstat -ano ^| findstr /C:":%%P " ^| findstr LISTENING') do taskkill /F /PID %%I >nul 2>&1
)

echo [2/4] 启动全功能单机版 HTTP(8810) + WS(8811) ...
start "shj-center" /min "%PY%" -u "%DIR%\mockserver\mock_center.py"
start "shj-ws" /min "%PY%" -u "%DIR%\mockserver\mock_ws.py"

echo [3/4] 等待服务就绪 (8810 HTTP + 8811 WS) ...
set /a N=0
:wait
timeout /t 1 >nul
powershell -NoProfile -Command "$ok=$true; try{(Invoke-WebRequest -Uri 'http://127.0.0.1:8810/index_nav.html' -UseBasicParsing -TimeoutSec 2)|Out-Null}catch{$ok=$false}; try{$c=New-Object System.Net.Sockets.TcpClient('127.0.0.1',8811);$c.Close()}catch{$ok=$false}; if($ok){exit 0}else{exit 1}" >nul 2>&1
if %errorlevel%==0 goto ready
set /a N+=1
if %N% lss 20 goto wait
echo [X] 服务启动超时，请检查 Python 路径或端口占用。
pause
exit /b 1

:ready
echo [4/4] 打开浏览器 ...
start "" "http://127.0.0.1:8810/index_nav.html?yyplat=junhai&appFlag=1&uid=shjtest&autofight=0"
echo.
echo 已就绪（全功能单机版）：http://127.0.0.1:8810/index_nav.html?yyplat=junhai^&appFlag=1^&uid=shjtest^&autofight=0
echo 约 20-30 秒自动进入主城。
echo 关闭本窗口不会停服务；要停服务请双击「一键停止_全功能版.bat」。
timeout /t 5 >nul
exit /b 0
