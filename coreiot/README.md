# CoreIOT

Người phụ trách: Đặng Bá Khôi. Thư mục này lưu **file JSON xuất từ CoreIOT** để có lịch sử thay đổi và dùng làm template khi thêm hộp mới (T11).

| Thư mục | File | Nội dung |
| --- | --- | --- |
| `device-profiles/` | `medbox-device-profile.json` | Device profile `medbox`, gắn RuleChain mặc định |
| `alarm-rules/` | `high-temp-alarm-rule.json`, `high-humidity-alarm-rule.json` | Alarm HighTemp (so với `tempMax`), HighHumidity (so với `humMax`) |
| `rule-chains/` | `medbox-rule-chain.json` | Nhắc theo lịch, chờ `windowMin`, phát hiện bỏ liều, email, DeviceOffline |
| `dashboards/` | `medbox-family-dashboard.json` | Lịch sử uống thuốc, nhiệt độ, độ ẩm, cảnh báo, điều khiển |

## Thiết lập trên tenant mới

1. Tạo device `HomeGateway-01`, bật **Is gateway**, lấy access token cho `gateway/config.yaml` (không gửi token qua chat nhóm).
2. Import `rule-chains/medbox-rule-chain.json`.
3. Import `device-profiles/medbox-device-profile.json`, chọn RuleChain vừa import làm default rule chain.
4. Tạo 2 alarm rule theo `alarm-rules/` cho profile `medbox`.
5. Import `dashboards/medbox-family-dashboard.json`, kiểm tra alias trỏ tới `MedBox-01`.
6. Chạy Gateway: `MedBox-01` được **tự tạo** với profile `medbox`. Nếu thiết bị có sẵn với profile `default`, đổi sang `medbox`.
7. Gán shared attributes cho `MedBox-01`: `schedule`, `windowMin` (30), `remindEveryMin` (10), `tempMax` (30), `humMax` (75), `familyEmails`.
8. Trong node **Send email**: nhập Gmail + **App Password**. File trên Git để `REPLACE_WITH_GMAIL_APP_PASSWORD`; thay lại trước mỗi lần export.

## Việc còn thiếu trong RuleChain

Gateway gửi lịch sửa trên Web UI dạng client attribute `scheduleRequest`. Cần thêm nhánh: **Post attributes** có khoá `scheduleRequest` → kiểm tra hợp lệ → **Save attributes** vào `schedule` (Shared scope). Khi chưa có, lịch sửa tại nhà chỉ chạy trên hộp và Gateway, không thành lịch chính thức.

## OTA

Tạo gói: **Advanced features → OTA updates → + Add package**, chọn **Use external URL**, Device profile `medbox`; gán qua **Assigned firmware** của `MedBox-01`. Version phải khác bản hộp đang chạy. Tiến trình xem ở telemetry `fw_state`.

## Quy tắc

- Export lại và commit sau **mỗi thay đổi lớn**, commit message dạng `chore(coreiot): ...`.
- Trước khi commit, kiểm tra file JSON **không chứa** access token, mật khẩu SMTP.# CoreIOT

Người phụ trách: **TV3**. Thư mục này lưu **file JSON xuất từ CoreIOT** để có lịch sử thay đổi và dùng làm template khi thêm hộp mới (T11).

| Thư mục | File | Nội dung |
| --- | --- | --- |
| `device-profiles/` | `medbox-device-profile.json` | Device profile `medbox`, gắn RuleChain mặc định |
| `alarm-rules/` | `high-temp-alarm-rule.json`, `high-humidity-alarm-rule.json` | Alarm HighTemp (so với `tempMax`), HighHumidity (so với `humMax`) |
| `rule-chains/` | `medbox-rule-chain.json` | Nhắc theo lịch, chờ `windowMin`, phát hiện bỏ liều, email, DeviceOffline |
| `dashboards/` | `medbox-family-dashboard.json` | Lịch sử uống thuốc, nhiệt độ, độ ẩm, cảnh báo, điều khiển |

## Thiết lập trên tenant mới

1. Tạo device `HomeGateway-01`, bật **Is gateway**, lấy access token cho `gateway/config.yaml` (không gửi token qua chat nhóm).
2. Import `rule-chains/medbox-rule-chain.json`.
3. Import `device-profiles/medbox-device-profile.json`, chọn RuleChain vừa import làm default rule chain.
4. Tạo 2 alarm rule theo `alarm-rules/` cho profile `medbox`.
5. Import `dashboards/medbox-family-dashboard.json`, kiểm tra alias trỏ tới `MedBox-01`.
6. Chạy Gateway: `MedBox-01` được **tự tạo** với profile `medbox`. Nếu thiết bị có sẵn với profile `default`, đổi sang `medbox`.
7. Gán shared attributes cho `MedBox-01`: `schedule`, `windowMin` (30), `remindEveryMin` (10), `tempMax` (30), `humMax` (75), `familyEmails`.
8. Trong node **Send email**: nhập Gmail + **App Password**. File trên Git để `REPLACE_WITH_GMAIL_APP_PASSWORD`; thay lại trước mỗi lần export.

## Việc còn thiếu trong RuleChain

Gateway gửi lịch sửa trên Web UI dạng client attribute `scheduleRequest`. Cần thêm nhánh: **Post attributes** có khoá `scheduleRequest` → kiểm tra hợp lệ → **Save attributes** vào `schedule` (Shared scope). Khi chưa có, lịch sửa tại nhà chỉ chạy trên hộp và Gateway, không thành lịch chính thức.

## OTA

Tạo gói: **Advanced features → OTA updates → + Add package**, chọn **Use external URL**, Device profile `medbox`; gán qua **Assigned firmware** của `MedBox-01`. Version phải khác bản hộp đang chạy. Tiến trình xem ở telemetry `fw_state`.

## Quy tắc

- Export lại và commit sau **mỗi thay đổi lớn**, commit message dạng `chore(coreiot): ...`.
- Trước khi commit, kiểm tra file JSON **không chứa** access token, mật khẩu SMTP.