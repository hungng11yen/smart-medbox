@echo off
REM Kiem tra nhanh truoc khi chay Gateway: test tu dong + kiem tra moi truong.
REM Chay khi Gateway DANG TAT. Ket qua luu trong thu muc test-results.
cd /d "%~dp0\..\.."
if not exist .venv\Scripts\python.exe (
  echo Chua co .venv. Xem Buoc 3 trong so tay.
  pause
  exit /b 1
)
echo ===== 1/2 Test tu dong (pytest) =====
.venv\Scripts\python.exe -m pytest -q
echo.
echo ===== 2/2 Kiem tra moi truong (selfcheck) =====
.venv\Scripts\python.exe tools\selfcheck.py %*
pause
