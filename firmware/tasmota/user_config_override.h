/*
 * Smart MedBox – các driver cần bật cho Tasmota32-S3 (YoloUNO).
 * Dán phần dưới vào "Custom parameters" của TasmoCompiler.
 */

#ifndef USE_I2C
#define USE_I2C
#endif

#ifndef USE_AHT2x
#define USE_AHT2x          // DHT20 (tương thích AHT20, địa chỉ 0x38)
#endif

#ifndef USE_MP3_PLAYER
#define USE_MP3_PLAYER     // DFPlayer Mini
#endif

#ifndef USE_BERRY
#define USE_BERRY          // Script lịch dự phòng schedule.be
#endif
