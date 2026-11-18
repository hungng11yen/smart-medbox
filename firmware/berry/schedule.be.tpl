# schedule.be – lịch dự phòng của hộp thuốc
# File MẪU: Gateway (ota.build_schedule_script) thay {{VER}} và {{ROWS}} rồi đẩy xuống hộp.
# Mục đích: hộp tự nhắc nếu 2 phút sau giờ hẹn vẫn chưa nhận Event remind từ cloud.
#
# Người phụ trách: TV1. Xem mục 3.4 của bản đặc tả kỹ thuật.

import string

var SCHEDULE_VER = "{{VER}}"
var SCHEDULE = [
  {{ROWS}}
]
var last_remind = 0

# TODO(TV1): on_remind(value)
#   Gắn vào Event#remind bằng tasmota.add_rule, cập nhật last_remind = tasmota.rtc()['local']

# TODO(TV1): fallback(track)
#   Nếu quá 300 giây kể từ last_remind: gọi "Event remind=<track>"
#   và publish {"type":"local_remind","track":<track>} lên medbox/medbox01/event

# TODO(TV1): make_cb(track)
#   Trả về 1 hàm gọi fallback(track) (tránh lỗi closure trong vòng lặp)

# TODO(TV1): load_schedule()
#   Với mỗi liều: remove_cron("dose_<slot>"), add_cron lúc giờ hẹn + 2 phút
#   Cuối cùng publish {"scheduleVer": SCHEDULE_VER} lên medbox/medbox01/attr

# load_schedule()
