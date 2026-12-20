# Quy trình làm việc nhóm

Tài liệu này quy định cách cả nhóm dùng Git để không ghi đè việc của nhau và luôn có một nhánh `main` chạy được.

## 1. Nhánh (branch)

`main` luôn ở trạng thái **chạy được**. Không ai commit thẳng vào `main`; mọi thay đổi đi qua Pull Request.

| Loại | Mẫu tên | Ví dụ |
| --- | --- | --- |
| Tính năng | `feat/<mảng>-<mô-tả>` | `feat/gateway-coreiot-link` |
| Sửa lỗi | `fix/<mảng>-<mô-tả>` | `fix/firmware-lid-inverted` |
| Tài liệu | `docs/<mô-tả>` | `docs/test-plan-results` |
| Cấu hình CoreIOT | `chore/coreiot-<mô-tả>` | `chore/coreiot-export-rulechain` |

`<mảng>` là một trong: `firmware`, `gateway`, `coreiot`, `audio`, `docs`.

## 2. Commit

Dùng chuẩn [Conventional Commits](https://www.conventionalcommits.org/):

```
<loại>(<mảng>): <mô tả ngắn, thì hiện tại>
```

Ví dụ:

```
feat(gateway): gửi telemetry qua v1/gateway/telemetry
fix(firmware): đảo SwitchMode1 để nắp mở = 1
docs(test-plan): ghi kết quả TC06–TC09
chore(coreiot): export MedBox Rule Chain v2
```

Loại hợp lệ: `feat`, `fix`, `docs`, `chore`, `refactor`, `test`.

## 3. Pull Request

1. Tạo nhánh từ `main` mới nhất: `git switch main && git pull && git switch -c feat/...`
2. Commit nhỏ, thường xuyên. Đẩy lên: `git push -u origin feat/...`
3. Mở PR vào `main`, điền đủ mẫu PR (checklist, ảnh minh chứng).
4. Ít nhất **1 thành viên khác** review và approve.
5. CI phải xanh (lint + test của `gateway/`).
6. Chọn **Squash and merge**, xoá nhánh sau khi merge.

## 4. Quy tắc bắt buộc

- **Không commit bí mật**: access token CoreIOT, mật khẩu MQTT, App Password Gmail. Chúng nằm trong `config.yaml` (đã có trong `.gitignore`); trên Git chỉ có `config.example.yaml`.
- **Xuất cấu hình CoreIOT sau mỗi thay đổi lớn** (RuleChain, Dashboard, device profile) vào `coreiot/` để có lịch sử và có thể khôi phục.
- **Không commit backup cấu hình Tasmota** (`*.dmp`): file chứa mật khẩu Wi-Fi và MQTT. Khi đổi GPIO hoặc Rules, cập nhật `firmware/tasmota/setup-commands.txt` và `firmware/README.md`.
- Mỗi thay đổi ảnh hưởng tới **giao thức** (topic, payload, tên RPC, khoá telemetry) phải cập nhật [`docs/mqtt-topics.md`](docs/mqtt-topics.md) trong cùng PR và báo cả nhóm.

## 5. Issue

- Mỗi việc cần làm là một issue (mẫu **Công việc**), gán người làm và label mảng; mã TC lấy từ [`docs/test-plan.md`](docs/test-plan.md).
- Lỗi phát hiện khi kiểm thử dùng mẫu **Bug report**, ghi rõ mã TC liên quan.
- Đóng issue bằng PR: ghi `Closes #12` trong mô tả PR.