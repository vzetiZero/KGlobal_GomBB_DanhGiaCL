@echo off
setlocal
cd /d "%~dp0"
set "SESSION=%~dp0.auth\facebook.json"

if not exist ".venv\Scripts\python.exe" (
    echo Run install.bat first.
    pause
    exit /b 1
)

echo [1/3] Checking Facebook session...
if not exist "%SESSION%" (
    echo     No session file. Opening Chrome so you can log in...
    ".venv\Scripts\python.exe" main.py --login --auto
    if errorlevel 1 (
        echo Could not create .auth\facebook.json. Run login.bat, then try again.
        pause
        exit /b 1
    )
)

echo [2/3] Collecting friends in headless Chrome (no window)...
".venv\Scripts\python.exe" -m ffi.pipeline --headless --ai --chrome-copy "%SESSION%" --url "https://www.facebook.com/profile.php?id=61594641522088" --limit 2000 --enrich all
if errorlevel 1 (
    echo Collection failed.
    pause
    exit /b 1
)
echo [3/3] Opening dashboard...
".venv\Scripts\python.exe" main.py
