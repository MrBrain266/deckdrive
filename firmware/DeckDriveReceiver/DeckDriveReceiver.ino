#include <WiFi.h>
#include <WiFiUdp.h>
#include <ESP32Servo.h>
#include <math.h>
#include <stdint.h>
#include <inttypes.h>
#include <string.h>

const char* ssid = "SteamDeck-Robot";
const char* password = "CHANGE_ME"; // Keep your existing password locally.

WiFiUDP udp;
const int UDP_PORT = 4210;
Servo leftMotor;
Servo rightMotor;
const int LEFT_PIN = 25;
const int RIGHT_PIN = 26;
const int NEUTRAL = 1500;
const int MAX_FORWARD = 1680;
const int MAX_REVERSE = 1320;
const float DEADZONE = 0.10;
const unsigned long TIMEOUT = 300;
unsigned long lastPacket = 0;
unsigned long lastPrint = 0;
float leftSpeed = 0;
float rightSpeed = 0;
char packet[64];

uint32_t lastSequence = 0;
uint64_t receivedCount = 0, lostCount = 0, legacyCount = 0;
bool haveSequence = false;

bool parseDrivePacket(const char* text, float& l, float& r, bool& sequenced, uint32_t& seq) {
  const char* comma = strchr(text, ',');
  sequenced = comma && strchr(comma + 1, ',');
  if (sequenced) {
    // Sequence is unsigned decimal 0..4294967295; reject signs and overflow.
    seq = 0;
    if (text == comma) return false;
    for (const char* p = text; p != comma; ++p) {
      if (*p < '0' || *p > '9' || seq > (UINT32_MAX - (*p - '0')) / 10) return false;
      seq = seq * 10 + (*p - '0');
    }
    text = comma + 1;
  }
  char extra;
  return sscanf(text, " %f , %f %c", &l, &r, &extra) == 2 &&
      isfinite(l) && isfinite(r) &&
      l >= -1.0f && l <= 1.0f && r >= -1.0f && r <= 1.0f;
}

void countPacket(bool sequenced, uint32_t seq) {
  if (!sequenced) { ++legacyCount; haveSequence = false; return; }
  ++receivedCount;
  // The first sequence after startup or legacy traffic establishes the baseline.
  if (!haveSequence) {
    lastSequence = seq;
    haveSequence = true;
    return;
  }
  uint32_t delta = seq - lastSequence;
  // Handle uint32 wrap; duplicates/older packets must not create huge gaps.
  if (delta > 0 && delta < UINT32_C(0x80000000)) {
    lostCount += delta - 1;
    lastSequence = seq;
  }
}

int motorPWM(float speed) {
  speed = constrain(speed, -1.0f, 1.0f);
  if (fabsf(speed) < DEADZONE) {
    return NEUTRAL;
  }
  if (speed > 0) {
    speed = (speed - DEADZONE) / (1.0f - DEADZONE);
    return NEUTRAL + (int)(speed * (MAX_FORWARD - NEUTRAL));
  } else {
    speed = (-speed - DEADZONE) / (1.0f - DEADZONE);
    return NEUTRAL - (int)(speed * (NEUTRAL - MAX_REVERSE));
  }
}

void stopMotors() {
  leftMotor.writeMicroseconds(NEUTRAL);
  rightMotor.writeMicroseconds(NEUTRAL);
}

void setup() {
  Serial.begin(115200);
  leftMotor.setPeriodHertz(50);
  rightMotor.setPeriodHertz(50);
  leftMotor.attach(LEFT_PIN, 1000, 2000);
  rightMotor.attach(RIGHT_PIN, 1000, 2000);
  stopMotors();
  WiFi.mode(WIFI_AP);
  WiFi.setSleep(false);
  WiFi.softAP(ssid, password);
  udp.begin(UDP_PORT);
  lastPacket = millis();
  Serial.println("Tank Drive Ready!");
  Serial.println(WiFi.softAPIP());
}

void loop() {
  int packetSize = udp.parsePacket();
  if (packetSize > 0) {
    if (packetSize < sizeof(packet)) {
      int len = udp.read(packet, sizeof(packet) - 1);
      if (len > 0) {
        packet[len] = '\0';
        float l, r;
        bool sequenced;
        uint32_t seq = 0;
        if (parseDrivePacket(packet, l, r, sequenced, seq)) {
          countPacket(sequenced, seq);
          leftSpeed = l;
          rightSpeed = r;
          lastPacket = millis();
        }
      }
    } else {
      while (udp.available()) udp.read();
    }
  }

  if (millis() - lastPacket > TIMEOUT) {
    leftSpeed = 0;
    rightSpeed = 0;
  }
  int leftPWM = motorPWM(leftSpeed);
  int rightPWM = motorPWM(rightSpeed);
  leftMotor.writeMicroseconds(leftPWM);
  rightMotor.writeMicroseconds(rightPWM);

  if (millis() - lastPrint >= 1000) {
    lastPrint = millis();
    double total = (double)receivedCount + (double)lostCount;
    double loss = total ? 100.0 * (double)lostCount / total : 0.0;
    char line[128];
    int len = snprintf(line, sizeof(line), "seq_rx=%" PRIu64 " lost=%" PRIu64
                       " loss=%.2f%% legacy_rx=%" PRIu64 "\n", receivedCount, lostCount, loss, legacyCount);
    // Never wait for serial space on the motor loop; skip a congested report.
    if (len > 0 && len < (int)sizeof(line) && Serial.availableForWrite() >= len)
      Serial.write((const uint8_t*)line, len);
  }
  delay(10);
}
