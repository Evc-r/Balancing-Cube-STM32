#include <Wire.h>
#include "Bus.h"
#include "Meter.h"

namespace {
constexpr uint8_t WHO = 0x00, PWR1 = 0x06, PWR2 = 0x07, STATUS = 0x1A;
constexpr uint8_t ACCEL_X_H = 0x2D, BANK = 0x7F, GYRO_CFG = 0x01, ACC_CFG = 0x14;
constexpr uint8_t DEVICE_ID = 0xEA;
uint8_t address = 0;
uint32_t sequence = 0;

bool readBytes(uint8_t reg, uint8_t *out, size_t count = 1) {
  return strcmp(bus::read(address, reg, out, count), "OK") == 0;
}

bool put(uint8_t reg, uint8_t value) {
  return HAL_I2C_Mem_Write(Wire.getHandle(), address << 1, reg, I2C_MEMADD_SIZE_8BIT,
                           &value, 1, 20) == HAL_OK;
}

void emit(const char *line) {
  if (Serial.dtr() && Serial.availableForWrite() >= int(strlen(line))) Serial.print(line);
}

bool fault(const char *stage, int detail) {
  char line[80];
  snprintf(line, sizeof line, "CUBE1,E,%s,%u,%d\n", stage, address, detail);
  emit(line);
  address = 0;
  return false;
}

bool startSensor() {
  if (!bus::begin()) return fault("NO_DEVICE", 0);
  uint8_t id = 0;
  address = 0x68;
  if (!readBytes(WHO, &id)) {
    address = 0x69;
    if (!readBytes(WHO, &id)) {
      address = 0;
      return fault("NO_DEVICE", 0);
    }
  }
  if (id != DEVICE_ID) return fault("WHO_AM_I", id);
  if (!put(PWR1, 0x80)) return fault("RESET", PWR1);
  delay(150);
  if (!put(PWR1, 1) || !put(PWR2, 0)) return fault("WAKE", PWR1);
  delay(50);
  if (!put(BANK, 0x20)) return fault("BANK", 2);
  const bool configured = put(ACC_CFG, 1) && put(GYRO_CFG, 1);
  if (!put(BANK, 0)) return fault("BANK", 0);
  if (!configured) return fault("CONFIG", 2);
  delay(100);
  return true;
}

bool sample() {
  uint8_t id, power[2], acc, gyro, status, raw[12];
  if (!readBytes(WHO, &id)) return fault("READ", WHO);
  if (id != DEVICE_ID) return fault("WHO_AM_I", id);
  if (!readBytes(PWR1, power, 2)) return fault("READ", PWR1);
  if (power[0] != 1 || power[1] != 0) return fault("POWER", (power[0] << 8) | power[1]);
  if (!put(BANK, 0x20)) return fault("BANK", 2);
  const bool readConfig = readBytes(ACC_CFG, &acc) && readBytes(GYRO_CFG, &gyro);
  if (!put(BANK, 0)) return fault("BANK", 0);
  if (!readConfig) return fault("READ_CONFIG", 2);
  if ((acc & 63) != 1 || (gyro & 63) != 1) return fault("CONFIG", (acc << 8) | gyro);

  // INT_STATUS_1 clears on read. Require an update after this poll.
  if (!readBytes(STATUS, &status)) return fault("READ", STATUS);
  const uint32_t start = millis();
  do {
    delay(1);
    if (!readBytes(STATUS, &status)) return fault("READ", STATUS);
    if (uint32_t(millis() - start) >= 50) return fault("NOT_READY", status);
  } while (!(status & 1));
  if (!readBytes(ACCEL_X_H, raw, sizeof raw)) return fault("READ", ACCEL_X_H);
  int axis[6];
  for (unsigned i = 0; i < 6; ++i) axis[i] = int16_t((raw[i*2] << 8) | raw[i*2+1]);
  char line[128];
  snprintf(line, sizeof line, "CUBE1,S,%lu,%lu,%u,%u,%u,%u,%u,%u,%d,%d,%d,%d,%d,%d\n",
           (unsigned long)sequence++, (unsigned long)millis(), address, id,
           power[0], power[1], acc, gyro, axis[0], axis[1], axis[2], axis[3], axis[4], axis[5]);
  emit(line);
  return true;
}
}

void setup() {
  meter::release();
  Serial.begin(115200);
  bus::inputs(INPUT);
  delay(200);
}

void loop() {
  const auto action = meter::service();
  if (action == meter::Action::Pulse) return;
  if (action == meter::Action::Pause) {
    delay(1);
    return;
  }
  if (action == meter::Action::Scan) {
    address = 0;
    bus::scan();
    delay(20);
    return;
  }
  if (!address && !startSensor()) {
    delay(500);
    return;
  }
  uint32_t before = millis();
  if (!sample()) {
    delay(500);
    return;
  }
  uint32_t elapsed = millis() - before;
  if (elapsed < 100) delay(100 - elapsed);
}
