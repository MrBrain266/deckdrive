// Host-only Arduino stubs execute the actual standalone sketch, never hardware.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <algorithm>
static unsigned long clockMs = 0;
static int delayCalls = 0;
unsigned long millis() { return clockMs; }
void delay(unsigned long ms) { assert(ms == 10); ++delayCalls; }
float constrain(float v, float lo, float hi) { return std::max(lo, std::min(hi, v)); }
struct SerialStub {
  int capacity = 128;
  std::string output;
  void begin(int baud) { assert(baud == 115200); }
  void println(const char*) {}
  int availableForWrite() { return capacity; }
  void write(const uint8_t* data, int size) {
    assert(size <= capacity);
    output.append(reinterpret_cast<const char*>(data), size);
  }
} Serial;
const int WIFI_AP = 1;
struct WifiStub {
  void mode(int) {}
  void setSleep(bool value) { assert(!value); }
  bool softAP(const char*, const char*) { return true; }
  const char* softAPIP() { return "127.0.0.1"; }
} WiFi;
struct WiFiUDP {
  std::string incoming;
  bool begin(int) { return true; }
  int parsePacket() { return (int)incoming.size(); }
  int read(char* dst, int size) {
    int n = std::min(size, (int)incoming.size());
    memcpy(dst, incoming.data(), n); incoming.erase(0, n); return n;
  }
  int read() { incoming.erase(0, 1); return 0; }
  bool available() { return !incoming.empty(); }
};
struct Servo {
  int pulse = 0;
  void setPeriodHertz(int hz) { assert(hz == 50); }
  void attach(int, int lo, int hi) { assert(lo == 1000 && hi == 2000); }
  bool attached() { return true; }
  void writeMicroseconds(int value) { pulse = value; }
};
#define CONFIG_IDF_TARGET_ESP32 1
#include "receiver.cpp"

void send(const std::string& data, unsigned long now) {
  clockMs = now; udp.incoming = data; int calls = delayCalls;
  loop(); assert(delayCalls == calls + 1);
}
int main() {
  send("1,-1", 50);
  assert(leftMotor.pulse == 1680 && rightMotor.pulse == 1320);
  assert(lastPacket == 50 && legacyCount == 1 && receivedCount == 0);
  send("100,0.5,-0.5", 100);
  assert(receivedCount == 1 && lostCount == 0 && lastSequence == 100);
  send("103,0.5,-0.5", 150);
  assert(receivedCount == 2 && lostCount == 2);
  send("103,0.2,0.2", 200); // Duplicate still applies values as before.
  send("102,0.3,0.3", 250); // Reordered packet must not create a huge gap.
  assert(receivedCount == 4 && lostCount == 2 && lastSequence == 103);
  assert(leftSpeed == 0.3f && lastPacket == 250);
  for (const char* invalid : {"-1,0,0", "+1,0,0", "4294967296,0,0", ",0,0",
       "1.5,0,0", "1,0,0,0", "1,nan,0", "1,inf,0", "1,1.01,0", "0,0x"}) {
    send(invalid, 300);
    assert(lastPacket == 250 && receivedCount == 4 && legacyCount == 1);
  }
  send(std::string(64, '0'), 300);
  assert(lastPacket == 250);
  send("", 550); // Exactly 300 ms: original strict > comparison.
  assert(leftMotor.pulse != 1500);
  send("", 551);
  assert(leftMotor.pulse == 1500 && rightMotor.pulse == 1500);
  send("106,0,0", 600); // Gaps across a timeout are still counted.
  assert(lostCount == 4 && receivedCount == 5);
  send("1,0", 650); // Switch back to legacy and start a fresh sequence run.
  send("4294967295,0,0", 700);
  send("1,0,0", 750); // Wrapped sequence zero was lost.
  assert(lostCount == 5 && receivedCount == 7 && lastSequence == 1);
  assert(legacyCount == 2);
  send("", 1000);
  assert(Serial.output == "seq_rx=7 lost=5 loss=41.67% legacy_rx=2\n");
  send("", 1999);
  assert(std::count(Serial.output.begin(), Serial.output.end(), '\n') == 1);
  Serial.capacity = 0;
  send("", 2000); // Backpressure cannot wait or change motor timing/neutral.
  assert(std::count(Serial.output.begin(), Serial.output.end(), '\n') == 1);
  assert(leftMotor.pulse == 1500 && rightMotor.pulse == 1500);
  Serial.capacity = 128;
  send("", 3000);
  assert(std::count(Serial.output.begin(), Serial.output.end(), '\n') == 2);
  stopMotors();
  assert(leftSpeed == 0 && rightSpeed == 0 && leftMotor.pulse == 1500);
  puts("Firmware host checks passed");
}
