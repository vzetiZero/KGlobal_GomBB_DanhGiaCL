@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

if not exist ".venv\Scripts\python.exe" (
    echo Chua co .venv - hay chay install.bat truoc.
    pause
    exit /b 1
)

echo ============================================
echo  Dang nhap Facebook - luu phien di dong
echo ============================================
echo  Cua so Chrome se mo. Dang nhap Facebook trong do;
echo  cong cu tu phat hien va luu .auth\facebook.json.
echo.
echo  Tuy chon:
echo    login.bat --check        kiem tra phien hien co
echo    login.bat --from-chrome  nhap tu Chrome dang dung (dong Chrome truoc)
echo    login.bat --force        dang nhap lai
echo.

".venv\Scripts\python.exe" main.py --login %*
set "RC=%errorlevel%"
if "%~1"=="" if not "%RC%"=="0" pause
exit /b %RC%
