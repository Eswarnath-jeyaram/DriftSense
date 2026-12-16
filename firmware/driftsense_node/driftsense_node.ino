// DriftSense edge node - ESP32 DevKit V1 (ADXL335 + SCT-013 100A/1V + DS18B20)
// Libraries (Library Manager): "OneWire" (Paul Stoffregen), "DallasTemperature" (Miles Burton)
// Board: "ESP32 Dev Module"
//
// Master Netlist Pins:
//   DS18B20  : GPIO 4  (4.7 kOhm pull-up to 3V3)
//   SCT-013  : GPIO 34 (ADC1, 1.65 V divider via 10k/10k + 100 uF, NO external burden)
//   ADXL335  : X=GPIO 35, Y=GPIO 32, Z=GPIO 33 (all ADC1, Wi-Fi safe)
//   LEDs     : Green=GPIO 25, Amber=GPIO 26, Red=GPIO 27 (each via 330 Ohm to GND)
//   Buzzer   : GPIO 18 via 1 kOhm -> BC547 Base (Emitter=GND, Buzzer+=VIN 5V, Buzzer-=Collector)

#define USE_ADXL335     1   // 1 = live ADXL335 analog sensor; 0 = simulated bench vibration
#define BENCH_LED_MODE  1   // 1 = Green at rest, Amber/Red on tap or heat; 0 = raw autoencoder LEDs

<<<<<<< HEAD
#include "secrets.h"   // WIFI_SSID, WIFI_PASS, SERVER_URL (copy secrets.h.example; never commit secrets.h)
=======
#define WIFI_SSID   "vivoy39"
#define WIFI_PASS   "55555555"
#define SERVER_URL  "https://driftsense-2mk3.onrender.com"
>>>>>>> ef9e7b7 (Update DriftSense node and local hardware/bench changes)

#ifndef MACHINE_ID
#if USE_ADXL335
#define MACHINE_ID  "loom_04"
#else
#define MACHINE_ID  "loom_bench"
#endif
#endif

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <LittleFS.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <time.h>
#include "ds_core.h"      // pulls in model_weights.h from the same folder

// ---------------- Pin Mapping (Master Netlist) ----------------
#define PIN_DS18B20 4
#define PIN_CT      34
#define PIN_ADXL_X  35
#define PIN_ADXL_Y  32
#define PIN_ADXL_Z  33
#define PIN_LED_G   25
#define PIN_LED_A   26
#define PIN_LED_R   27
#define PIN_BUZZER  18    // Moved off GPIO 33 to avoid conflict with ADXL335 Z_OUT
#define PIN_TEST    0     // BOOT button

// Select primary vibration axis: 0=X (GPIO35), 1=Y (GPIO32), 2=Z (GPIO33)
#define ADXL_AXIS   2
#if ADXL_AXIS == 0
#define PIN_ADXL PIN_ADXL_X
#elif ADXL_AXIS == 1
#define PIN_ADXL PIN_ADXL_Y
#else
#define PIN_ADXL PIN_ADXL_Z
#endif

// ---------------- Calibration & Thresholds ----------------
#define SAMPLE_PERIOD_MS 10000UL
#define CT_A_PER_V       100.0f   // SCT-013 100A/1V (internal burden resistor)
#define CT_TURNS         1.0f     // Set to N if looping a single insulated AC wire N times
#define ADXL335_V_PER_G  0.300f   // ~300 mV/g ratiometric at ~3.0-3.1 V GY-61 regulator output
#define CUR_OFF_A        0.05f    // Kept at 0.05f on desk so ~0.8 A idle noise keeps Render live
#define CUR_IDLE_A       0.20f

// Bench LED thresholds (resting desk rms is ~0.02-0.03 g)
#define BENCH_RMS_AMBER  0.06f
#define BENCH_RMS_RED    0.18f
#define BENCH_DT_AMBER   2.0f
#define BENCH_DT_RED     4.5f

#define QUEUE_FILE       "/queue.ndjson"
#define QUEUE_TMP        "/queue.tmp"
#define QUEUE_MAX_BYTES  150000UL
#define FLUSH_BATCH      20
#define FLUSH_BATCHES_PER_CYCLE 5

