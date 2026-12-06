@echo off
REM Chay Mosquitto voi cau hinh trong thu muc du lieu (mac dinh: medbox-mosquitto canh smart-medbox).
REM GIU CUA SO NAY MO trong luc dung. Neu luc setup da chon thu muc khac, truyen cung duong dan do.
setlocal
call "%~dp0_mosquitto_paths.bat" %1
if not exist "%MQDIR%\passwd" (
  echo [LOI] Chua co %MQDIR%\passwd. Nhay dup setup_mosquitto.bat truoc.
  pause
  exit /b 1
)
title Mosquitto MedBox - dung dong cua so nay
echo Thu muc du lieu: %MQDIR%
echo Dang chay Mosquitto. Thay dong "Opening ipv4 listen socket on port 1883" la thanh cong.
echo De tat: bam Ctrl+C hoac dong cua so.
echo.
"%MQBIN%\mosquitto.exe" -c "%MQDIR%\mosquitto.conf"
echo.
echo Mosquitto da dung. Neu co dong Error o tren, gui dong do de duoc huong dan.
pause
