#pragma once
#include "Pulse.h"

// USB-only bench test. Disconnect the motor and battery before use.
namespace meter {
enum class Action { Sample, Scan, Pause, Pulse };
constexpr uint32_t pins[] = {PA9, PB13, PB15};
struct Drive {
  uint32_t pin;
  bool high;
  const char *line;
};
constexpr Drive drives[] = {
  {PA9, false, "METER PA9 0\n"},   {PA9, true, "METER PA9 1\n"},
  {PB13, false, "METER PB13 0\n"}, {PB13, true, "METER PB13 1\n"},
  {PB15, false, "METER PB15 0\n"}, {PB15, true, "METER PB15 1\n"},
};
const Drive *held = nullptr;
bool a9Down = false;
uint32_t started = 0;

void release() {
  pulse::stop();
  for (auto pin : pins) pinMode(pin, INPUT);
  held = nullptr;
  a9Down = false;
}

void reply(const char *line) {
  if (Serial.dtr() && Serial.availableForWrite() >= int(strlen(line))) Serial.print(line);
  else release();
}

void off(const char *line) {
  release();
  reply(line);
}

void pulseCommand(const char *line, uint32_t now) {
  if (!strcmp(line, "PULSE STOP\n")) return off("PULSE OFF STOP\n");
  if (pulse::active()) {
    if (strcmp(line, "PULSE PING\n")) return off("PULSE OFF ERROR\n");
    pulse::run.heartbeat = now;
  } else {
    if (!strcmp(line, "PULSE ?\n")) return off("PULSE READY 1\n");
    if (!strcmp(line, "PULSE PING\n")) return off("PULSE OFF IDLE\n");
    if (held || !Serial.dtr() || !pulse::start(line)) return off("PULSE OFF ERROR\n");
    now = pulse::run.started;
  }
  char status[40];
  snprintf(status, sizeof status, "PULSE RUN %lu %u %u %u\n",
           (unsigned long)(now - pulse::run.started), pulse::run.hz,
           pulse::run.direction, pulse::run.levels);
  reply(status);
}

void checkPulls() {
  // Pairs are readback with pull-down, then pull-up. A free pin reads 01.
  char result[] = "METER CHECK 00 00 00\n";
  char *pair = result + strlen("METER CHECK ");
  for (const auto pin : pins) {
    pinMode(pin, INPUT_PULLDOWN);
    delay(5);
    pair[0] = digitalRead(pin) == HIGH ? '1' : '0';
    pinMode(pin, INPUT_PULLUP);
    delay(5);
    pair[1] = digitalRead(pin) == HIGH ? '1' : '0';
    pinMode(pin, INPUT);
    pair += 3;
  }
  reply(result);
}

// Short input-only trace. The release after DOWN tests recovery without help from UP.
void traceA9() {
  const PinMode modes[] = {INPUT, INPUT_PULLDOWN, INPUT, INPUT_PULLUP, INPUT};
  char samples[5][6] = {}, pulls[6] = {}, configs[6] = {};
  bool mismatch = false;
  for (unsigned i = 0; i < 5; ++i) {
    pinMode(PA9, modes[i]);
    for (unsigned j = 0; j < 5; ++j) {
      if (!Serial.dtr()) return release();
      if (j == 1) delayMicroseconds(100);
      if (j == 2) delay(1);
      if (j == 3) delay(4);
      if (j == 4) delay(45);
      const bool high = digitalRead(PA9) == HIGH;
      samples[i][j] = high ? '1' : '0';
      if (j == 4) {
        mismatch |= high != bool(GPIOA->IDR & (1u << 9));
        pulls[i] = '0' + ((GPIOA->PUPDR >> 18) & 3u);
        configs[i] = '0' + ((GPIOA->MODER >> 18) & 3u);
      }
    }
  }
  char report[64];
  snprintf(report, sizeof report, "METER A9 %s %s %s %s %s %s %s %d\n",
           samples[0], samples[1], samples[2], samples[3], samples[4], pulls, configs, int(mismatch));
  off(report);
}

Action dispatch(const char *line, uint32_t now) {
  if (a9Down) {
    off("METER OFF\n");
    return Action::Pause;
  }
  if (pulse::active() || !strncmp(line, "PULSE", 5)) {
    pulseCommand(line, now);
    return pulse::active() ? Action::Pulse : Action::Pause;
  }
  for (const auto &drive : drives) {
    if (strcmp(line, drive.line)) continue;
    const auto level = drive.high ? HIGH : LOW;
    if (held != &drive) {
      release();
      if (!Serial.dtr()) return Action::Pause;
      digitalWrite(drive.pin, level);
      pinMode(drive.pin, OUTPUT);
      held = &drive;
      started = millis();
    }
    delayMicroseconds(100);
    if (digitalRead(drive.pin) != level) {
      release();
      reply("METER FAULT\n");
    } else {
      reply(drive.line);
    }
    return Action::Pause;
  }
  release();
  if (!strcmp(line, "SCAN\n")) return Action::Scan;
  if (!strcmp(line, "METER ?\n") || !strcmp(line, "METER STOP\n")) reply("METER OFF\n");
  else if (!strcmp(line, "METER CHECK\n")) checkPulls();
  else if (!strcmp(line, "METER A9\n")) traceA9();
  else if (!strcmp(line, "METER A9 DOWN\n")) {
    pinMode(PA9, INPUT_PULLDOWN);
    a9Down = true;
    started = millis();
    reply("METER A9 DOWN 15000\n");
  }
  return Action::Pause;
}

Action service() {
  static char line[sizeof("PULSE RUN 500 1 10\n")];
  static size_t used = 0;
  static bool discard = false;
  static int stale = 0;
  const bool connected = Serial.dtr();
  if (!connected) {
    if (held || pulse::active() || a9Down) release();
    used = 0;
    discard = false;
    stale = Serial.available();
  }
  if (stale > 0) {
    for (int n = 0; n < 32 && stale > 0; ++n) {
      if (Serial.read() < 0) {
        stale = 0;
        break;
      }
      --stale;
    }
    return Action::Pause;
  }
  if (!connected) return Action::Pause;
  const uint32_t now = millis();
  if (pulse::active()) {
    if (const char *reason = pulse::tick(now)) {
      if (used) discard = true;
      off(reason);
      return Action::Pause;
    }
  }
  if (a9Down && uint32_t(now - started) >= 15000u) {
    off(digitalRead(PA9) == HIGH ? "METER A9 END 1\n" : "METER A9 END 0\n");
    return Action::Pause;
  }
  if (held && uint32_t(now - started) >= 25000u) {
    off("METER OFF\n");
    return Action::Pause;
  }
  for (int n = 0; n < 32 && Serial.available(); ++n) {
    const int c = Serial.read();
    if (c < 0) break;
    if (!discard && (c == 0 || used >= sizeof(line) - 1)) {
      discard = true;
      if (pulse::active() || (used >= 5 && !strncmp(line, "PULSE", 5))) off("PULSE OFF ERROR\n");
      else if (held || a9Down) release();
    }
    if (!discard) line[used++] = char(c);
    if (c == '\n') {
      line[used] = '\0';
      used = 0;
      if (!discard) return dispatch(line, now);
      discard = false;
      return Action::Pause;
    }
  }
  if (pulse::active()) return Action::Pulse;
  return (held || a9Down) ? Action::Pause : Action::Sample;
}
}