OneWire oneWire(PIN_DS18B20);
DallasTemperature ds18(&oneWire);
ds_drift_t drift;
float window[DS_N];
float lastTemp = 25.0f, lastCur = 0.0f, lastCtMv = 0.0f, rmsEwma = 0.0f;
float benchBaseTemp = 25.0f;
int rmsN = 0, mountStreak = 0;
unsigned long lastSample = 0, lastWifiTry = 0, dropped = 0;
bool timeSet = false, fsOk = false, lastTempValid = false, benchHasBase = false;

// ---------------- Sensors ----------------
float readTemp() {
  ds18.requestTemperatures();
  float t = ds18.getTempCByIndex(0);
  if (t == DEVICE_DISCONNECTED_C || t < -50 || t > 150) {
    lastTempValid = false;
    Serial.println("WARN: DS18B20 not responding, reusing last value");
    return lastTemp;
  }
  lastTempValid = true;
  lastTemp = t;
  return t;
}

float readCurrent() {   // RMS about measured mean over 2000 samples (~10 mains cycles at 50 Hz)
  const int n = 2000;
  double sum = 0.0, sum2 = 0.0;
  for (int i = 0; i < n; i++) {
    double v = analogRead(PIN_CT);
    sum += v;
    sum2 += v * v;
    delayMicroseconds(100);
  }
  double mean = sum / n;
  double var = sum2 / n - mean * mean;
  float vrms = (float)sqrt(var > 0.0 ? var : 0.0) * (3.3f / 4095.0f);
  lastCtMv = vrms * 1000.0f;
  float a = (vrms * CT_A_PER_V) / CT_TURNS;
  return a < CUR_OFF_A ? 0.0f : a;
}

#if USE_ADXL335
bool adxl335Check() {
  double sum = 0.0;
  for (int i = 0; i < 64; i++) {
    sum += analogRead(PIN_ADXL);
    delay(2);
  }
  float v = (float)(sum / 64.0) * (3.3f / 4095.0f);
  Serial.printf("ADXL335 boot check (GPIO %d): %.2f V (expect ~1.50-2.10 V)\n", PIN_ADXL, v);
  return (v > 0.40f && v < 2.90f);
}

bool captureWindow() {
  // Pass 1: Sample 512 points at 3200 Hz (312.5 us interval, wrap-safe unsigned timing)
  uint32_t t0 = micros();
  double sum = 0.0;
  for (int i = 0; i < DS_N; i++) {
    uint32_t target = (uint32_t)i * 312UL + (uint32_t)(i >> 1);
    while ((uint32_t)(micros() - t0) < target) { }
    float raw = (float)analogRead(PIN_ADXL);
    window[i] = raw;
    sum += raw;
  }
  // Pass 2: Subtract window DC mean (removes ~1.65V bias + static 1g) and convert to g
  float mean = (float)(sum / DS_N);
  const float countsToG = (3.3f / 4095.0f) / ADXL335_V_PER_G;
  for (int i = 0; i < DS_N; i++) {
    window[i] = (window[i] - mean) * countsToG;
  }
  return true;
}
#else
bool captureWindow() {   // BENCH MODE: simulated vibration (shaft tone + noise)
  for (int i = 0; i < DS_N; i++) {
    window[i] = 0.05f * ((int)(esp_random() % 2001) - 1000) / 577.0f
              + 0.03f * sinf(2.0f * (float)M_PI * 29.95f * i / 3200.0f);
  }
  return true;
}
#endif

// ---------------- Time / Wi-Fi ----------------
uint32_t nowTs() {
  time_t t = time(nullptr);
  return t > 1700000000 ? (uint32_t)t : (uint32_t)(1700000000UL + millis() / 1000);
}

void wifiService() {
  if (WiFi.status() == WL_CONNECTED) {
    if (!timeSet && time(nullptr) > 1700000000) timeSet = true;
    if (!timeSet) configTime(0, 0, "pool.ntp.org", "time.google.com");
    return;
  }
  if (millis() - lastWifiTry > 15000) {
    lastWifiTry = millis();
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }
}

// ---------------- HTTP + Offline Queue ----------------
bool httpPost(const char *path, const char *body, String &resp) {
  if (WiFi.status() != WL_CONNECTED) return false;
  String url = String(SERVER_URL) + path;
  HTTPClient http;
  WiFiClientSecure sec;
  WiFiClient plain;
  bool ok;
  if (url.startsWith("https")) { sec.setInsecure(); ok = http.begin(sec, url); }
  else ok = http.begin(plain, url);
  if (!ok) return false;
  http.setTimeout(20000);
  http.addHeader("Content-Type", "application/json");
  int code = http.POST((uint8_t *)body, strlen(body));
  if (code == 200) resp = http.getString();
  else Serial.printf("WARN: HTTP POST %s returned %d\n", path, code);
  http.end();
  return code == 200;
}

