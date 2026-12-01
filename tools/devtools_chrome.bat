@echo off
rem Mo Chrome co phien Facebook + cong debug 9222 cho chrome-devtools-mcp.
rem Dong cua so Chrome de ket thuc.
setlocal EnableExtensions
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
cd /d "%~dp0.."
set "URL=%~1"
if "%URL%"=="" if exist "logs\target_url.txt" set /p URL=<"logs\target_url.txt"
where npx >nul 2>&1 || echo CANH BAO: chua co Node.js/npx - cai Node LTS de chay chrome-devtools-mcp.
".venv\Scripts\python.exe" tools\devtools_chrome.py --url "%URL%" --port 9222
endlocal
