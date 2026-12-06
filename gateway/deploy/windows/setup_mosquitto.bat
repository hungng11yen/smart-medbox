@echo off
REM Cai dat Mosquitto cho Smart MedBox: tao thu muc du lieu, chep cau hinh, tao 2 tai khoan.
REM Nhay dup la chay, KHONG can quyen Administrator.
REM Mac dinh tao thu muc medbox-mosquitto canh thu muc smart-medbox.
REM Muon dat cho khac:  setup_mosquitto.bat "D:\duong\dan\khac"  (va run_mosquitto.bat cung duong dan do)
setlocal
call "%~dp0_mosquitto_paths.bat" %1
echo Thu muc du lieu Mosquitto: %MQDIR%
if not exist "%MQBIN%\mosquitto_passwd.exe" (
  echo [LOI] Khong thay "%MQBIN%\mosquitto_passwd.exe". Hay cai Mosquitto truoc.
  pause
  exit /b 1
)
if not exist "%MQDIR%" mkdir "%MQDIR%"
if not exist "%MQDIR%" (
  echo [LOI] Khong tao duoc thu muc %MQDIR%
  pause
  exit /b 1
)
copy /Y "%~dp0mosquitto.conf" "%MQDIR%\mosquitto.conf" >nul
>>"%MQDIR%\mosquitto.conf" echo password_file %MQDIR%\passwd
echo.
echo === Mat khau cho tai khoan gateway: go 2 lan, chu KHONG hien ra man hinh ===
"%MQBIN%\mosquitto_passwd.exe" -c "%MQDIR%\passwd" gateway
echo.
echo === Mat khau cho tai khoan medbox (hop thuoc): go 2 lan ===
"%MQBIN%\mosquitto_passwd.exe" "%MQDIR%\passwd" medbox
echo.
if exist "%MQDIR%\passwd" (echo [OK] Da tao %MQDIR%\passwd va %MQDIR%\mosquitto.conf) else (echo [LOI] Chua tao duoc file passwd)
dir /b "%MQDIR%"
echo Buoc tiep theo: nhay dup run_mosquitto.bat
pause
