# Phần cứng

## Danh sách linh kiện

| Linh kiện | SL | Ghi chú |
| --- | --- | --- |
| YoloUNO (ESP32-S3, OhStem) | 1 | Flash ≥ 4 MB (`Status 4`) là đủ cho OTA |
| DHT20 (I2C, Grove) | 1 | Địa chỉ `0x38`, đọc bằng driver Berry `firmware/berry/dht20.be` |
| Công tắc hành trình KW12 | 1 | Nối COM–NO |
| DFPlayer Mini + thẻ microSD ≤ 32 GB (FAT32) | 1 | Chép 6 file theo thứ tự, xem `audio/README.md` |
| Loa 3 W, 4 Ω | 1 | Nối SPK_1 / SPK_2 của DFPlayer |
| Trở 1 kΩ, tụ 470 µF | 1 + 1 | Trở nối RX DFPlayer; tụ sát VCC–GND DFPlayer |
| Cáp USB-C + củ sạc 5 V ≥ 1 A | 1 | Nguồn cho YoloUNO; DFPlayer lấy 5 V từ mạch |

## Sơ đồ chân

| Chân YoloUNO | GPIO | Nối tới | Component Tasmota |
| --- | --- | --- | --- |
| SDA (Grove I2C) | GPIO11 | DHT20 SDA | `I2C SDA` |
| SCL (Grove I2C) | GPIO12 | DHT20 SCL | `I2C SCL` |
| D11 | GPIO38 | KW12 NO (COM về GND) | `Switch` 1 |
| D12 | GPIO47 | DFPlayer RX (qua trở 1 kΩ) | `MP3 Player` |
| D13 (LED trên mạch) | GPIO48 | LED | `Relay` 1 |
| 5V / GND | – | DFPlayer VCC / GND | – |

Bảng này khớp với [`firmware/README.md`](../firmware/README.md); đổi chân thì sửa cả hai file.

## Vỏ hộp

Vỏ làm từ fomex 3 mm theo bản vẽ hướng dẫn lắp ráp của nhóm: loa và đèn ở mặt trước, mạch YoloUNO ở góc sau-phải (cổng USB-C ra mặt sau), DFPlayer ngay sau ô bảo trì mặt sau để thay thẻ nhớ.

## Ảnh lắp ráp

_(Thêm ảnh vào `docs/images/` và chèn ở đây.)_