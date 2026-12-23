#pragma once
#include <Wire.h>

namespace bus {
bool active = false;

uint8_t levels() {
  return (digitalRead(PB8) == HIGH ? 2 : 0) | (digitalRead(PB7) == HIGH ? 1 : 0);
}

uint8_t inputs(PinMode mode) {
  pinMode(PB8, mode);
  pinMode(PB7, mode);
  delayMicroseconds(100);
  return levels();
}

bool begin() {
  if (!active) {
    // Wire.begin() pulses SCL in push-pull mode if it sees SDA low.
    if (inputs(INPUT) != 3) return false;
    Wire.setSDA(PB7);
    Wire.setSCL(PB8);
    Wire.begin();
    active = true;
  }
  return true;
}

const char *read(uint8_t addr, uint8_t reg, uint8_t *out, size_t count) {
  if (!active) return "SKIPPED";
  auto *h = Wire.getHandle();
  auto result = HAL_I2C_Mem_Read(h, addr << 1, reg, I2C_MEMADD_SIZE_8BIT, out, count, 20);
  if (result == HAL_OK) return "OK";
  if (result == HAL_BUSY) return "BUSY";
  auto error = HAL_I2C_GetError(h);
  if (result == HAL_TIMEOUT || (error & HAL_I2C_ERROR_TIMEOUT)) return "TIMEOUT";
  return error == HAL_I2C_ERROR_AF ? "NACK" : "ERROR";
}

bool raiseClock() {
  digitalWrite(PB8, HIGH);
  uint32_t start = micros();
  while (digitalRead(PB8) == LOW) {
    if (uint32_t(micros() - start) >= 1000) return false;
  }
  delayMicroseconds(10);
  return true;
}

// Both pins are open drain. HIGH releases a line to the PCB pull-up.
const char *probe(uint8_t addr, bool &ack) {
  if (digitalRead(PB8) == LOW) return "SCL_LOW";
  if (digitalRead(PB7) == LOW) return "SDA_LOW";
  digitalWrite(PB7, LOW);
  delayMicroseconds(10);
  if (digitalRead(PB7) != LOW) return "DRIVE_FAIL";
  for (int bit = 7; bit >= -1; --bit) {
    digitalWrite(PB8, LOW);
    delayMicroseconds(5);
    if (digitalRead(PB8) != LOW) return "DRIVE_FAIL";
    bool release = bit < 0 || ((addr << 1) & (1u << bit));
    digitalWrite(PB7, release ? HIGH : LOW);
    delayMicroseconds(10);
    if (!raiseClock()) return "TIMEOUT";
    bool high = digitalRead(PB7) == HIGH;
    if (bit < 0) ack = !high;
    else if (high != release) return high ? "DRIVE_FAIL" : "DATA_LOW";
  }
  digitalWrite(PB8, LOW);
  delayMicroseconds(5);
  digitalWrite(PB7, LOW);
  delayMicroseconds(10);
  if (!raiseClock()) return "TIMEOUT";
  digitalWrite(PB7, HIGH);
  delayMicroseconds(10);
  return levels() == 3 ? "OK" : "DATA_LOW";
}

void scan() {
  const uint8_t pre = levels();
  const bool busy = active && __HAL_I2C_GET_FLAG(Wire.getHandle(), I2C_FLAG_BUSY);
  if (active) Wire.end();
  active = false;
  uint8_t freeLines = inputs(INPUT);
  uint8_t down = inputs(INPUT_PULLDOWN);
  uint8_t up = inputs(INPUT_PULLUP);
  delayMicroseconds(100);
  uint8_t idle = inputs(INPUT);
  uint8_t bits[14] = {};
  unsigned done = 0;
  const char *status = "OK";
  if (idle != 3 || freeLines != 3) {
    const uint8_t mask = idle & freeLines;
    status = mask == 0 ? "BOTH_LOW" : (mask == 1 ? "SCL_LOW" : "SDA_LOW");
  } else {
    digitalWrite(PB8, HIGH);
    digitalWrite(PB7, HIGH);
    pinMode(PB8, OUTPUT_OPEN_DRAIN);
    pinMode(PB7, OUTPUT_OPEN_DRAIN);
    for (; done < 112; ++done) {
      bool ack = false;
      status = probe(8 + done, ack);
      if (strcmp(status, "OK")) break;
      if (ack) bits[done / 8] |= 1u << (done % 8);
    }
    inputs(INPUT);
  }
  char map[29];
  for (unsigned i = 0; i < sizeof bits; ++i) snprintf(map + 2*i, 3, "%02X", bits[i]);
  if (done == 112) begin();
  uint8_t a = 0, b = 0;
  const char *left = read(0x68, 0, &a, 1);
  const char *right = read(0x69, 0, &b, 1);
  char line[120];
  snprintf(line, sizeof line, "CUBE1,B,%u,%u,%u,%u,%u,%u,%s,%s,%d,%d,%s,%s\n",
           pre, freeLines, down, up, busy, done, map, status,
           strcmp(left, "OK") ? -1 : int(a), strcmp(right, "OK") ? -1 : int(b), left, right);
  Serial.print(line);
}

bool scanRequested() {
  static unsigned pos = 0;
  constexpr char cmd[] = "SCAN\n";
  for (int n = 0; n < 32 && Serial.available(); ++n) {
    int c = Serial.read();
    if (c == '\n') {
      bool match = pos == 4;
      pos = 0;
      if (match) return true;
    } else if (pos < 4 && c == cmd[pos]) ++pos;
    else pos = 5;
  }
  return false;
}
}
