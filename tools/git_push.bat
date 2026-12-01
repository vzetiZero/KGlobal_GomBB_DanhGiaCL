@echo off
rem ===========================================================================
rem  Commit + push moi thay doi len GitHub bang git da dang nhap tren may nay.
rem  Thong diep commit doc tu logs\commit_msg.txt (khong bi commit).
rem  Day len nhanh rieng claude/updates; gop vao main bang Pull Request.
rem  Chot an toan: huy neu .auth/ hoac vilao.key lot vao danh sach commit.
rem ===========================================================================
setlocal EnableExtensions
chcp 65001 >nul 2>&1
cd /d "%~dp0.."

set "BRANCH=claude/updates"
if not exist "logs" mkdir "logs"
for /f "usebackq delims=" %%T in (`powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"`) do set "STAMP=%%T"
set "LOG=logs\git-push-%STAMP%.txt"
del /q "logs\git-done.flag" 2>nul

echo ==== GIT PUSH %STAMP% ==== > "%LOG%"
where git >> "%LOG%" 2>&1 || (echo LOI: khong tim thay git >> "%LOG%" & goto done)
git --version >> "%LOG%" 2>&1

if not exist "logs\commit_msg.txt" (
    echo LOI: thieu logs\commit_msg.txt >> "%LOG%"
    goto done
)

rem --- chuyen sang nhanh lam viec (giu nguyen thay doi chua commit) ---
git rev-parse --verify --quiet "%BRANCH%" >nul 2>&1
if errorlevel 1 (
    git checkout -b "%BRANCH%" >> "%LOG%" 2>&1
) else (
    git checkout "%BRANCH%" >> "%LOG%" 2>&1
)
echo branch: >> "%LOG%"
git rev-parse --abbrev-ref HEAD >> "%LOG%" 2>&1

rem --- danh tinh commit cho repo nay (chi dat khi chua co) ---
git config user.email >nul 2>&1 || git config user.email "vzetiZero@users.noreply.github.com"
git config user.name >nul 2>&1 || git config user.name "vzetiZero"
echo identity: >> "%LOG%"
git config user.name >> "%LOG%" 2>&1
git config user.email >> "%LOG%" 2>&1

git add -A >> "%LOG%" 2>&1

rem --- chot an toan: khong bao gio commit phien dang nhap / API key ---
git diff --cached --name-only > "logs\staged.txt" 2>&1
findstr /i /r "^\.auth/ vilao\.key Local.State /Cookies$" "logs\staged.txt" >nul
if not errorlevel 1 (
    echo LOI AN TOAN: phat hien tep bi mat trong danh sach commit - HUY >> "%LOG%"
    type "logs\staged.txt" >> "%LOG%"
    git reset >> "%LOG%" 2>&1
    goto done
)
echo --- tep se commit: >> "%LOG%"
type "logs\staged.txt" >> "%LOG%"

git commit -F "logs\commit_msg.txt" >> "%LOG%" 2>&1
echo commit_exit=%errorlevel% >> "%LOG%"
git push -u origin "%BRANCH%" >> "%LOG%" 2>&1
echo push_exit=%errorlevel% >> "%LOG%"
git log --oneline -3 >> "%LOG%" 2>&1

:done
echo ==== DONE ==== >> "%LOG%"
echo %LOG% > "logs\git-done.flag"
echo Xong. Ket qua: %LOG%
timeout /t 6 >nul
endlocal
