@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo  FFI - Build ban di dong
echo ============================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Chua co .venv. Chay install.bat truoc.
    pause
    exit /b 1
)

echo [1/4] Cai PyInstaller...
".venv\Scripts\python.exe" -m pip install pyinstaller --quiet
if errorlevel 1 goto failed

echo [2/4] Build exe (onedir)...
".venv\Scripts\python.exe" build_exe.py
if errorlevel 1 goto failed

echo [3/4] Xuat phien Facebook di dong...
if not exist ".auth\facebook.json" (
    echo    Chua co .auth\facebook.json
    echo    Thu nhap tu Chrome dang dang nhap, neu khong se mo Chrome de dang nhap...
    ".venv\Scripts\python.exe" main.py --login --auto
    if errorlevel 1 (
        echo    [CANH BAO] Khong tao duoc phien.
        echo    Hay chay login.bat roi chay lai, hoac chep .auth\facebook.json
        echo    vao thu muc dist sau.
    )
)

echo [4/4] Dong goi thu muc di dong...
set "OUT=dist\FFI-Portable"
if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%OUT%"
xcopy /e /i /q "dist\FacebookFriendIntelligence" "%OUT%\app" >nul

if exist ".auth\facebook.json" (
    mkdir "%OUT%\app\.auth" 2>nul
    copy /y ".auth\facebook.json" "%OUT%\app\.auth\facebook.json" >nul
    echo    Da kem phien .auth\facebook.json
) else (
    echo    [CANH BAO] Khong co phien .auth - tool se khong thu thap duoc tren may moi.
)

if exist "%USERPROFILE%\.config\opencode\vilao.key" (
    copy /y "%USERPROFILE%\.config\opencode\vilao.key" "%OUT%\app\vilao.key" >nul
    echo    Da kem vilao.key
) else (
    echo    [CANH BAO] Khong tim thay vilao.key - chuc nang AI se khong chay.
)

copy /y "dist\README-PORTABLE.txt" "%OUT%\HUONG-DAN.txt" >nul 2>nul
copy /y "dist\KIEM-TRA.bat" "%OUT%\KIEM-TRA.bat" >nul 2>nul

rem Dang nhap lai tren may moi (khong can Python): exe --login mo Chrome that.
(
    echo @echo off
    echo cd /d "%%~dp0app"
    echo echo Mo Chrome de dang nhap Facebook. Dang nhap xong, cua so tu dong luu phien.
    echo "%%~dp0app\FacebookFriendIntelligence.exe" --login
    echo pause
) > "%OUT%\DANG-NHAP.bat"
echo    Da tao DANG-NHAP.bat

echo.
echo ============================================
echo  XONG: %OUT%
echo ============================================
echo.
echo Chep ca thu muc "%OUT%" sang may khac roi chay app\FacebookFriendIntelligence.exe
echo.
echo LUU Y BAO MAT:
echo  - Thu muc nay chua phien dang nhap Facebook va API key.
echo  - Khong gui qua email, chat, hay dua len GitHub.
echo  - File Local State / Cookies cua Chrome KHONG kem theo vi
echo    chung chi giai ma duoc tren may hien tai (DPAPI).
echo.
pause
exit /b 0

:failed
echo.
echo [LOI] Build that bai.
pause
exit /b 1
