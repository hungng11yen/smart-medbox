@echo off
REM Chay Gateway Smart MedBox. Dat file nay trong thu muc gateway\deploy\windows.
cd /d "%~dp0\..\.."
if not exist .venv\Scripts\python.exe (
  echo Chua co moi truong .venv. Chay: python -m venv .venv ^&^& .venv\Scripts\pip install -e .
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m medbox_gateway --config config.yaml
pause
