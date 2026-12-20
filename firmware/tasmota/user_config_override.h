/*
 * Smart MedBox – các driver cần bật cho Tasmota32-S3 (YoloUNO).
 * Dán phần dưới vào "Custom parameters" của TasmoCompiler.
 *
 * DHT20 được đọc bằng driver Berry firmware/berry/dht20.be (địa chỉ 0x38).
 * KHÔNG bật USE_AHT2x: driver C sẽ chiếm địa chỉ 0x38, dht20.be không đọc được
 * và SENSOR gửi khoá "AHT2X" thay vì "DHT20".
 */

#ifndef USE_I2C
#define USE_I2C
#endif

#ifdef USE_AHT2x
#undef USE_AHT2x
#endif

#ifndef USE_MP3_PLAYER
#define USE_MP3_PLAYER     // DFPlayer Mini
#endif

#ifndef USE_BERRY
#define USE_BERRY          // dht20.be, schedule.be
#endif