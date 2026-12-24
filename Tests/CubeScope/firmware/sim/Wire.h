#pragma once
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

constexpr int PB7 = 7, PB8 = 8;
constexpr int PA9 = 9, PB13 = 13, PB15 = 15;
uint32_t ticks;
uint32_t millis() { return ticks; }
void delay(uint32_t ms) { ticks += ms; }

struct {
  std::string command, reply;
  bool connected = true;
  int space = 127;
  int available() { return int(command.size()); }
  int read() { char b = command.at(0); command.erase(0,1); return b; }
  void begin(int rate) { assert(rate == 115200); }
  bool dtr() { return connected; }
  int availableForWrite() { return space; }
  void print(const char *s) { reply += s; std::fputs(s, stdout); }
} Serial;

struct SimBus {
  void end() {}
  SimBus *getHandle() { return this; }
  std::string scenario;
  uint8_t bank = 0, reg = 0, addr = 0, data[3][128]{};
  int bytes = 0, frame = 0;
  void setSDA(int pin) { assert(pin == 7); }
  void setSCL(int pin) { assert(pin == 8); }
  void begin() {
    data[0][0] = scenario == "identity" ? 0x71 : 0xEA;
    data[0][6] = 0x41;
    data[0][7] = 0x3F;
  }
  void setClock(int hz) { assert(hz == 100000); }
  void beginTransmission(uint8_t a) { addr = a; bytes = 0; }
  void write(uint8_t b) {
    if (bytes++ == 0) {
      reg = b;
      return;
    }
    assert(scenario != "identity" && scenario != "missing");
    if (reg == 0x7F) bank = b >> 4;
    else data[bank][reg] = b;
  }
  int endTransmission(bool = true) {
    return scenario == "missing" || addr != (scenario == "ad0" ? 105 : 104) ? 2 : 0;
  }
  size_t requestFrom(uint8_t a, size_t n) {
    assert(addr == a);
    if (bank == 0 && reg == 0x1A) data[0][reg] = scenario == "stale" ? 0 : 1;
    if (bank == 0 && reg == 0x2D) {
      if (scenario == "short") return 0;
      assert(n == 12);
      const int values[] = {++frame, -100, 16384, -131, 0, -frame};
      for (int i = 0; i < 6; i++) {
        data[0][reg + 2*i] = uint16_t(values[i]) >> 8;
        data[0][reg + 2*i + 1] = uint8_t(values[i]);
      }
    }
    return n;
  }
  int read() { return data[bank][reg++]; }
} Wire;

enum PinMode { INPUT, INPUT_PULLDOWN, INPUT_PULLUP, OUTPUT_OPEN_DRAIN, OUTPUT, PWM };
enum { LOW, HIGH };
enum { HAL_OK, HAL_ERROR, HAL_BUSY, HAL_TIMEOUT };
constexpr int I2C_MEMADD_SIZE_8BIT=1, HAL_I2C_ERROR_AF=4, HAL_I2C_ERROR_TIMEOUT=32, I2C_FLAG_BUSY=2;
unsigned micros() { static unsigned t; return ticks * 1000u + ++t; }
void delayMicroseconds(unsigned) {}
bool __HAL_I2C_GET_FLAG(SimBus *, int) { return Wire.scenario == "busy"; }
int HAL_I2C_GetError(SimBus *) { return HAL_I2C_ERROR_AF; }
int HAL_I2C_Mem_Read(SimBus *w, int addr, int reg, int, uint8_t *out, size_t n, int) {
  if (w->scenario == "busy") return HAL_BUSY;
  w->beginTransmission(addr >> 1);
  w->write(reg);
  if (w->endTransmission() || w->requestFrom(addr >> 1, n) != n) return HAL_ERROR;
  while (n--) *out++ = w->read();
  return HAL_OK;
}
int HAL_I2C_Mem_Write(SimBus *w, int addr, int reg, int, uint8_t *data, size_t n, int) {
  assert(n == 1);
  w->beginTransmission(addr >> 1);
  w->write(reg);
  w->write(data[0]);
  return w->endTransmission();
}

struct MeterPin {
  int id;
  const char *name;
  PinMode mode = INPUT;
  int latch = LOW, forced = -1;
  unsigned pulls = 0;
};
MeterPin pins[] = {{PA9,"PA9"}, {PB13,"PB13"}, {PB15,"PB15"}};
bool allowDrive = false;
struct SimGPIO {
  unsigned IDR = 0, PUPDR = 0, MODER = 0;
} simPortA;
SimGPIO *const GPIOA = &simPortA;
MeterPin *meterPin(int pin) {
  for (auto &p : pins) if (p.id == pin) return &p;
  assert(pin == PB7 || pin == PB8);
  return nullptr;
}
int scl=1, sda=1;
unsigned clocks=0, byteOnBus=0, probes=0;
PinMode mode=INPUT;
void pinMode(int pin, PinMode m) {
  if (auto *p = meterPin(pin)) {
    assert(m != OUTPUT_OPEN_DRAIN);
    if (m == OUTPUT) {
      assert(allowDrive);
      for (auto &other : pins) assert(&other == p || other.mode == INPUT);
    }
    p->mode = m;
    if (pin == PA9) {
      GPIOA->PUPDR = (m == INPUT_PULLDOWN ? 2u : m == INPUT_PULLUP ? 1u : 0u) << 18;
      GPIOA->MODER = unsigned(m == OUTPUT) << 18;
      GPIOA->IDR = unsigned(p->forced < 0 ? m == INPUT_PULLUP : p->forced == HIGH) << 9;
    }
    return;
  }
  mode=m;
}
void digitalWrite(int pin, int value) {
  if (auto *p = meterPin(pin)) {
    p->latch = value;
    return;
  }
  if (mode!=OUTPUT_OPEN_DRAIN) assert(value==HIGH);
  if (pin==PB7) {
    if (scl && sda && !value) clocks = byteOnBus = 0;
    if (scl && !sda && value) {
      assert(clocks==10 && byteOnBus==(8+probes)*2);
      ++probes;
    }
    sda=value;
  } else {
    if (!scl && value && ++clocks<=8) byteOnBus = 2*byteOnBus + sda;
    scl=value;
  }
}
int digitalRead(int pin) {
  if (auto *p = meterPin(pin)) {
    if (p->mode == INPUT_PULLDOWN) p->pulls |= 1;
    if (p->mode == INPUT_PULLUP) {
      assert(p->pulls & 1);
      p->pulls |= 2;
    }
    if (p->forced >= 0) return p->forced;
    return (p->mode == OUTPUT || p->mode == PWM) ? p->latch : int(p->mode == INPUT_PULLUP);
  }
  if (Wire.scenario=="held" && pin==PB7) return LOW;
  if (mode!=OUTPUT_OPEN_DRAIN) return HIGH;
  if (pin==PB8) return scl;
  if (clocks==9 && Wire.scenario!="missing" &&
      byteOnBus==(Wire.scenario=="ad0"?210u:208u)) return LOW;
  return sda;
}
