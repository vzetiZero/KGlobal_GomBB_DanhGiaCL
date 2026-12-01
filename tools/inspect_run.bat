@echo off
rem Chan doan trang ban be: chup man hinh 3 bien the URL -> logs\inspect-*.png
setlocal EnableExtensions
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
cd /d "%~dp0.."
set "URL=%~1"
if "%URL%"=="" if exist "logs\target_url.txt" set /p URL=<"logs\target_url.txt"
if "%URL%"=="" set "URL=https://www.facebook.com/bv.tuann.169648/friends_all"
set "SESSION=.auth\facebook.json"
if not exist "%SESSION%" set "SESSION=%LOCALAPPDATA%\Temp\opencode\ffi-chrome"
if not exist "logs" mkdir "logs"
del /q "logs\inspect-done.flag" 2>nul
echo Dang chan doan trang ban be...
".venv\Scripts\python.exe" tools\diagnostics\inspect_friends_page.py "%SESSION%" "%URL%" > "logs\inspect-result.txt" 2>&1
echo done > "logs\inspect-done.flag"
timeout /t 5 >nul
endlocal
