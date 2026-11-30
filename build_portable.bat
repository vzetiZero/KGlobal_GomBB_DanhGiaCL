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
    echo    Dang xuat tu ban sao Chrome neu co...
    ".venv\Scripts\python.exe" -m ffi.export_auth --chrome-copy "%LOCALAPPDATA%\Temp\opencode\ffi-chrome"
    if errorlevel 1 (
        echo    [CANH BAO] Khong xuat duoc phien tu Chrome.
        echo    Hay dang nhap Facebook tren Chrome cua may nay roi chay lai,
        echo    hoac chep .auth\facebook.json vao thu muc dist sau.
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
