# CoreIOT

Người phụ trách: **TV3**. Thư mục này lưu **file JSON xuất từ CoreIOT** để có lịch sử thay đổi và dùng làm template khi thêm hộp mới (T11).

| Thư mục | Nội dung | Xuất từ |
| --- | --- | --- |
| `device-profiles/` | `medbox.json` – alarm rules HighTemp, HighHumidity, default rule chain | Profiles → Device profiles → Export |
| `rule-chains/` | `medbox-rule-chain.json` – nhắc, chờ, báo bỏ liều, email | Rule chains → Export |
| `dashboards/` | `medbox-gia-dinh.json` – lịch sử uống thuốc, nhiệt độ, điều khiển | Dashboards → Export |

## Thiết lập trên tenant mới

1. Tạo device `HomeGateway-01`, bật **Is gateway**, lấy access token cho `gateway/config.yaml`.
2. Import `device-profiles/medbox.json`.
3. Import `rule-chains/medbox-rule-chain.json`, gán làm default rule chain của profile `medbox`.
4. Import `dashboards/medbox-gia-dinh.json`, kiểm tra alias `Thiết bị`.
5. Gán shared attributes cho `MedBox-01`: `schedule`, `windowMin`, `remindEveryMin`, `tempMax`, `humMax`, `familyEmails`.
6. Trong node **Send email**: nhập SMTP Gmail + App Password (không lưu trong file JSON trên Git – xoá trước khi export hoặc thay bằng `<APP-PASSWORD>`).

## Quy tắc

- Export lại và commit sau **mỗi thay đổi lớn**, commit message dạng `chore(coreiot): ...`.
- Trước khi commit, kiểm tra file JSON **không chứa** access token, mật khẩu SMTP.
