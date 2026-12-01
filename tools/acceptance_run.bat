@echo off
rem ===========================================================================
rem  Kiem thu nghiem thu FFI: unittest + smoke GUI + thu thap that 1 profile.
rem  Dung: nhay dup file nay, hoac: tools\acceptance_run.bat "<url profile>"
rem  Ket qua: logs\acceptance-<thoi diem>.txt va exports\ffi-report-*.json
rem ===========================================================================
setlocal EnableExtensions
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0.."

set "URL=%~1"
if "%URL%"=="" if exist "logs\target_url.txt" set /p URL=<"logs\target_url.txt"
if "%URL%"=="" set "URL=https://www.facebook.com/bv.tuann.169648/friends_all"
set "PY=.venv\Scripts\python.exe"
if not exist "logs" mkdir "logs"
for /f "usebackq delims=" %%T in (`powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"`) do set "STAMP=%%T"
set "LOG=logs\acceptance-%STAMP%.txt"
del /q "logs\acceptance-done.flag" 2>nul

echo Dang chay kiem thu... log: %LOG%
echo ==== ACCEPTANCE %STAMP% ==== > "%LOG%"
echo URL: %URL% >> "%LOG%"

if not exist "%PY%" (
    echo LOI: chua co .venv - chay install.bat truoc >> "%LOG%"
    goto done
)

echo. >> "%LOG%"
echo ==== [1/4] UNITTEST ==== >> "%LOG%"
"%PY%" -m unittest discover -s tests -p "test_*.py" >> "%LOG%" 2>&1
echo unittest_exit=%errorlevel% >> "%LOG%"

echo. >> "%LOG%"
echo ==== [2/4] SMOKE GUI ==== >> "%LOG%"
"%PY%" tests\smoke_gui.py >> "%LOG%" 2>&1
echo smoke_exit=%errorlevel% >> "%LOG%"

echo. >> "%LOG%"
echo ==== [3/4] PHIEN DANG NHAP ==== >> "%LOG%"
set "SESSION=.auth\facebook.json"
if not exist "%SESSION%" set "SESSION=%LOCALAPPDATA%\Temp\opencode\ffi-chrome"
"%PY%" -c "import sys; from collectors import chrome_profile as c; s,h=c.load_session(sys.argv[1]); print('session', sys.argv[1], h); sys.exit(0 if h.get('has_login') else 1)" "%SESSION%" >> "%LOG%" 2>&1
if errorlevel 1 (
    echo Chua co phien hop le - mo Chrome de dang nhap... >> "%LOG%"
    echo Chua co phien hop le: HAY DANG NHAP FACEBOOK trong cua so Chrome vua mo.
    "%PY%" main.py --login --login-timeout 300 >> "%LOG%" 2>&1
    set "SESSION=.auth\facebook.json"
)

echo. >> "%LOG%"
echo ==== [4/4] THU THAP THAT (enrich=0, headless) ==== >> "%LOG%"
echo start=%time% >> "%LOG%"
"%PY%" -m ffi.pipeline --chrome-copy "%SESSION%" --url "%URL%" --limit 5000 --enrich 0 --headless >> "%LOG%" 2>&1
echo collect_exit=%errorlevel% >> "%LOG%"
echo end=%time% >> "%LOG%"

:done
echo ==== DONE ==== >> "%LOG%"
echo %LOG% > "logs\acceptance-done.flag"
echo Xong. Ket qua: %LOG%
timeout /t 8 >nul
endlocal
