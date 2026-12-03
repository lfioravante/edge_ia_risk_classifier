#include <Arduino.h>
#include <Arduino_LED_Matrix.h>
#include <Arduino_RouterBridge.h>

// Altere para 1 apenas se houver um sensor DHT22 conectado fisicamente ao pino D2 (3.3V)
#define USE_DHT22 0

// Altere para 1 se desejar que o icone "X" de alto risco pisque
#define BLINK_HIGH_RISK 0

#if USE_DHT22
#include <DHT.h>
#define DHTPIN 2
#define DHTTYPE DHT22
DHT dht(DHTPIN, DHTTYPE);
#endif

ArduinoLEDMatrix matrix;

const unsigned long SYNC_PERIOD_MS = 1000;
const unsigned long DHT_PERIOD_MS = 10000;
const unsigned long BLINK_INTERVAL_MS = 500;

unsigned long lastSync = 0;
unsigned long lastDht = 0;
unsigned long lastBlink = 0;

float lastTemp = -999.0f;
float lastHum = -1.0f;
float currentState = 0.0f;
bool blinkState = true;

uint8_t FRAME_OFF[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

uint8_t FRAME_THINKING[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,255,255,255,0,255,255,255,0,255,255,255,0,
  0,255,255,255,0,255,255,255,0,255,255,255,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
};

uint8_t FRAME_LOW[104] = {
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,255,0,0,
  0,0,0,0,0,0,0,0,0,255,255,0,0,
  0,0,255,0,0,0,0,0,255,255,0,0,0,
  0,0,255,255,0,0,0,255,255,0,0,0,0,
  0,0,0,255,255,0,255,255,0,0,0,0,0,
  0,0,0,0,255,255,255,0,0,0,0,0,0,
  0,0,0,0,0,255,0,0,0,0,0,0,0,
};

uint8_t FRAME_MEDIUM[104] = {
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,0,0,255,0,0,0,0,0,0,
  0,0,0,0,0,0,255,0,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
};

uint8_t FRAME_HIGH[104] = {
  0,0,255,255,0,0,0,0,0,255,255,0,0,
  0,0,0,255,255,0,0,0,255,255,0,0,0,
  0,0,0,0,255,255,0,255,255,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,0,255,255,255,0,0,0,0,0,
  0,0,0,0,255,255,0,255,255,0,0,0,0,
  0,0,0,255,255,0,0,0,255,255,0,0,0,
  0,0,255,255,0,0,0,0,0,255,255,0,0,
};

uint8_t FRAME_ERROR[104] = {
  0,0,0,0,255,255,255,255,255,0,0,0,0,
  0,0,0,255,255,0,0,0,255,255,0,0,0,
  0,0,0,0,0,0,0,0,255,255,0,0,0,
  0,0,0,0,0,0,255,255,255,0,0,0,0,
  0,0,0,0,0,0,255,255,0,0,0,0,0,
  0,0,0,0,0,0,0,0,0,0,0,0,0,
  0,0,0,0,0,0,255,255,0,0,0,0,0,
  0,0,0,0,0,0,255,255,0,0,0,0,0,
};

void showStateFrame(float stateCode) {
  if (stateCode == 9.0f) {
    matrix.draw(FRAME_THINKING);
  } else if (stateCode == 0.0f) {
    matrix.draw(FRAME_LOW);
  } else if (stateCode == 1.0f) {
    matrix.draw(FRAME_MEDIUM);
  } else if (stateCode == 2.0f) {
    matrix.draw(FRAME_HIGH);
  } else {
    matrix.draw(FRAME_ERROR);
  }
}

void setup() {
  matrix.begin();
  matrix.setGrayscaleBits(8);

#if USE_DHT22
  dht.begin();
#endif

  Bridge.begin();
  showStateFrame(currentState);
}

void loop() {
  unsigned long now = millis();

#if BLINK_HIGH_RISK
  if (currentState == 2.0f && (now - lastBlink >= BLINK_INTERVAL_MS)) {
    lastBlink = now;
    blinkState = !blinkState;
    matrix.draw(blinkState ? FRAME_HIGH : FRAME_OFF);
  }
#endif

#if USE_DHT22
  if (now - lastDht >= DHT_PERIOD_MS) {
    lastDht = now;
    float t = dht.readTemperature();
    float h = dht.readHumidity();
    if (!isnan(t) && !isnan(h)) {
      lastTemp = t;
      lastHum = h;
    } else {
      lastTemp = -999.0f;
      lastHum = -1.0f;
    }
  }
#endif

  if (now - lastSync >= SYNC_PERIOD_MS) {
    lastSync = now;

    float nextState = currentState;
    RpcCall rpc = Bridge.call("sync_state", lastTemp, lastHum);
    if (rpc.result(nextState) && nextState != currentState) {
      currentState = nextState;
      blinkState = true;
      lastBlink = now;
      showStateFrame(currentState);
    }
  }
}
