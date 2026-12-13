import argparse
import random
import sys
import time

import requests


def main():
    ap = argparse.ArgumentParser(description="DriftSense scripted scenario replay (SIMULATED data)")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--speed", type=float, default=1.0, help="1 = one packet/sec; 20 = fast")
    ap.add_argument("--machine", default="loom_03")
    ap.add_argument("--no-seed", action="store_true", help="skip /demo/reset + /demo/seed")
    ap.add_argument("--auto-human", action="store_true", help="auto tap/approve/close (for tests)")
    ap.add_argument("--rng", type=int, default=42)
    a = ap.parse_args()

    url = a.url.rstrip("/")
    mid = a.machine
    delay = 1.0 / max(a.speed, 0.01)
    rng = random.Random(a.rng)
    clock = [int(time.time())]
    t0 = clock[0]
    checks = []

    def n(x, s):
        return rng.gauss(x, s)

    def check(name, ok):
        checks.append(bool(ok))
        print(f"   {'PASS' if ok else 'FAIL'}  {name}")

    def tick():
        clock[0] += 10
        return clock[0]

    def mk(**kw):
        d = dict(
            machine_id=mid, timestamp=tick(),
            rms=n(0.30, 0.015), kurtosis=n(3.0, 0.1), crest_factor=n(3.2, 0.1),
            current_a=max(0.0, n(2.5, 0.07)), temp_c=n(40.0, 0.3),
            ae_error=abs(n(0.05, 0.005)), z_score=0.0, drift_rate=0.0,
            event_type="normal", alert_tier="green", power_cut=False,
            e_high=abs(n(0.05, 0.004)),
        )
        d.update(kw)
        return d

    def post(path, body=None, params=None):
        r = requests.post(url + path, json=body, params=params, timeout=15)
        return r

    def status():
        return requests.get(url + "/status", params={"machine_id": mid}, timeout=15).json()

    def show(p, r):
        print(f"   t+{p['timestamp'] - t0:>4}s I={p['current_a']:>4.1f}A rms={p['rms']:.2f} "
              f"T={p['temp_c']:>4.1f} dev={p['alert_tier']:<5} -> {r['action']:<34} "
              f"backend={r.get('tier', '-')}")

    def stream(pkts):
        out = []
        for p in pkts:
            r = post("/ingest", p)
            if r.status_code != 200:
                print("   INGEST ERROR", r.status_code, r.text)
                sys.exit(2)
            res = r.json()["results"][0]
            show(p, res)
            out.append(res)
            time.sleep(delay)
        return out

    def burst(pkts):
        r = post("/ingest", pkts)
        if r.status_code != 200:
            print("   INGEST ERROR", r.status_code, r.text)
            sys.exit(2)
        body = r.json()
        for p, res in zip(sorted(pkts, key=lambda x: x["timestamp"]), body["results"]):
            show(p, res)
        time.sleep(delay)
        return body

    def phase(title):
        print(f"\n== {title}")

    def human_flow():
        inc = status()["active_incident"]
        check("incident open before human step", inc is not None)
        if inc is None:
            return
        post("/worker/checkin", {"machine_id": mid, "tap_code": 1})
        r = post("/owner/approve", {"machine_id": mid, "approved": True}).json()
        check("Agent 2 fired only after owner approval",
              inc["agent2_output"] is None and r.get("status") == "approved_agent2_triggered")
        r = post("/owner/approve", {"machine_id": mid, "approved": True}).json()
        check("repeat approve did not re-fire Agent 2", r.get("status") == "already_approved")
        a2 = status()["active_incident"]["agent2_output"]
        print(f"   Agent 2 output ({a2.get('badge', 'LIVE')}): slot={a2.get('scheduled_slot')}")
        r = post("/ticket/close", {"machine_id": mid, "mechanic_label": "bearing_worn"})
        check("ticket closed -> weak label stored", r.status_code == 200)
        post("/device/ack_rebaseline", params={"machine_id": mid})

    print(f"DriftSense simulator -> {url}  (all data SIMULATED)")
    if not a.no_seed:
        post("/demo/reset", params={"machine_id": mid})
        s = post("/demo/seed", params={"machine_id": mid}).json()
        phase("0. warm start (synthetic healthy baseline)")
        check("seed warmed 3 load buckets", len(s.get("baseline_n", {})) == 3)

    phase("1. normal running")
    stream([mk() for _ in range(12)])

    phase("2. idle / lunch break (creates a repair window)")
    stream([mk(current_a=max(0.0, n(0.1, 0.01)), rms=n(0.10, 0.01), temp_c=n(36.0, 0.3)) for _ in range(6)])

    phase("3. heavy-load surge (device alarms, backend must stay GREEN)")
    res = stream([mk(current_a=n(6.5, 0.15), rms=n(0.45, 0.02), temp_c=n(42.0, 0.3),
                     ae_error=0.14, z_score=4.0, alert_tier="amber") for _ in range(12)])
    check("heavy load stayed green, no wear hits",
          all(r.get("tier") == "green" and not r.get("wear_hit") for r in res))

    phase("4. sensor remount spike")
    res = stream([mk(event_type="mount_event", rms=n(1.4, 0.1), kurtosis=6.0, alert_tier="amber") for _ in range(2)])
    check("mount_event filtered", all(r["action"] == "filtered_non_wear" for r in res))

    phase("5. power cut")
    res = stream([mk(event_type="power_cut", power_cut=True, current_a=0.0, rms=0.0, temp_c=38.0,
                     alert_tier="amber") for _ in range(2)])
    check("power_cut filtered", all(r["action"] == "filtered_non_wear" for r in res))

    phase("6. offline burst (8 packets, shuffled, one POST)")
    pk = [mk() for _ in range(8)]
    rng.shuffle(pk)
    body = burst(pk)
    check("burst accepted in order, no incident",
          body["processed"] == 8 and all(r["action"] == "logged" for r in body["results"]))

    phase("7. slow wear-drift ramp")
    steps = 18
    ramp = []
    for i in range(steps):
        p = i / (steps - 1)
        tier = "green" if p < 0.3 else ("amber" if p < 0.7 else "red")
        ramp.append(mk(rms=n(0.30 + 0.5 * p, 0.01), e_high=0.05 + 0.09 * p + abs(n(0, 0.002)),
                       temp_c=40.0 + 20.0 * p + n(0, 0.1), drift_rate=0.01 + 0.07 * p,
                       ae_error=0.05 + 0.4 * p, z_score=0.5 + 5.0 * p,
                       event_type="wear_drift", alert_tier=tier))
    res = stream(ramp)
    opened = [r for r in res if r["action"] == "incident_opened_agent1_triggered"]
    check("exactly one incident opened (credit lock)", len(opened) == 1)
    check("backend tier escalated to red", res[-1].get("tier") == "red")

    phase("8. human loop")
    if a.auto_human:
        human_flow()
    else:
        print("   Incident is open. In the dashboard or /docs: worker tap -> owner approve YES -> ticket close.")
        try:
            input("   Press Enter when done (or to auto-complete)... ")
        except EOFError:
            pass
        if status()["active_incident"] is not None:
            print("   Incident still open -> auto-completing the human steps.")
            human_flow()

    phase("9. repaired, smoother machine (must stay GREEN)")
    res = stream([mk(rms=n(0.26, 0.01), drift_rate=-0.02, temp_c=n(40.0, 0.2)) for _ in range(10)])
    s = status()
    check("repaired machine stayed green, no new incident",
          all(r.get("tier") == "green" for r in res) and s["active_incident"] is None)

    ok = sum(checks)
    print(f"\n{ok}/{len(checks)} checks passed")
    sys.exit(0 if ok == len(checks) else 1)


if __name__ == "__main__":
    main()