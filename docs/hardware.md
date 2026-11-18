# Phần cứng

## Danh sách linh kiện

| Linh kiện | SL | Nguồn | Ghi chú |
| --- | --- | --- | --- |
| YoloUNO (ESP32-S3, OhStem) | 1 | Có sẵn | Kiểm tra flash bằng `Status 4`; ≥ 4 MB là đủ cho OTA |
| DHT20 (I2C, Grove) | 1 | Có sẵn | Địa chỉ `0x38`, driver Tasmota `AHT2x` |
| LED D13, nút BOOT | – | Trên mạch | Không cần linh kiện rời |
| Công tắc hành trình KW12 | 1 | Mua thêm | COM–NO |
| DFPlayer Mini | 1 | Mua thêm | Cần thẻ microSD ≤ 32 GB, FAT32 |
| Loa 3 W, 4–8 Ω | 1 | Mua thêm | Nối SPK_1 / SPK_2 |
| Cáp USB-C + củ sạc 5 V | 1 | Có sẵn | Nguồn cho YoloUNO; DFPlayer lấy 5V từ mạch |

## Sơ đồ chân

| Chân YoloUNO | GPIO | Nối tới | Component Tasmota |
| --- | --- | --- | --- |
| Grove I2C – SDA | GPIO11 | DHT20 SDA | `I2C SDA` |
| Grove I2C – SCL | GPIO12 | DHT20 SCL | `I2C SCL` |
| D13 (LED trên mạch) | GPIO13 | LED | `Relay` 1 |
| Nút BOOT | GPIO0 | Nút | `Button` 1 |
| D__ _(điền)_ | GPIO__ | KW12 NO (COM về GND) | `Switch` 1 |
| D__ _(điền)_ | GPIO__ | DFPlayer RX | `MP3 Player` |
| 5V / GND | – | DFPlayer VCC / GND | – |

> TV1 tra số GPIO của 2 chân D trên sơ đồ chân YoloUNO ở [docs.ohstem.vn](https://docs.ohstem.vn) rồi điền vào bảng. Tránh GPIO19, 20 (USB) và GPIO35–37 (PSRAM).

## Ảnh lắp ráp

_(Thêm ảnh vào `docs/images/` và chèn ở đây.)_
