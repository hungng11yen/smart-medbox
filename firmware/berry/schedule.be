# schedule.be – lịch dự phòng của hộp thuốc
# Bản mặc định nạp sẵn vào hộp (lịch 07:00, 12:00, 19:00). Gateway sẽ thay bằng bản sinh từ schedule.be.tpl.
# Ba lớp nhắc: CoreIOT nhắc lúc T -> Gateway nhắc lúc T+2 nếu mất CoreIOT -> hộp tự nhắc lúc T+3
# nếu từ T tới giờ chưa nhận lệnh "Event remind" nào và nắp chưa mở (vd tắt cả PC Gateway).
#
# Người phụ trách: TV1.

# ==============================================================================
# SMART MEDBOX - SCHEDULE TEMPLATE FOR PC GATEWAY (ota.py)
# Khong sua 2 cho giu cho VER va ROWS o cac dong code ben duoi
# ==============================================================================
import global
import json
import string

var SCHED_VER = "default-v1"
var DEFAULT_SLOTS = [
  {"slot": "morning", "h": 7, "m": 0, "track": 1},
  {"slot": "noon", "h": 12, "m": 0, "track": 2},
  {"slot": "evening", "h": 19, "m": 0, "track": 3}
]
var GRACE_SEC = 180        # hộp chỉ tự nhắc nếu sau 3 phút chưa có ai nhắc
var SNOOZE_DEFAULT = 600   # nhắc lại sau 10 phút (khớp remindEveryMin mặc định)

# Go bo driver, lenh va rule cu neu Gateway goi Br load("/schedule.be") khi dang chay
if global.contains("med_sched") && global.med_sched != nil
  tasmota.remove_driver(global.med_sched)
  tasmota.remove_cmd("MedSched")
  tasmota.remove_rule("Switch1#State=1")
  tasmota.remove_rule("Event#remind")
end

