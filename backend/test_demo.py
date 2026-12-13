"""Checks POST /demo/play end to end (server must be running in dry-run mode). Expected: all PASS."""
import sys
import time

import requests

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
M = "loom_03"
res = []


def check(name, ok):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name)


def get(path, **p):
    return requests.get(URL + path, params=p, timeout=15).json()


r = requests.post(URL + "/demo/play", params={"machine_id": M, "delay": 0.0}, timeout=15)
check("play starts", r.status_code == 200)
check("second play refused while running", requests.post(URL + "/demo/play", params={"machine_id": M}, timeout=15).status_code == 409)

t0 = time.time()
while time.time() - t0 < 60 and not get("/demo/state")["waiting"]:
    time.sleep(0.2)
st = get("/status", machine_id=M)
check("waits for the human with exactly one incident open", get("/demo/state")["waiting"] and st["active_incident"] is not None)
check("rejected events recorded (remount + power cut)", len(st["rejected_events"]) >= 4)
check("agent 1 cards present (dry run)", set(st["active_incident"]["agent1_response"]["cards"]) == {"en", "ta", "kn", "hi"})

requests.post(URL + "/worker/checkin", json={"machine_id": M, "tap_code": 1}, timeout=15)
a = requests.post(URL + "/owner/approve", json={"machine_id": M, "approved": True}, timeout=15).json()
check("owner YES triggers agent 2 once", a["status"] == "approved_agent2_triggered")
check("ticket closes", requests.post(URL + "/ticket/close", json={"machine_id": M, "mechanic_label": "bearing_worn"}, timeout=15).status_code == 200)

t0 = time.time()
while time.time() - t0 < 60 and get("/demo/state")["running"]:
    time.sleep(0.2)
st = get("/status", machine_id=M)
check("demo finished", not get("/demo/state")["running"])
check("repaired machine stayed green, no new incident", st["current_tier"] == "green" and st["active_incident"] is None)
print("\n%d/%d passed" % (sum(res), len(res)))
sys.exit(0 if all(res) else 1)
