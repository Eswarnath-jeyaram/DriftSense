"""Shared feature + model code: CWRU -> 12 features -> 12-8-4-8-12 autoencoder.

Feature vector (order is a contract with firmware/ds_features.h):
  0 rms  1 kurtosis (non-excess)  2 crest factor
  3..9  log10(band energy + 1e-12) for 7 bands (10-50,50-100,100-200,200-300,300-500,500-1000,1000-1600 Hz)
  10 current_a  11 temp_c
Band energy = sum over rfft bins of (|X_k|/N)^2, window = 512 samples @ 3.2 kHz, DC removed, no taper.
e_high (500-1600 Hz, sent to the backend) = band5 + band6 raw energies.
CWRU has NO current/temperature: features 10/11 are SYNTHETIC (fixed healthy distribution) and carry
no fault information. All reported detection numbers therefore come from vibration features only.
"""
import os

import numpy as np
from scipy.io import loadmat
from scipy.signal import resample_poly

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.environ.get("DS_CWRU_DIR", os.path.join(HERE, "data", "cwru"))
ART = os.path.join(HERE, "artifacts")

FS, N, STEP = 3200, 512, 256            # CWRU 12 kHz is resampled to 3.2 kHz (x4/15)
DF = FS / N                             # 6.25 Hz per bin
BANDS = [(10, 50), (50, 100), (100, 200), (200, 300), (300, 500), (500, 1000), (1000, 1600)]
BAND_BINS = [(int(np.ceil(lo / DF)), int(np.ceil(hi / DF))) for lo, hi in BANDS]   # [lo, hi) bins
NVIB = 10                               # features 0..9 are vibration-derived
I_MEAN, I_SD, T_MEAN, T_SD = 2.5, 0.07, 40.0, 0.3
DIMS = [12, 8, 4, 8, 12]
EPS = 1e-12


def load_de(path):
    d = loadmat(path)
    key = next(k for k in d if k.endswith("DE_time"))
    return resample_poly(d[key].ravel().astype(np.float64), 4, 15)


def windows(y):
    return np.lib.stride_tricks.sliding_window_view(y, N)[::STEP].copy()


def vib_features(w):
    x = w - w.mean()
    p = float(np.mean(x * x))
    rms = float(np.sqrt(p))
    kurt = float(np.mean(x ** 4) / (p * p)) if p > 0 else 0.0
    crest = float(np.max(np.abs(x)) / rms) if rms > 0 else 0.0
    P = (np.abs(np.fft.rfft(x)) / N) ** 2
    e = [float(P[a:b].sum()) for a, b in BAND_BINS]
    return rms, kurt, crest, e


def feat_vec(rms, kurt, crest, e, cur, temp):
    return np.array([rms, kurt, crest] + [np.log10(v + EPS) for v in e] + [cur, temp])


def synth_phys(rng):
    return rng.normal(I_MEAN, I_SD), rng.normal(T_MEAN, T_SD)


def feats_from_windows(W, rng):
    return np.array([feat_vec(*vib_features(w), *synth_phys(rng)) for w in W])


def normal_split():
    """First 70% of normal windows = train, rest = held-out (2-window gap, no shared samples)."""
    W = windows(load_de(os.path.join(DATA, "97.mat")))
    cut = int(len(W) * 0.7)
    return W[:cut], W[cut + 2:]


def forward(X, Ws, bs):
    a = X
    for i, (W, b) in enumerate(zip(Ws, bs)):
        a = a @ W + b
        if i < len(Ws) - 1:
            a = np.maximum(a, 0)
    return a


def ae_err(X, Ws, bs):
    return np.mean((forward(X, Ws, bs) - X) ** 2, axis=-1)


E_HIGH_SCALE = 1000.0                   # backend e_high = 1000 * (band5 + band6 raw energy); keeps values >> backend sd floor
ALPHA_F, ALPHA_S = 0.3, 0.05            # drift_rate = (EWMA_fast(ae) - EWMA_slow(ae)) / thr_ae
NL = len(DIMS) - 1


def quantize(Ws, bs):
    """Per-layer symmetric int8 weights and biases: value = q * scale. 256 weights + 32 biases = 288 bytes."""
    q = {}
    for i, (W, b) in enumerate(zip(Ws, bs), 1):
        sw = float(np.max(np.abs(W))) / 127.0 or 1.0
        sb = float(np.max(np.abs(b))) / 127.0 or 1.0
        q["Wq%d" % i] = np.clip(np.round(W / sw), -127, 127).astype(np.int8)
        q["bq%d" % i] = np.clip(np.round(b / sb), -127, 127).astype(np.int8)
        q["sw%d" % i] = np.float32(sw)
        q["sb%d" % i] = np.float32(sb)
    return q


def load_model():
    m = np.load(os.path.join(ART, "model.npz"))
    Ws = [m["Wq%d" % i].astype(np.float64) * float(m["sw%d" % i]) for i in range(1, NL + 1)]
    bs = [m["bq%d" % i].astype(np.float64) * float(m["sb%d" % i]) for i in range(1, NL + 1)]
    return {"Ws": Ws, "bs": bs, "mean": m["mean"].astype(np.float64), "std": m["std"].astype(np.float64),
            "thr_ae": float(m["thr_ae"]), "thr_z": float(m["thr_z"])}


def score(feat, model):
    """(ae_error, zmax over the 10 vibration features) for one raw 12-feature vector."""
    x = (np.asarray(feat) - model["mean"]) / model["std"]
    return float(ae_err(x, model["Ws"], model["bs"])), float(np.max(np.abs(x[:NVIB])))


class Device:
    """Mirror of firmware/ds_core.h device logic (drift EWMAs + two-vote tier)."""

    def __init__(self, model):
        self.m, self.f, self.s = model, None, None

    def reset(self):
        self.f = self.s = None

    def step(self, feat, update=True):
        ae, z = score(feat, self.m)
        f, s_ = (ae, ae) if self.f is None else (self.f, self.s)
        f += ALPHA_F * (ae - f)
        s_ += ALPHA_S * (ae - s_)
        if update:
            self.f, self.s = f, s_
        drift = (f - s_) / self.m["thr_ae"]
        votes = int(ae > self.m["thr_ae"]) + int(z > self.m["thr_z"])
        tier = ("green", "amber", "red")[votes]
        etype = "wear_drift" if (votes > 0 and drift > 0) else "normal"
        return ae, z, drift, tier, etype
