import sys
import time

import requests

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
M = "loom_03"
_t = [int(time.time()) + 1000]
results = []


def nxt():
    _t[0] += 10
    return _t[0]


def pkt(ts, **kw):
    d = dict(machine_id=M, timestamp=ts, rms=0.30, kurtosis=3.0, crest_factor=3.2,
             current_a=2.5, temp_c=40.0, ae_error=0.05, z_score=0.0, drift_rate=0.0,
             event_type="normal", alert_tier="green", power_cut=False, e_high=0.05)
    d.update(kw)
    return d


def post(path, body=None, params=None):
    return requests.post(URL + path, json=body, params=params)


def status():
    return requests.get(URL + "/status", params={"machine_id": M}).json()


def check(name, cond):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name)


post("/demo/reset")
seed = post("/demo/seed").json()
check("seed warms 3 baselines", len(seed["baseline_n"]) == 3)

check("worker tap w/o incident -> 400", post("/worker/checkin", {"machine_id": M, "tap_code": 1}).status_code == 400)
check("ticket close w/o incident -> 400", post("/ticket/close", {"machine_id": M, "mechanic_label": "x"}).status_code == 400)

t = nxt()
r = post("/ingest", pkt(t, event_type="mount_event")).json()
check("mount_event filtered", r["results"][0]["action"] == "filtered_non_wear")
r = post("/ingest", pkt(t, event_type="mount_event")).json()
check("replayed timestamp deduped", r["results"][0]["action"] == "duplicate_ignored")
r = post("/ingest", pkt(nxt(), event_type="power_cut", power_cut=True, current_a=0.0)).json()
check("power_cut filtered", r["results"][0]["action"] == "filtered_non_wear")

r = post("/ingest", pkt(nxt(), current_a=6.5, rms=0.45, drift_rate=0.02, temp_c=42.0)).json()
check("heavy-load surge stays green", r["results"][0]["tier"] == "green" and not r["results"][0]["wear_hit"])

base = _t[0]
burst = [pkt(base + 10 * i, rms=0.5, e_high=0.09, drift_rate=0.05, temp_c=53.0 + i,
             event_type="wear_drift", alert_tier="amber") for i in (4, 2, 1, 3)]  # unsorted
r = post("/ingest", burst).json()
_t[0] = base + 50
acts = [x["action"] for x in r["results"]]
check("offline burst sorted; incident opens on 3rd hit",
      acts == ["logged", "logged", "incident_opened_agent1_triggered", "logged"])

s = status()
check("one active incident, backend tier amber", s["active_incident"] is not None and s["current_tier"] == "amber")
check("ticket close before approval -> 409", post("/ticket/close", {"machine_id": M, "mechanic_label": "x"}).status_code == 409)
r = post("/worker/checkin", {"machine_id": M, "tap_code": 1}).json()
check("worker tap raises confidence only", r["incident"]["confidence"] == "high")

check("approve -> Agent 2 once", post("/owner/approve", {"machine_id": M, "approved": True}).json()["status"] == "approved_agent2_triggered")
check("repeat approve -> no re-fire", post("/owner/approve", {"machine_id": M, "approved": True}).json()["status"] == "already_approved")
check("contradicting approve -> 409", post("/owner/approve", {"machine_id": M, "approved": False}).status_code == 409)

r = post("/ticket/close", {"machine_id": M, "mechanic_label": "bearing_worn"})
s = status()
check("ticket close -> weak label + rebaseline", r.status_code == 200 and s["active_incident"] is None and s["rebaseline_required"])

r = post("/ingest", [pkt(nxt(), rms=0.28, drift_rate=-0.02, temp_c=40.0 + i * 0.1) for i in range(5)]).json()
check("repaired/smoother stays green", all(x["tier"] == "green" for x in r["results"]) and status()["active_incident"] is None)

w = status()["idle_windows"]
check("idle windows collapsed to {start,end}", len(w) == 1 and w[0]["duration_s"] > 0 and "end" in w[0])

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)