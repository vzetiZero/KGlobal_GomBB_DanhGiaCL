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
echo    login.bat --open         MO CHROME THAT bang phien da luu de tu kiem tra;
echo                             bi dang xuat thi dang nhap lai ngay trong cua so do
echo    login.bat --verify       kiem tra that bang Chrome an (khong hien cua so)
echo    login.bat --check        chi xem tep co cookie (khong biet Facebook da huy phien)
echo    login.bat --from-chrome  nhap tu Chrome dang dung (dong Chrome truoc)
echo    login.bat --force        dang nhap lai
echo.

".venv\Scripts\python.exe" main.py --login %*
set "RC=%errorlevel%"
rem Giu cua so de doc ket qua khi chay bang nhay dup hoac voi --open/--verify.
set "HOLD="
if "%~1"=="" set "HOLD=1"
if /i "%~1"=="--open" set "HOLD=1"
if /i "%~1"=="--verify" set "HOLD=1"
if defined HOLD pause
exit /b %RC%
