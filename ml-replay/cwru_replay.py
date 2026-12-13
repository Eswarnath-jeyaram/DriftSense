"""Stream CWRU-derived packets to POST /ingest (same SensorPacket schema as backend/main.py).

Sequence: normal baseline (97.mat held-out windows) -> injected mount_event + power_cut (must be filtered)
-> more normal -> gradual blend into the fault recording (105.mat) -> sustained wear_drift.

REAL: vibration windows (CWRU), features, autoencoder error, z-score, drift_rate (computed exactly as firmware does).
SIMULATED: current_a, temp_c (CWRU has neither; temp ramps 40 -> 64 C during the blend), the mount/power-cut spikes,
and the blend itself (time-domain mix of two real recordings). Run:  python cwru_replay.py --speed 5
"""
import argparse
import sys
import time

import numpy as np
import requests

import common as C

BASE_N, POST_N, RAMP_N, HOLD_N = 45, 8, 45, 5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--speed", type=float, default=2.0, help="packets per second")
    ap.add_argument("--machine", default="loom_03")
    ap.add_argument("--no-reset", action="store_true", help="keep existing backend state (default: reset machine)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    url, mid, delay = a.url.rstrip("/"), a.machine, 1.0 / max(a.speed, 0.01)
    rng = np.random.default_rng(a.seed)
    model = C.load_model()
    dev = C.Device(model)
    _, ho = C.normal_split()
    import os
    fa = C.windows(C.load_de(os.path.join(C.DATA, "105.mat")))
    need = BASE_N + POST_N + RAMP_N + HOLD_N
    nrm = lambda i: ho[i % len(ho)]
    clock = [int(time.time()) - 10 * (need + 8)]
    checks = []

    def check(name, ok):
        checks.append(bool(ok))
        print("   %s  %s" % ("PASS" if ok else "FAIL", name))

    def packet(w, cur, temp, etype="normal", power_cut=False, update=True):
        rms, kurt, crest, e = C.vib_features(w)
        feat = C.feat_vec(rms, kurt, crest, e, cur, temp)
        ae, z, drift, tier, et = dev.step(feat, update=update)
        clock[0] += 10
        return {
            "machine_id": mid, "timestamp": clock[0], "rms": rms, "kurtosis": kurt, "crest_factor": crest,
            "current_a": cur, "temp_c": temp, "ae_error": ae, "z_score": z, "drift_rate": drift,
            "event_type": etype if etype != "normal" else et, "alert_tier": tier, "power_cut": power_cut,
            "e_high": C.E_HIGH_SCALE * (e[5] + e[6]),
        }

    def send(p, tag):
        r = requests.post(url + "/ingest", json=p, timeout=15)
        if r.status_code != 200:
            print("INGEST ERROR", r.status_code, r.text)
            sys.exit(2)
        res = r.json()["results"][0]
        print("   %-8s I=%.1fA T=%4.1fC rms=%.3f ae=%7.2f dev=%-5s %-10s -> %-32s backend=%s" % (
            tag, p["current_a"], p["temp_c"], p["rms"], p["ae_error"], p["alert_tier"], p["event_type"],
            res["action"], res.get("tier", "-")))
        time.sleep(delay)
        return res

    def phys():
        return float(rng.normal(C.I_MEAN, C.I_SD)), float(rng.normal(C.T_MEAN, C.T_SD))

    print("CWRU replay -> %s  (vibration REAL; current/temp/spikes SIMULATED)" % url)
    if not a.no_reset:
        requests.post(url + "/demo/reset", params={"machine_id": mid}, timeout=15)

    print("\n== 1. normal baseline (CWRU 97.mat, %d windows)" % BASE_N)
    res = [send(packet(nrm(i), *phys()), "normal") for i in range(BASE_N)]
    check("baseline stayed green, no incident", all(r.get("tier") == "green" for r in res[15:]))

    print("\n== 2. injected sensor-remount spikes (6x amplitude) and power cuts")
    res = []
    for i in range(2):
        cur, tmp = phys()
        res.append(send(packet(nrm(BASE_N + i) * 6.0, cur, tmp, "mount_event", update=False), "mount"))
    check("mount_event filtered", all(r["action"] == "filtered_non_wear" for r in res))
    res = []
    for i in range(2):
        _, tmp = phys()
        res.append(send(packet(rng.normal(0, 1e-4, C.N), 0.0, tmp, "power_cut", True, update=False), "powercut"))
    check("power_cut filtered", all(r["action"] == "filtered_non_wear" for r in res))

    print("\n== 3. normal again")
    res = [send(packet(nrm(BASE_N + 2 + i), *phys()), "normal") for i in range(POST_N)]
    check("still green after filtered events", all(r.get("tier") == "green" for r in res))

    print("\n== 4. gradual blend into fault (105.mat) with rising temperature")
    opened, res = [], []
    for i in range(RAMP_N + HOLD_N):
        al = min(1.0, (i + 1) / RAMP_N)
        w = (1 - al) * nrm(BASE_N + POST_N + 2 + i) + al * fa[i % len(fa)]
        cur, _ = phys()
        temp = C.T_MEAN + 24.0 * al + float(rng.normal(0, 0.1))
        r = send(packet(w, cur, temp), "a=%.2f" % al)
        res.append(r)
        if r["action"] == "incident_opened_agent1_triggered":
            opened.append(al)
    check("exactly one incident opened (credit lock)", len(opened) == 1)
    if opened:
        print("   incident opened at blend alpha = %.2f" % opened[0])
    check("backend tier left green during the ramp", any(r.get("tier") in ("amber", "red") for r in res))
    st = requests.get(url + "/status", params={"machine_id": mid}, timeout=15).json()
    check("backend logged both filtered event types", len(st["rejected_events"]) >= 4)

    print("\n%d/%d checks passed" % (sum(checks), len(checks)))
    sys.exit(0 if all(checks) else 1)


if __name__ == "__main__":
    main()
