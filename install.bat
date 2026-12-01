@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "VENV_PY=%~dp0.venv\Scripts\python.exe"
set "DO_PAUSE=1"
set "DO_LOGIN=ask"

rem Tuy chon: --no-pause (chay tu script khac), --login (dang nhap luon),
rem           --no-login (khong hoi dang nhap)
:parse_args
if "%~1"=="" goto args_done
if /i "%~1"=="--no-pause" set "DO_PAUSE=0"
if /i "%~1"=="--login" set "DO_LOGIN=yes"
if /i "%~1"=="--no-login" set "DO_LOGIN=no"
shift
goto parse_args
:args_done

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
    echo Nho tich "Add python.exe to PATH" khi cai dat.
    goto failed
)
echo [1/7] Python: %BASE_PY%

rem ---------- 2. tao / sua .venv ----------
set "NEED_VENV=1"
if exist "%VENV_PY%" (
    "%VENV_PY%" -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
    if not errorlevel 1 set "NEED_VENV=0"
)
if "%NEED_VENV%"=="1" (
    if exist ".venv" (
        echo [2/7] .venv hien co bi loi - dang tao lai...
        rmdir /s /q ".venv"
        if exist ".venv" (
            echo ERROR: Khong xoa duoc .venv. Hay dong cac tien trinh dang dung no.
            goto failed
        )
    ) else (
        echo [2/7] Dang tao virtual environment .venv...
    )
    %BASE_PY% -m venv .venv
    if errorlevel 1 (
        echo ERROR: Khong tao duoc .venv. Thu cai lai Python ban day du tu python.org.
        goto failed
    )
)
if not exist "%VENV_PY%" (
    echo ERROR: Khong tao duoc .venv.
    goto failed
)
echo [2/7] Virtual environment: OK

rem ---------- 3. cap nhat pip ----------
echo [3/7] Cap nhat pip...
"%VENV_PY%" -m pip install --upgrade pip setuptools wheel --disable-pip-version-check
if errorlevel 1 echo WARNING: Khong nang cap duoc pip, tiep tuc voi ban hien co.

rem ---------- 4. cai thu vien ----------
echo [4/7] Dang cai thu vien tu requirements.txt...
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
echo [4/7] Thu vien: OK

rem ---------- 5. Playwright chromium ----------
echo [5/7] Cai Playwright Chromium engine...
set "BROWSER_OK=1"
"%VENV_PY%" -m playwright install chromium
if errorlevel 1 (
    set "BROWSER_OK=0"
    echo WARNING: Chua cai duoc Chromium engine. Giao dien van chay va thu thap
    echo          dung Chrome that, nhung script chan doan can engine nay.
    echo          Chay lai lenh sau khi co mang:
    echo          .venv\Scripts\python.exe -m playwright install chromium
)

rem ---------- 6. phien Facebook ----------
rem Khong con bat buoc shadow copy (VSS). Thu tu: tep phien co san -> Chrome
rem dang dang nhap tren may nay -> de nguoi dung dang nhap o buoc 7.
echo [6/7] Kiem tra phien dang nhap Facebook...
set "SESSION_OK=0"
"%VENV_PY%" -m ffi.login --check >nul 2>&1
if not errorlevel 1 set "SESSION_OK=1"
if "%SESSION_OK%"=="1" (
    echo [6/7] Phien Facebook: OK - dung tep .auth\facebook.json co san
) else (
    echo        Chua co phien hop le, thu doc tu Chrome dang dang nhap...
    "%VENV_PY%" -m ffi.login --from-chrome
    if not errorlevel 1 (
        set "SESSION_OK=1"
        echo [6/7] Phien Facebook: OK - da nhap tu Chrome cua may nay
    ) else (
        echo [6/7] Phien Facebook: CHUA CO
        echo        - Chrome phai dang dang nhap Facebook va da dong hoan toan, hoac
        echo        - chay login.bat de dang nhap trong cua so Chrome rieng.
    )
)

rem ---------- 7. dang nhap ngay (tuy chon) ----------
if "%SESSION_OK%"=="0" (
    if /i "%DO_LOGIN%"=="ask" if "%DO_PAUSE%"=="1" (
        echo.
        choice /c YN /n /m "Mo Chrome de dang nhap Facebook ngay bay gio? [Y/N] "
        set "ANSWER=!errorlevel!"
        if "!ANSWER!"=="1" (
            set "DO_LOGIN=yes"
        ) else (
            set "DO_LOGIN=no"
        )
    )
)
if /i "%DO_LOGIN%"=="yes" if "%SESSION_OK%"=="0" (
    echo [7/7] Mo Chrome de dang nhap Facebook...
    "%VENV_PY%" -m ffi.login --force
    if not errorlevel 1 set "SESSION_OK=1"
)
if "%SESSION_OK%"=="1" (
    echo [7/7] Phien dang nhap: SAN SANG
) else (
    echo [7/7] Phien dang nhap: CHUA CO - chay login.bat truoc khi thu thap
)

echo.
echo ============================================
echo  Cai dat xong.
if "%BROWSER_OK%"=="0" echo  [CANH BAO] Chromium engine: CHUA CAI (xem canh bao o tren)
if "%SESSION_OK%"=="0" (
    echo  [CANH BAO] Phien Facebook: CHUA CO
    echo      Chay: login.bat
    echo      Hoac chep .auth\facebook.json tu may da dang nhap sang thu muc nay.
)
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
