@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "VENV_PY=%~dp0.venv\Scripts\python.exe"
set "DO_PAUSE=1"
if /i "%~1"=="--no-pause" set "DO_PAUSE=0"

echo ============================================
echo  Facebook Friend Intelligence - installer
echo ============================================
echo.

rem ---------- 1. tim Python 3.10+ ----------
set "BASE_PY="
call :try_py 3.13
if not defined BASE_PY call :try_py 3.12
if not defined BASE_PY call :try_py 3.11
if not defined BASE_PY call :try_py 3.10
if not defined BASE_PY (
    python -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
    if not errorlevel 1 set "BASE_PY=python"
)
if not defined BASE_PY (
    echo ERROR: Khong tim thay Python 3.10 tro len.
    echo Tai Python tai https://www.python.org/downloads/windows/ roi chay lai.
    goto failed
)
echo [1/6] Python: %BASE_PY%

rem ---------- 2. tao / sua .venv ----------
set "NEED_VENV=1"
if exist "%VENV_PY%" (
    "%VENV_PY%" -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
    if not errorlevel 1 set "NEED_VENV=0"
)
if "%NEED_VENV%"=="1" (
    if exist ".venv" (
        echo [2/6] .venv hien co bi loi - dang tao lai...
        rmdir /s /q ".venv"
        if exist ".venv" (
            echo ERROR: Khong xoa duoc .venv. Hay dong cac tien trinh dang dung no.
            goto failed
        )
    ) else (
        echo [2/6] Dang tao virtual environment .venv...
    )
    %BASE_PY% -m venv .venv
    if errorlevel 1 goto failed
)
if not exist "%VENV_PY%" (
    echo ERROR: Khong tao duoc .venv.
    goto failed
)
echo [2/6] Virtual environment: OK

rem ---------- 3. cap nhat pip ----------
echo [3/6] Cap nhat pip...
"%VENV_PY%" -m pip install --upgrade pip setuptools wheel --disable-pip-version-check
if errorlevel 1 echo WARNING: Khong nang cap duoc pip, tiep tuc voi ban hien co.

rem ---------- 4. cai thu vien ----------
echo [4/6] Dang cai thu vien tu requirements.txt...
"%VENV_PY%" -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 (
    echo WARNING: Lan dau that bai, thu lai khong dung cache...
    "%VENV_PY%" -m pip install -r requirements.txt --disable-pip-version-check --no-cache-dir
)
if errorlevel 1 (
    echo ERROR: Khong cai duoc thu vien. Kiem tra ket noi mang roi chay lai.
    goto failed
)
"%VENV_PY%" -c "import PySide6, playwright, cryptography, openpyxl"
if errorlevel 1 (
    echo ERROR: Thu vien da cai nhung khong import duoc.
    goto failed
)
echo [4/6] Thu vien: OK

rem ---------- 5. Playwright chromium ----------
echo [5/6] Cai Playwright Chromium engine...
set "BROWSER_OK=1"
"%VENV_PY%" -m playwright install chromium
if errorlevel 1 (
    set "BROWSER_OK=0"
    echo WARNING: Chua cai duoc Chromium engine. Giao dien van chay,
    echo          nhung thu thap headless se loi. Chay lai lenh sau khi co mang:
    echo          .venv\Scripts\python.exe -m playwright install chromium
)

rem ---------- 6. phien Chrome (tuy chon) ----------
echo [6/6] Sao chep phien Chrome de thu thap (tuy chon)...
set "PROFILE_OK=1"
"%VENV_PY%" -m ffi.copy_chrome
if errorlevel 1 (
    set "PROFILE_OK=0"
    echo.
    echo WARNING: Chua tao duoc ban sao phien Chrome.
    echo          - Dang nhap Facebook tren Chrome profile "Default" truoc.
    echo          - Dong hoan toan Chrome roi chay lai install.bat.
    echo          - Hoac chuot phai install.bat - Run as administrator.
    echo          Giao dien van cai dat xong; phan Thu thap se can phien nay.
)

echo.
echo ============================================
echo  Cai dat xong.
if "%BROWSER_OK%"=="0" echo  [!] Chromium engine: CHUA CAI (xem canh bao o tren)
if "%PROFILE_OK%"=="0" echo  [!] Phien Chrome: CHUA SAO CHEP (xem canh bao o tren)
echo  Mo bang: run.bat
echo ============================================
if "%DO_PAUSE%"=="1" pause
exit /b 0

:try_py
py -%1 -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if errorlevel 1 exit /b 1
set "BASE_PY=py -%1"
exit /b 0

:failed
echo.
echo Cai dat THAT BAI. Xem thong bao loi o tren.
if "%DO_PAUSE%"=="1" pause
exit /b 1
