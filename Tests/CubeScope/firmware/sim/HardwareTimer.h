#pragma once
#include "Wire.h"

enum { TIM1 = 1, TIMER_OUTPUT_COMPARE_PWM1 };
struct {
  bool running = false, buffered = false, locked = false;
  unsigned divider = 0, period = 0, compare = 0;
} pwm;

void LL_TIM_DisableUpdateEvent(int id) { assert(id == TIM1); pwm.locked = true; }
void LL_TIM_EnableUpdateEvent(int id) { assert(id == TIM1); pwm.locked = false; }

struct HardwareTimer {
  explicit HardwareTimer(int id) { assert(id == TIM1); }
  unsigned getTimerClkFreq() { return 96000000; }
  void setMode(int channel, int mode, int pin) {
    assert(allowDrive && !pwm.running && channel == 2 && mode == TIMER_OUTPUT_COMPARE_PWM1);
    assert(pin == PA9 && meterPin(PB13)->mode == OUTPUT && meterPin(PB15)->mode == INPUT);
    meterPin(pin)->mode = PWM;
  }
  void setPrescaleFactor(unsigned divider) { pwm.divider = divider; }
  void setPreloadEnable(bool on) { pwm.buffered = on; }
  void setOverflow(unsigned ticks) {
    assert(ticks && ticks <= 65536 && pwm.locked && pwm.buffered);
    pwm.period = ticks;
  }
  void setCaptureCompare(int channel, unsigned ticks) {
    assert(channel == 2 && pwm.locked && ticks * 2 == pwm.period);
    pwm.compare = ticks;
  }
  void refresh() { assert(!pwm.running && !pwm.locked); }
  void resume() {
    assert(!pwm.running && !pwm.locked && pwm.divider == 96);
    pwm.running = true;
  }
  void pause() { pwm.running = false; }
  bool isRunningChannel(int channel) { return channel == 2 && pwm.running; }
};
