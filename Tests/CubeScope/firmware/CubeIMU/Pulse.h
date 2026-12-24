#pragma once
#include <HardwareTimer.h>

namespace pulse {
struct Run {
  unsigned target, direction, seconds;
  uint32_t started, heartbeat;
  unsigned hz, levels;
  uint32_t sampled;
};
Run run{};
HardwareTimer timer(TIM1);
constexpr unsigned channel = 2, floorHz = 20;

bool active() { return run.seconds != 0; }

void stop() {
  if (active()) timer.pause();
  run = {};
}

bool number(const char *&p, char end, unsigned limit, unsigned &out) {
  if (*p < '0' || *p > '9' || (*p == '0' && p[1] != end)) return false;
  out = 0;
  while (*p >= '0' && *p <= '9') {
    out = out * 10 + (*p++ - '0');
    if (out > limit) return false;
  }
  return *p++ == end;
}

void setHz(unsigned hz) {
  if (hz == run.hz) return;
  // Latch the new period and edge together at the next rollover.
  const unsigned half = (500000u + hz / 2) / hz;
  LL_TIM_DisableUpdateEvent(TIM1);
  timer.setOverflow(half * 2);
  timer.setCaptureCompare(channel, half);
  LL_TIM_EnableUpdateEvent(TIM1);
  run.hz = hz;
}

bool start(const char *line) {
  Run next{};
  if (strncmp(line, "PULSE RUN ", 10)) return false;
  line += 10;
  if (!number(line, ' ', 500, next.target) || next.target < floorHz ||
      !number(line, ' ', 1, next.direction) ||
      !number(line, '\n', 10, next.seconds) || next.seconds < 3 || *line) return false;
  const auto level = next.direction ? HIGH : LOW;
  digitalWrite(PB13, level);
  pinMode(PB13, OUTPUT);
  delayMicroseconds(100);
  if (digitalRead(PB13) != level || !Serial.dtr()) return false;
  run = next;
  timer.setMode(channel, TIMER_OUTPUT_COMPARE_PWM1, PA9);
  timer.setPrescaleFactor(timer.getTimerClkFreq() / 1000000u);
  timer.setPreloadEnable(true);
  setHz(floorHz);
  timer.refresh();
  run.started = run.heartbeat = millis();
  run.sampled = micros();
  timer.resume();
  return timer.isRunningChannel(channel);
}

const char *tick(uint32_t now) {
  const uint32_t elapsed = now - run.started;
  const uint32_t duration = run.seconds * 1000u;
  if (elapsed >= duration) return "PULSE OFF DONE\n";
  if (now - run.heartbeat >= 500u) return "PULSE OFF WATCHDOG\n";
  if (digitalRead(PB13) != (run.direction ? HIGH : LOW)) return "PULSE OFF ERROR\n";
  const uint32_t us = micros();
  if (run.levels != 3 && us - run.sampled >= 137u) {
    run.sampled = us;
    run.levels |= digitalRead(PA9) == HIGH ? 2u : 1u;
  }
  const uint32_t remaining = duration - elapsed;
  const uint32_t ramp = elapsed < 1000 ? elapsed : (remaining < 1000 ? remaining : 1000);
  setHz(floorHz + (run.target - floorHz) * ramp / 1000);
  return nullptr;
}
}
