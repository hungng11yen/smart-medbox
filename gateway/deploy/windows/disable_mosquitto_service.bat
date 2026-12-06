@echo off
REM Tat dich vu Mosquitto mac dinh (doc cau hinh trong Program Files) de khong tranh cong 1883.
REM Chuot phai -> Run as administrator.
net stop mosquitto
sc config mosquitto start= disabled
echo Da tat va vo hieu hoa dich vu Mosquitto Broker. Tu nay dung run_mosquitto.bat.
pause
