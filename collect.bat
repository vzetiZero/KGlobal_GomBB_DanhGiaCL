@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run install.bat first.
    pause
    exit /b 1
)
echo [1/3] Preparing Chrome profile copy...
".venv\Scripts\python.exe" -m ffi.copy_chrome
if errorlevel 1 (
    echo Could not read Chrome cookies. Close Chrome fully, then run install.bat again.
    pause
    exit /b 1
)
echo [2/3] Collecting friends in headless Chrome (no window)...
".venv\Scripts\python.exe" -m ffi.pipeline --headless --ai --chrome-copy "%LOCALAPPDATA%\Temp\opencode\ffi-chrome" --url "https://www.facebook.com/profile.php?id=61594641522088" --limit 2000 --enrich 40
if errorlevel 1 (
    echo Collection failed.
    pause
    exit /b 1
)
echo [3/3] Opening dashboard...
".venv\Scripts\python.exe" main.py
