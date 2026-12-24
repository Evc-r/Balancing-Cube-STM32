#include "../CubeIMU/CubeIMU.ino"

void expectPins(int selected = -1, int level = LOW) {
  assert(!pwm.running);
  for (auto &p : pins) {
    assert(p.mode == (p.id == selected ? OUTPUT : INPUT));
    if (p.id == selected) assert(p.latch == level);
  }
}

void sendCommand(const std::string &line, const std::string &expected = "") {
  Serial.reply.clear();
  Serial.command = line + "\n";
  for (int i = 0; i < 8 && Serial.available(); ++i) loop();
  assert(!Serial.available());
  if (!expected.empty()) assert(Serial.reply == expected + "\n");
}

void testPulse() {
  sendCommand("PULSE ?", "PULSE READY 1");
  sendCommand("PULSE PING", "PULSE OFF IDLE");
  sendCommand("PULSE STOP", "PULSE OFF STOP");
  for (auto args : {"19 0 3", "501 1 3", "100 2 3", "100 0 2", "100 0 11",
                    "20 1 3 ", "20  1 3", "+20 1 3", "020 1 3", "20 1 3\r",
                    "20 1 3x", "100 1", "20 00 3", "4294967316 0 3"}) {
    sendCommand(std::string("PULSE RUN ") + args, "PULSE OFF ERROR");
    expectPins();
  }
  allowDrive = true;
  const uint32_t start = ticks = UINT32_MAX - 1200;
  sendCommand("PULSE RUN 500 1 3", "PULSE RUN 0 20 1 0");
  assert(pwm.running && pwm.period == 50000 && pwm.compare == 25000);
  assert(pins[0].mode == PWM && pins[1].latch == HIGH && pins[2].mode == INPUT);
  pins[0].forced = LOW;
  ticks = start + 100;
  sendCommand("PULSE PING", "PULSE RUN 100 68 1 1");
  pins[0].forced = HIGH;
  ticks = start + 500;
  sendCommand("PULSE PING", "PULSE RUN 500 260 1 3");
  assert(pwm.period == 3846);
  pins[0].forced = -1;
  for (unsigned ms = 600; ms < 3000; ms += 100) {
    ticks = start + ms;
    Serial.reply.clear();
    loop();
    assert(Serial.reply.empty() && pwm.running);
    if (ms >= 1000 && ms <= 2000) assert(pwm.period == 2000 && pwm.compare == 1000);
    if (ms == 2500) sendCommand("PULSE PING", "PULSE RUN 2500 260 1 3");
    else sendCommand("PULSE PING");
  }
  Serial.reply.clear();
  ticks = start + 3000;
  loop();
  assert(Serial.reply == "PULSE OFF DONE\n");
  expectPins();

  const std::string run = "PULSE RUN 20 0 10";
  const uint32_t again = ticks = UINT32_MAX - 100;
  sendCommand(run, "PULSE RUN 0 20 0 0");
  assert(pwm.running && pins[1].latch == LOW);
  ticks = again + 499;
  loop();
  assert(pwm.running);
  ticks = again + 500;
  Serial.reply.clear();
  loop();
  assert(Serial.reply == "PULSE OFF WATCHDOG\n");
  expectPins();
  for (std::string conflict : {"PULSE RUN 20 0 10", "PULSE ?", "METER PA9 1",
                               "SCAN", "?", "PULSE PING ", "123456789012345678901"}) {
    sendCommand(run, "PULSE RUN 0 20 0 0");
    sendCommand(conflict, "PULSE OFF ERROR");
    expectPins();
  }
  sendCommand(run);
  sendCommand(std::string("PULSE PING") + '\0', "PULSE OFF ERROR");
  expectPins();
  sendCommand(run);
  sendCommand("PULSE STOP", "PULSE OFF STOP");
  expectPins();
  sendCommand(run);
  Serial.connected = false;
  Serial.command = run + "\n";
  loop();
  expectPins();
  Serial.connected = true;
  loop();
  expectPins();
  sendCommand(run);
  Serial.space = 0;
  sendCommand("PULSE PING");
  expectPins();
  Serial.space = 127;
  pins[1].forced = HIGH;
  sendCommand(run, "PULSE OFF ERROR");
  expectPins();
  pins[1].forced = -1;
  sendCommand("METER PB15 1", "METER PB15 1");
  sendCommand(run, "PULSE OFF ERROR");
  expectPins();
  Serial.reply.clear();
  loop();
  assert(Serial.reply.find("CUBE1,S,") == 0);
}

