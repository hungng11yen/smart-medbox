@echo off
REM Dung chung cho setup_mosquitto.bat va run_mosquitto.bat.
REM Dat MQBIN = noi cai Mosquitto, MQDIR = thu muc du lieu (cau hinh + mat khau).
REM Mac dinh MQDIR nam CANH thu muc smart-medbox, vi du:
REM   D:\...\BTL\smart-medbox\  ->  D:\...\BTL\medbox-mosquitto\
REM Nam ngoai repo nen khong bao gio len Git. Muon cho khac: truyen duong dan lam tham so.
set "MQBIN=C:\Program Files\mosquitto"
if "%~1"=="" goto :macdinh
set "MQDIR=%~f1"
goto :eof
:macdinh
for %%I in ("%~dp0..\..\..\..") do set "MQDIR=%%~fI\medbox-mosquitto"
goto :eof
