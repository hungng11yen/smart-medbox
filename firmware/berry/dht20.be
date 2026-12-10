class DHT20Driver
  var wire
  var temp
  var hum
  var valid
  var tick

  def init()
    self.wire = tasmota.wire_scan(0x38)
    self.temp = 0.0
    self.hum = 0.0
    self.valid = false
    self.tick = 0
    if self.wire != nil
      self.check_calib()
      tasmota.log("DHT20: Khoi tao thanh cong tai 0x38", 2)
    else
      tasmota.log("DHT20: Khong tim thay cam bien 0x38", 2)
    end
  end

  def check_calib()
    self.wire._begin_transmission(0x38)
    self.wire._write(0x71)
    self.wire._end_transmission()
    if self.wire._request_from(0x38, 1) == 1
      var st = self.wire._read()
      if (st & 0x18) != 0x18
        for reg: [0x1B, 0x1C, 0x1E]
          self.wire._begin_transmission(0x38)
          self.wire._write(reg)
          self.wire._write(0x00)
          self.wire._write(0x00)
          self.wire._end_transmission()
        end
        tasmota.delay(10)
      end
    end
  end

  def crc8(buf)
    var crc = 0xFF
    for i: 0..5
      crc ^= buf[i]
      for b: 0..7
        if (crc & 0x80) != 0
          crc = ((crc << 1) ^ 0x31) & 0xFF
        else
          crc = (crc << 1) & 0xFF
        end
      end
    end
    return crc
  end

  def trigger()
    if self.wire == nil return end
    self.wire._begin_transmission(0x38)
    self.wire._write(0xAC)
    self.wire._write(0x33)
    self.wire._write(0x00)
    self.wire._end_transmission()
    tasmota.set_timer(100, def () self.read_data() end)
  end

  def read_data()
    if self.wire._request_from(0x38, 7) != 7 return end
    var buf = []
    for i: 0..6
      buf.push(self.wire._read())
    end
    if (buf[0] & 0x80) != 0 return end
    if self.crc8(buf) != buf[6]
      tasmota.log("DHT20: Loi CRC8", 3)
      return
    end
    var raw_hum = (buf[1] << 12) | (buf[2] << 4) | (buf[3] >> 4)
    var raw_temp = ((buf[3] & 0x0F) << 16) | (buf[4] << 8) | buf[5]
    self.hum = (raw_hum / 1048576.0) * 100.0
    self.temp = (raw_temp / 1048576.0) * 200.0 - 50.0
    self.valid = true
  end

  def every_second()
    self.tick = (self.tick + 1) % 2
    if self.tick == 0
      self.trigger()
    end
  end

  def web_sensor()
    if !self.valid return end
    import string
    var msg = string.format(
      "{s}DHT20 Temperature{m}%.1f &deg;C{e}" ..
      "{s}DHT20 Humidity{m}%.1f %%{e}",
      self.temp, self.hum
    )
    tasmota.web_send_decimal(msg)
  end

  def json_append()
    if !self.valid return end
    import string
    var msg = string.format(
      ",\"DHT20\":{\"Temperature\":%.1f,\"Humidity\":%.1f}",
      self.temp, self.hum
    )
    tasmota.response_append(msg)
  end
end

dht20 = DHT20Driver()
tasmota.add_driver(dht20)