class MedScheduler
  var ver
  var topic
  var slots
  var snooze_sec
  var max_reminds
  var pending
  var remind_count
  var next_snooze_ts
  var active_slot
  var last_min_key
  var ver_sent
  var wifi_ticks
  var due_ts        # thời điểm hộp sẽ tự nhắc (T + GRACE_SEC), 0 = không chờ
  var due_track
  var due_slot
  var slot_ts       # thời điểm T của liều đang chờ
  var cloud_ts      # lần cuối nhận "Event remind" từ CoreIOT/Gateway
  var lid_ts        # lần cuối mở nắp
  var own_ts        # lần cuối hộp tự phát "Event remind"

  def init()
    self.ver = SCHED_VER
    var t_res = tasmota.cmd("Topic")
    self.topic = (type(t_res) == "instance" && t_res.contains("Topic")) ? str(t_res["Topic"]) : "medbox01"
    self.slots = DEFAULT_SLOTS
    self.snooze_sec = SNOOZE_DEFAULT
    self.max_reminds = 3
    self.pending = false
    self.remind_count = 0
    self.next_snooze_ts = 0
    self.active_slot = ""
    self.last_min_key = ""
    self.ver_sent = false
    self.wifi_ticks = 0
    self.due_ts = 0
    self.due_track = 1
    self.due_slot = ""
    self.slot_ts = 0
    self.cloud_ts = 0
    self.lid_ts = 0
    self.own_ts = 0

    self.load_config()
    tasmota.add_rule("Switch1#State=1", / v, t, m -> self.on_lid_opened())
    tasmota.add_rule("Event#remind", / v, t, m -> self.on_remind_event())

    if tasmota.wifi().find("up", false)
      self.report_ver()
      self.ver_sent = true
    end
  end

  def now()
    return tasmota.rtc()["local"]
  end

  def report_ver()
    tasmota.cmd('Publish medbox/' + self.topic + '/attr {"scheduleVer":"' + str(self.ver) + '"}')
  end

  def load_config()
    var loaded = nil
    try
      var f = open("/schedule.json", "r")
      loaded = json.load(f.read())
      f.close()
    except .. as e, m
      loaded = nil
    end

    if type(loaded) == "instance"
      if loaded.contains("snooze_sec") && int(loaded["snooze_sec"]) >= 60
        self.snooze_sec = int(loaded["snooze_sec"])
      end
      if loaded.find("ver", "") == self.ver && loaded.contains("slots")
        self.slots = loaded["slots"]
        tasmota.log("SCHED: Nap lich tu schedule.json (ver=" + str(self.ver) + ")", 2)
        return
      end
    end

    self.save_config()
    tasmota.log("SCHED: Ap dung lich moi tu script (ver=" + str(self.ver) + ")", 2)
  end

  def save_config()
    var cfg = {
      "ver": self.ver,
      "snooze_sec": self.snooze_sec,
      "slots": self.slots
    }
    var f = open("/schedule.json", "w")
    f.write(json.dump(cfg))
    f.close()
  end

  # Có "Event remind" không do hộp tự phát => CoreIOT hoặc Gateway đã nhắc
  def on_remind_event()
    var t = self.now()
    if t - self.own_ts > 1
      self.cloud_ts = t
    end
  end

  def on_lid_opened()
    self.lid_ts = self.now()
    if self.pending
      self.pending = false
      self.remind_count = 0
      tasmota.log("SCHED: Da xac nhan mo nap, tat nhac lai", 2)
    end
  end

  def fire(track)
    self.own_ts = self.now()
    tasmota.cmd("Event remind=" + str(track))
  end

  def trigger_remind(track, slot, is_test)
    var now_ts = self.now()
    self.pending = true
    self.remind_count = 1
    self.active_slot = str(slot)
    self.next_snooze_ts = now_ts + self.snooze_sec

    tasmota.log("SCHED: Hop tu nhac [" + self.active_slot + "] -> Track " + str(track), 2)
    self.fire(track)
    if !is_test
      tasmota.cmd('Publish medbox/' + self.topic + '/event {"type":"local_remind","slot":"' + self.active_slot + '","track":' + str(track) + '}')
    end
  end

  def every_second()
    if !self.ver_sent && tasmota.wifi().find("up", false)
      self.wifi_ticks += 1
      if self.wifi_ticks >= 3
        self.report_ver()
        self.ver_sent = true
      end
    end

    var now_ts = self.now()
    if now_ts < 1700000000
      return
    end

    # Hết thời gian chờ T+3: chỉ tự nhắc nếu chưa ai nhắc và nắp chưa mở
    if self.due_ts > 0 && now_ts >= self.due_ts
      self.due_ts = 0
      if self.cloud_ts >= self.slot_ts || self.lid_ts >= self.slot_ts
        tasmota.log("SCHED: Da co nhac tu CoreIOT/Gateway hoac da mo nap, bo qua [" + self.due_slot + "]", 2)
      else
        self.trigger_remind(self.due_track, self.due_slot, false)
      end
    end

    if self.pending && now_ts >= self.next_snooze_ts
      if self.remind_count < self.max_reminds
        self.remind_count += 1
        self.next_snooze_ts = now_ts + self.snooze_sec
        tasmota.log("SCHED: Nhac lai lan " + str(self.remind_count) + " [" + self.active_slot + "]", 2)
        self.fire(4)
        tasmota.cmd('Publish medbox/' + self.topic + '/event {"type":"local_remind","slot":"' + self.active_slot + '","track":4,"attempt":' + str(self.remind_count) + '}')
      else
        self.pending = false
        self.remind_count = 0
        tasmota.log("SCHED: Het so lan nhac lai, bao bo lo lieu thuoc", 2)
        tasmota.cmd('Backlog Power1 0; Rule2 0; Publish medbox/' + self.topic + '/event {"type":"missed","slot":"' + self.active_slot + '"}')
      end
    end

    var tm = tasmota.time_dump(now_ts)
    var min_key = string.format("%04d-%02d-%02d %02d:%02d", tm["year"], tm["month"], tm["day"], tm["hour"], tm["min"])
    if min_key == self.last_min_key
      return
    end

    for s : self.slots
      if tm["hour"] == int(s["h"]) && tm["min"] == int(s["m"])
        self.last_min_key = min_key
        # Đến giờ T: chưa nhắc ngay, chờ GRACE_SEC để CoreIOT/Gateway nhắc trước
        self.slot_ts = now_ts
        self.due_ts = now_ts + GRACE_SEC
        self.due_track = int(s["track"])
        self.due_slot = str(s.find("slot", "dose"))
        tasmota.log("SCHED: Den gio [" + self.due_slot + "], cho " + str(GRACE_SEC) + "s truoc khi tu nhac", 2)
        break
      end
    end
  end

  def handle_cmd(cmd, idx, payload, payload_json)
    var p = payload != nil ? string.replace(str(payload), " ", "") : ""
    if size(p) == 0
      var info = {
        "Ver": self.ver,
        "GraceSec": GRACE_SEC,
        "SnoozeSec": self.snooze_sec,
        "Pending": self.pending,
        "WaitingSec": self.due_ts > 0 ? self.due_ts - self.now() : 0,
        "Slots": self.slots
      }
      tasmota.resp_cmnd(json.dump(info))
      return
    end

    if string.toupper(p) == "TEST"
      self.trigger_remind(1, "test", true)
      tasmota.resp_cmnd('{"MedSched":"TestTriggered","Track":1}')
      return
    end

    var parts = string.split(p, ",")
    if size(parts) != 3
      tasmota.resp_cmnd_error()
      return
    end

    var names = ["morning", "noon", "evening"]
    var updated = []
    for i : 0..2
      var hm = string.split(parts[i], ":")
      if size(hm) != 2
        tasmota.resp_cmnd_error()
        return
      end
      var h = int(hm[0])
      var m = int(hm[1])
      if h < 0 || h > 23 || m < 0 || m > 59
        tasmota.resp_cmnd_error()
        return
      end
      updated.push({"slot": names[i], "h": h, "m": m, "track": i + 1})
    end

    self.slots = updated
    self.save_config()
    tasmota.resp_cmnd(json.dump({"MedSched": "Updated", "Slots": self.slots}))
  end
end

global.med_sched = MedScheduler()
tasmota.add_driver(global.med_sched)
tasmota.add_cmd("MedSched", / cmd, idx, payload, payload_json -> global.med_sched.handle_cmd(cmd, idx, payload, payload_json))
