# schedule.be – lịch dự phòng của hộp thuốc
# File MẪU: Gateway (ota.build_schedule_script) thay {{VER}} và {{ROWS}} rồi đẩy xuống hộp.
# Mục đích: hộp tự nhắc nếu 2 phút sau giờ hẹn vẫn chưa nhận Event remind từ cloud.
#
# Người phụ trách: TV1. Xem mục 3.4 của bản đặc tả kỹ thuật.

# ==============================================================================
# SMART MEDBOX - SCHEDULE TEMPLATE FOR PC GATEWAY (ota.py)
# Khong sua 2 placeholder {{VER}} va {{ROWS}} o cac dong code ben duoi
# ==============================================================================
import global
import json
import string

var SCHED_VER = "{{VER}}"
var DEFAULT_SLOTS = [
  {{ROWS}}
]

# Go bo driver, lenh va rule cu neu Gateway goi Br load("/schedule.be") khi dang chay
if global.contains("med_sched") && global.med_sched != nil
  tasmota.remove_driver(global.med_sched)
  tasmota.remove_cmd("MedSched")
  tasmota.remove_rule("Switch1#State=1")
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

  def init()
    self.ver = SCHED_VER
    var t_res = tasmota.cmd("Topic")
    self.topic = (type(t_res) == "instance" && t_res.contains("Topic")) ? str(t_res["Topic"]) : "medbox01"
    self.slots = DEFAULT_SLOTS
    self.snooze_sec = 300       # Giu nguyen placeholder cua .tpl neu file goc dang dung bien dong
    self.max_reminds = 3
    self.pending = false
    self.remind_count = 0
    self.next_snooze_ts = 0
    self.active_slot = ""
    self.last_min_key = ""
    self.ver_sent = false
    self.wifi_ticks = 0

    self.load_config()
    tasmota.add_rule("Switch1#State=1", / v, t, m -> self.on_lid_opened())

    if tasmota.wifi().find("up", false)
      self.report_ver()
      self.ver_sent = true
    end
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
      if loaded.contains("snooze_sec")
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

  def on_lid_opened()
    if self.pending
      self.pending = false
      self.remind_count = 0
      tasmota.log("SCHED: Da xac nhan mo nap, tat nhac lai", 2)
    end
  end

  def trigger_remind(track, slot, is_test)
    var rtc = tasmota.rtc()
    var now_ts = rtc["local"]
    self.pending = true
    self.remind_count = 1
    self.active_slot = str(slot)
    self.next_snooze_ts = now_ts + self.snooze_sec

    tasmota.log("SCHED: Den gio uong thuoc [" + self.active_slot + "] -> Track " + str(track), 2)
    tasmota.cmd("Event remind=" + str(track))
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

    var rtc = tasmota.rtc()
    var now_ts = rtc["local"]
    if now_ts < 1700000000
      return
    end

    if self.pending && now_ts >= self.next_snooze_ts
      if self.remind_count < self.max_reminds
        self.remind_count += 1
        self.next_snooze_ts = now_ts + self.snooze_sec
        tasmota.log("SCHED: Nhac lai lan " + str(self.remind_count) + " [" + self.active_slot + "]", 2)
        tasmota.cmd("Event remind=4")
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
        self.trigger_remind(int(s["track"]), s.find("slot", "dose"), false)
        break
      end
    end
  end

  def handle_cmd(cmd, idx, payload, payload_json)
    var p = payload != nil ? string.replace(str(payload), " ", "") : ""
    if size(p) == 0
      var info = {
        "Ver": self.ver,
        "SnoozeSec": self.snooze_sec,
        "Pending": self.pending,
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