void testMeter() {
  expectPins();
  sendCommand("METER A9", "METER A9 00000 00000 00000 11111 00000 02010 00000 0");
  expectPins();
  pins[0].forced = HIGH;
  sendCommand("METER A9", "METER A9 11111 11111 11111 11111 11111 02010 00000 0");
  expectPins();
  pins[0].forced = -1;
  ticks = UINT32_MAX - 600;
  sendCommand("METER A9 DOWN", "METER A9 DOWN 15000");
  assert(pins[0].mode == INPUT_PULLDOWN);
  ticks += 15000;
  Serial.reply.clear();
  loop();
  assert(Serial.reply == "METER A9 END 0\n");
  expectPins();
  sendCommand("METER A9 DOWN");
  sendCommand("METER STOP", "METER OFF");
  expectPins();
  sendCommand("METER A9 DOWN");
  sendCommand("PULSE RUN 100 0 3", "METER OFF");
  expectPins();
  sendCommand("METER A9 DOWN");
  Serial.connected = false;
  loop();
  expectPins();
  Serial.connected = true;
  sendCommand("METER ?", "METER OFF");
  expectPins();
  sendCommand("METER CHECK", "METER CHECK 01 01 01");
  expectPins();
  for (auto &p : pins) {
    assert(p.pulls == 3);
    for (int stuck : {LOW, HIGH}) {
      p.forced = stuck;
      std::string result = "METER CHECK 01 01 01";
      result.replace(12 + 3 * (&p - pins), 2, stuck ? "11" : "00");
      sendCommand("METER CHECK", result);
      expectPins();
    }
    p.forced = -1;
  }
  allowDrive = true;
  for (int level : {HIGH, LOW}) {
    for (auto &p : pins) {
      auto cmd = std::string("METER ") + p.name + " " + std::to_string(level);
      sendCommand(cmd, cmd);
      expectPins(p.id, level);
    }
  }
  sendCommand("METER STOP", "METER OFF");
  expectPins();
  for (auto &p : pins) {
    p.forced = LOW;
    sendCommand(std::string("METER ") + p.name + " 1", "METER FAULT");
    expectPins();
    p.forced = -1;
  }
  for (auto line : {"METER ?", "METER PA9 2", "METER PA9 1x", "METER PB8 1", "SCAN"}) {
    sendCommand("METER PB15 1", "METER PB15 1");
    expectPins(PB15, HIGH);
    sendCommand(line);
    expectPins();
  }
  sendCommand("METER PA9 1", "METER PA9 1");
  Serial.connected = false;
  loop();
  expectPins();
  Serial.connected = true;
  loop();
  expectPins();

  const uint32_t start = ticks = UINT32_MAX - 10000;
  sendCommand("METER PB13 0", "METER PB13 0");
  Serial.reply.clear();
  ticks = start + 24999;
  loop();
  expectPins(PB13, LOW);
  ticks = start + 25000;
  loop();
  expectPins();
  assert(Serial.reply.find("METER OFF\n") != std::string::npos);
}

int main(int argc, char **argv) {
  if (argc > 1) Wire.scenario = argv[1];
  setup();
  if (Wire.scenario == "pulse") {
    testPulse();
    return 0;
  }
  if (Wire.scenario == "meter") {
    testMeter();
    return 0;
  }
  if (argc>2) {
    loop();
    Serial.command = "SCAN\n";
    loop();
    return 0;
  }
  for (int i = 0; i < 20; ++i) loop();
}