void queueAppend(const char *json) {
  if (!fsOk) { dropped++; return; }
  File f = LittleFS.open(QUEUE_FILE, FILE_APPEND);
  if (!f) { dropped++; return; }
  if (f.size() > QUEUE_MAX_BYTES) { f.close(); dropped++; return; }
  f.println(json);
  f.close();
}

void handleResponse(const String &resp) {
  if (resp.indexOf("\"rebaseline_required\":true") >= 0) {
    ds_drift_reset(&drift); rmsN = 0; rmsEwma = 0; benchHasBase = false;
    String ack, path = String("/device/ack_rebaseline?machine_id=") + MACHINE_ID;
    httpPost(path.c_str(), "", ack);
    Serial.println("Rebaseline requested by server: drift state reset");
  }
}

void queueFlush() {
  if (!fsOk || WiFi.status() != WL_CONNECTED || !LittleFS.exists(QUEUE_FILE)) return;
  for (int round = 0; round < FLUSH_BATCHES_PER_CYCLE; round++) {
    File f = LittleFS.open(QUEUE_FILE, FILE_READ);
    if (!f) return;
    String batch = "[";
    int n = 0;
    while (f.available() && n < FLUSH_BATCH) {
      String line = f.readStringUntil('\n'); line.trim();
      if (line.length() < 2) continue;
      if (n) batch += ",";
      batch += line; n++;
    }
    if (n == 0) { f.close(); LittleFS.remove(QUEUE_FILE); return; }
    batch += "]";
    File tmp = LittleFS.open(QUEUE_TMP, FILE_WRITE);
    bool more = false;
    while (f.available()) {
      String line = f.readStringUntil('\n'); line.trim();
      if (line.length() > 1) { tmp.println(line); more = true; }
    }
    tmp.close(); f.close();
    String resp;
    if (!httpPost("/ingest", batch.c_str(), resp)) { LittleFS.remove(QUEUE_TMP); return; }
    LittleFS.remove(QUEUE_FILE);
    if (more) LittleFS.rename(QUEUE_TMP, QUEUE_FILE); else LittleFS.remove(QUEUE_TMP);
    Serial.printf("Flushed %d queued packets\n", n);
    handleResponse(resp);
    if (!more) return;
  }
}

// ---------------- Local Indication ----------------
int computeBenchTier(float rms, float temp_c, bool tempValid, float &tempRiseOut) {
  // Lock ambient room temperature once from the first genuine DS18B20 reading
  if (!benchHasBase && tempValid && temp_c > 5.0f && temp_c < 60.0f) {
    benchBaseTemp = temp_c;
    benchHasBase = true;
  }

  tempRiseOut = benchHasBase ? (temp_c - benchBaseTemp) : 0.0f;

  if (rms >= BENCH_RMS_RED || tempRiseOut >= BENCH_DT_RED) return 2;
  if (rms >= BENCH_RMS_AMBER || tempRiseOut >= BENCH_DT_AMBER) return 1;
  return 0;
}

void indicate(int tier) {
  digitalWrite(PIN_LED_G, tier == 0 ? HIGH : LOW);
  digitalWrite(PIN_LED_A, tier == 1 ? HIGH : LOW);
  digitalWrite(PIN_LED_R, tier == 2 ? HIGH : LOW);
  if (tier == 2) {
    digitalWrite(PIN_BUZZER, HIGH);
    delay(150);
    digitalWrite(PIN_BUZZER, LOW);
  } else {
    digitalWrite(PIN_BUZZER, LOW);
  }
}

// ---------------- Main ----------------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED_G, OUTPUT);
  pinMode(PIN_LED_A, OUTPUT);
  pinMode(PIN_LED_R, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_TEST, INPUT_PULLUP);

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_CT, ADC_11db);
  analogSetPinAttenuation(PIN_ADXL_X, ADC_11db);
  analogSetPinAttenuation(PIN_ADXL_Y, ADC_11db);
  analogSetPinAttenuation(PIN_ADXL_Z, ADC_11db);

  ds18.begin();
  ds18.setResolution(10);
  fsOk = LittleFS.begin(true);
  ds_drift_reset(&drift);

  // LED & buzzer power-on self-test
  for (int p : {PIN_LED_G, PIN_LED_A, PIN_LED_R}) { digitalWrite(p, HIGH); delay(250); digitalWrite(p, LOW); }
  digitalWrite(PIN_BUZZER, HIGH); delay(100); digitalWrite(PIN_BUZZER, LOW);

