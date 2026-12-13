"""Compile firmware/driftsense_node/ds_core.h on this PC and check it against the Python reference
(features, int8 autoencoder error, z, drift_rate, tier) on real CWRU windows. Needs gcc. Exit 0 = match."""
import os
import subprocess
import sys

import numpy as np

import common as C

SRC = os.path.join(C.ROOT, "firmware", "host_test", "test_core.c")
EXE = os.path.join(C.ART, "host_test_core")


def main():
    os.makedirs(C.ART, exist_ok=True)
    r = subprocess.run(["gcc", "-O2", "-o", EXE, SRC, "-lm"], capture_output=True, text=True)
    if r.returncode:
        sys.exit("gcc failed:\n" + r.stderr)
    rng = np.random.default_rng(3)
    _, ho = C.normal_split()
    fa = C.windows(C.load_de(os.path.join(C.DATA, "105.mat")))
    recs = [(w, *C.synth_phys(rng), 1) for w in ho[:25]]
    recs += [(ho[30] * 6.0, 2.5, 40.0, 0)]                                            # filtered-event style record: no state update
    recs += [((1 - a) * ho[40 + i] + a * fa[i], 2.5, 40 + 20 * a, 1) for i, a in enumerate(np.linspace(0.05, 1, 25))]
    text = "\n".join(" ".join("%.9g" % v for v in w) + " %.9g %.9g %d" % (c, t, u) for w, c, t, u in recs)
    out = subprocess.run([EXE], input=text, capture_output=True, text=True).stdout.strip().splitlines()
    if len(out) != len(recs):
        sys.exit("C program returned %d rows, expected %d" % (len(out), len(recs)))

    model = C.load_model()
    dev = C.Device(model)
    worst = {"feat": 0.0, "e_high": 0.0, "ae": 0.0, "z": 0.0, "drift": 0.0}
    tier_bad = 0
    for (w, c, t, u), line in zip(recs, out):
        v = [float(x) for x in line.split()]
        rms, kurt, crest, e = C.vib_features(w)
        feat = C.feat_vec(rms, kurt, crest, e, c, t)
        ae, z, drift, tier, _ = dev.step(feat, update=bool(u))
        worst["feat"] = max(worst["feat"], float(np.max(np.abs(np.array(v[:12]) - feat) / (np.abs(feat) * 1e-3 + 1e-3))))
        worst["e_high"] = max(worst["e_high"], abs(v[12] - C.E_HIGH_SCALE * (e[5] + e[6])) / (C.E_HIGH_SCALE * (e[5] + e[6]) + 1e-12))
        worst["ae"] = max(worst["ae"], abs(v[13] - ae) / (abs(ae) + 1e-3))
        worst["z"] = max(worst["z"], abs(v[14] - z) / (abs(z) + 1e-3))
        worst["drift"] = max(worst["drift"], abs(v[15] - drift) / (abs(drift) + 1e-3))
        tier_bad += int(int(v[16]) != ("green", "amber", "red").index(tier))
    print("records: %d | worst relative error  features(scaled) %.2g  e_high %.2g  ae %.2g  z %.2g  drift %.2g | tier mismatches %d" % (
        len(recs), worst["feat"], worst["e_high"], worst["ae"], worst["z"], worst["drift"], tier_bad))
    ok = worst["feat"] < 1 and worst["e_high"] < 5e-3 and worst["ae"] < 5e-3 and worst["z"] < 5e-3 and worst["drift"] < 2e-2 and tier_bad == 0
    print("FIRMWARE MATCHES PYTHON" if ok else "MISMATCH - do not flash")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
