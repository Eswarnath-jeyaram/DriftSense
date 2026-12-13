// DriftSense core: 12 features + 12-8-4-8-12 int8 autoencoder + drift/tier logic. Plain C, no Arduino deps,
// so it is also compiled and verified on a PC against ml-replay/common.py (see ml-replay/verify_firmware.py).
#pragma once
#include <math.h>
#include <stdint.h>
#include <string.h>
#include "model_weights.h"

#define DS_N 512                 // window length, 3.2 kHz -> 160 ms, 6.25 Hz per bin
#define DS_NVIB 10               // features 0..9 are vibration (rms, kurt, crest, 7 log band energies)
static const int DS_BLO[7] = {2, 8, 16, 32, 48, 80, 160};     // band k = bins [BLO[k], BHI[k])
static const int DS_BHI[7] = {8, 16, 32, 48, 80, 160, 256};    // 10-50, 50-100, 100-200, 200-300, 300-500, 500-1000, 1000-1600 Hz

static float ds_re[DS_N], ds_im[DS_N];
static float ds_cs[DS_N / 2], ds_sn[DS_N / 2];
static int ds_tw_ready = 0;

static void ds_fft(void) {       // in-place radix-2 on ds_re/ds_im
  if (!ds_tw_ready) {
    for (int k = 0; k < DS_N / 2; k++) { ds_cs[k] = cosf(-2.0f * (float)M_PI * k / DS_N); ds_sn[k] = sinf(-2.0f * (float)M_PI * k / DS_N); }
    ds_tw_ready = 1;
  }
  for (int i = 1, j = 0; i < DS_N; i++) {
    int bit = DS_N >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { float t = ds_re[i]; ds_re[i] = ds_re[j]; ds_re[j] = t; t = ds_im[i]; ds_im[i] = ds_im[j]; ds_im[j] = t; }
  }
  for (int len = 2; len <= DS_N; len <<= 1) {
    int half = len >> 1, step = DS_N / len;
    for (int i = 0; i < DS_N; i += len)
      for (int k = 0; k < half; k++) {
        float wr = ds_cs[k * step], wi = ds_sn[k * step];
        int a = i + k, b = a + half;
        float tr = ds_re[b] * wr - ds_im[b] * wi, ti = ds_re[b] * wi + ds_im[b] * wr;
        ds_re[b] = ds_re[a] - tr; ds_im[b] = ds_im[a] - ti; ds_re[a] += tr; ds_im[a] += ti;
      }
  }
}

// x: DS_N samples in g. Fills f[0..9]; returns e_high = 1000 * (band5 + band6 raw energy) for the backend.
static float ds_vib_features(const float *x, float *f) {
  float mean = 0;
  for (int i = 0; i < DS_N; i++) mean += x[i];
  mean /= DS_N;
  float p = 0, p4 = 0, pk = 0;
  for (int i = 0; i < DS_N; i++) {
    float d = x[i] - mean, d2 = d * d;
    ds_re[i] = d; ds_im[i] = 0;
    p += d2; p4 += d2 * d2;
    if (fabsf(d) > pk) pk = fabsf(d);
  }
  p /= DS_N; p4 /= DS_N;
  float rms = sqrtf(p);
  f[0] = rms;
  f[1] = p > 0 ? p4 / (p * p) : 0;
  f[2] = rms > 0 ? pk / rms : 0;
  ds_fft();
  float e[7];
  for (int b = 0; b < 7; b++) {
    float s = 0;
    for (int k = DS_BLO[b]; k < DS_BHI[b]; k++) { float m2 = ds_re[k] * ds_re[k] + ds_im[k] * ds_im[k]; s += m2 / ((float)DS_N * DS_N); }
    e[b] = s;
    f[3 + b] = log10f(s + 1e-12f);
  }
  return DS_E_HIGH_SCALE * (e[5] + e[6]);
}

// Autoencoder forward pass (int8 weights, float activations). feat: raw 12 features. Returns MSE; *zmax = max |z| over vibration features.
static float ds_score(const float *feat, float *zmax) {
  const int8_t *W[4] = {DS_W1, DS_W2, DS_W3, DS_W4}, *B[4] = {DS_B1, DS_B2, DS_B3, DS_B4};
  float x[12], a[12], b[12];
  *zmax = 0;
  for (int i = 0; i < 12; i++) { x[i] = (feat[i] - DS_MEAN[i]) / DS_STD[i]; a[i] = x[i]; if (i < DS_NVIB && fabsf(x[i]) > *zmax) *zmax = fabsf(x[i]); }
  for (int l = 0; l < DS_NL; l++) {
    int ni = DS_DIMS[l], no = DS_DIMS[l + 1];
    for (int o = 0; o < no; o++) {
      float acc = B[l][o] * DS_SB[l], s = 0;
      for (int i = 0; i < ni; i++) s += a[i] * W[l][i * no + o];
      acc += s * DS_SW[l];
      b[o] = (l < DS_NL - 1 && acc < 0) ? 0 : acc;
    }
    memcpy(a, b, no * sizeof(float));
  }
  float mse = 0;
  for (int i = 0; i < 12; i++) mse += (a[i] - x[i]) * (a[i] - x[i]);
  return mse / 12.0f;
}

typedef struct { float f, s; int init; } ds_drift_t;
typedef struct { float ae, z, drift; int tier; int wear; } ds_out_t;   // tier 0 green, 1 amber, 2 red

static void ds_drift_reset(ds_drift_t *d) { d->init = 0; d->f = d->s = 0; }

// update=0 for filtered events (mount/power cut): score without touching the drift state.
static void ds_device_step(ds_drift_t *d, const float *feat, int update, ds_out_t *o) {
  o->ae = ds_score(feat, &o->z);
  float f = d->f, s = d->s;
  if (!d->init) f = s = o->ae;
  f += DS_ALPHA_F * (o->ae - f);
  s += DS_ALPHA_S * (o->ae - s);
  if (update) { d->f = f; d->s = s; d->init = 1; }
  o->drift = (f - s) / DS_THR_AE;
  o->tier = (o->ae > DS_THR_AE) + (o->z > DS_THR_Z);
  o->wear = (o->tier > 0 && o->drift > 0);
}
