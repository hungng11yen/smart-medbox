@echo off
REM Mo cong cho Smart MedBox tren Windows Firewall. Chuot phai -> Run as administrator.
netsh advfirewall firewall add rule name="MedBox MQTT 1883" dir=in action=allow protocol=TCP localport=1883 profile=private
netsh advfirewall firewall add rule name="MedBox UI 5000"   dir=in action=allow protocol=TCP localport=5000 profile=private
netsh advfirewall firewall add rule name="MedBox OTA 8000"  dir=in action=allow protocol=TCP localport=8000 profile=private
echo Da mo cong 1883, 5000, 8000 cho mang Private.
pause