#if USE_ADXL335
  if (!adxl335Check()) {
    Serial.println("WARN: ADXL335 idle voltage out of range (check 3V3, GND, and GPIO 33 wiring)");
  }
#else
  Serial.println("BENCH MODE: ADXL335 disabled. Vibration is SIMULATED, machine_id=" MACHINE_ID);
#endif

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  lastWifiTry = millis();
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  Serial.printf("DriftSense node ready. Model thr_ae=%.4g thr_z=%.4g\n", DS_THR_AE, DS_THR_Z);
}

void loop() {
  wifiService();
  if (millis() - lastSample < SAMPLE_PERIOD_MS) { delay(50); return; }
  lastSample = millis();
  if (!timeSet) { Serial.println("Waiting for NTP time before sending..."); return; }

  float temp = readTemp();
  float cur = readCurrent();
  if (!captureWindow()) { Serial.println("WARN: vibration window capture failed"); return; }

  float f[12];
  float eHigh = ds_vib_features(window, f);
  f[10] = cur;
  f[11] = temp;

  // Non-wear events (never counted as wear by the backend)
  bool powerCut = (cur < CUR_OFF_A && lastCur >= 0.5f);
  bool mount = false;
  if (!powerCut && cur >= CUR_IDLE_A && rmsN >= 5 && f[0] > 3.0f * rmsEwma && mountStreak < 3) mount = true;
  mountStreak = mount ? mountStreak + 1 : 0;
  bool event = powerCut || mount;

  ds_out_t o;
  uint32_t tInf0 = micros();
  ds_device_step(&drift, f, event ? 0 : 1, &o);
  uint32_t inferUs = micros() - tInf0;

  if (!event) { rmsEwma = rmsN ? rmsEwma + 0.05f * (f[0] - rmsEwma) : f[0]; rmsN++; }
  lastCur = cur;

#if !USE_ADXL335
  { bool held = digitalRead(PIN_TEST) == LOW; o.ae = o.z = o.drift = 0; o.tier = held ? 2 : 0; o.wear = held; }
#endif

  const char *etype = powerCut ? "power_cut" : mount ? "mount_event" : o.wear ? "wear_drift" : "normal";
  static const char *tiers[3] = {"green", "amber", "red"};
  char json[640];
  snprintf(json, sizeof json,
           "{\"machine_id\":\"%s\",\"timestamp\":%lu,\"rms\":%.6g,\"kurtosis\":%.6g,\"crest_factor\":%.6g,\"current_a\":%.4g,\"temp_c\":%.4g,"
           "\"ae_error\":%.6g,\"z_score\":%.6g,\"drift_rate\":%.6g,\"event_type\":\"%s\",\"alert_tier\":\"%s\",\"power_cut\":%s,\"e_high\":%.6g}",
           MACHINE_ID, (unsigned long)nowTs(), f[0], f[1], f[2], cur, temp, o.ae, o.z, o.drift, etype, tiers[o.tier],
           powerCut ? "true" : "false", eHigh);

  Serial.println(json);

  float benchDeltaT = 0.0f;
#if BENCH_LED_MODE
  int ledTier = computeBenchTier(f[0], temp, lastTempValid, benchDeltaT);
#else
  int ledTier = o.tier;
#endif

  Serial.printf("DBG: infer_us=%lu free_heap=%u ct_mV=%.1f wifi=%d led=%s dT=%.2f\n",
                (unsigned long)inferUs, (unsigned)ESP.getFreeHeap(), lastCtMv,
                WiFi.status() == WL_CONNECTED ? 1 : 0, tiers[ledTier], benchDeltaT);
  indicate(ledTier);

  bool pending = fsOk && LittleFS.exists(QUEUE_FILE);
  if (!pending && WiFi.status() == WL_CONNECTED) {
    String resp;
    if (httpPost("/ingest", json, resp)) { handleResponse(resp); return; }
  }
  queueAppend(json);
  queueFlush();
  if (dropped) Serial.printf("WARN: queue full, %lu packets dropped\n", dropped);
}