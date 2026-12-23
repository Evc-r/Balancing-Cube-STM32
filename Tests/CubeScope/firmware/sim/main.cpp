#include "../CubeIMU/CubeIMU.ino"

int main(int argc, char **argv) {
  if (argc > 1) Wire.scenario = argv[1];
  setup();
  if (argc>2) {
    loop();
    Serial.command = "SCAN\n";
    loop();
    return 0;
  }
  for (int i = 0; i < 20; ++i) loop();
}
