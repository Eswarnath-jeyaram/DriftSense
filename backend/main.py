import json
import math
import os
import random
import sqlite3
import threading
import time
from typing import List, Optional, Union

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import lyzr_agents

app = FastAPI(title="DriftSense Gatekeeper API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- config (env-overridable) ----------------
DRY_RUN_LYZR = os.getenv("DRY_RUN_LYZR", "1") != "0"
LYZR_SUPERFLOW_URL = os.getenv("LYZR_SUPERFLOW_URL", "")
LYZR_API_KEY = os.getenv("LYZR_API_KEY", "")
DB_PATH = os.getenv("DRIFTSENSE_DB", "driftsense.db")

PERSISTENCE_WINDOW = int(os.getenv("PERSISTENCE_WINDOW", "1"))
OFF_A = float(os.getenv("OFF_A", "0.05"))      # below = OFF (ignored for wear)
IDLE_A = float(os.getenv("IDLE_A", "0.2"))     # below = idle/off window for repairs
HEAVY_A = float(os.getenv("HEAVY_A", "5.0"))   # at/above = HEAVY_LOAD bucket (tune to rig)
Z_SURGE = float(os.getenv("Z_SURGE", "3.0"))   # per-bucket rms z-score for vibration surge
Z_HF = float(os.getenv("Z_HF", "2.0"))         # per-bucket e_high z-score
DT_MIN_C = float(os.getenv("DT_MIN_C", "12.0"))  # temp rise over frozen baseline
BASE_MIN = 2         # samples before a bucket z-score is trusted
BASE_MAX = 30        # baseline freezes after this many samples
TEMP_BASE_N = 10
HISTORY_MAX = 200
REJECT_COOLDOWN_S = 3600   # after owner rejects, don't reopen for this long (credit guard)

# ---------------- frozen contracts ----------------
class SensorPacket(BaseModel):
    machine_id: str = "loom_03"
    timestamp: int
    rms: float
    kurtosis: float
    crest_factor: float
    current_a: float
    temp_c: float
    ae_error: float
    z_score: float
    drift_rate: float
    event_type: str = Field(..., pattern="^(normal|mount_event|power_cut|wear_drift)$")
    alert_tier: str = Field(..., pattern="^(green|amber|red)$")
    power_cut: bool = False
    e_high: Optional[float] = None   # ADDITIVE optional: 500-1600 Hz band energy


class WorkerCheckin(BaseModel):
    machine_id: str = "loom_03"
    tap_code: int = Field(..., ge=1, le=3)


class OwnerApproval(BaseModel):
    machine_id: str = "loom_03"
    approved: bool


class TicketClose(BaseModel):
    machine_id: str = "loom_03"
    mechanic_label: str


# ---------------- persistence ----------------
_lock = threading.RLock()
_db = sqlite3.connect(DB_PATH, check_same_thread=False)
_db.execute("CREATE TABLE IF NOT EXISTS machines (machine_id TEXT PRIMARY KEY, state TEXT NOT NULL)")
_db.execute(
    "CREATE TABLE IF NOT EXISTS seen (machine_id TEXT NOT NULL, ts INTEGER NOT NULL, "
    "PRIMARY KEY (machine_id, ts))"
)
_db.commit()
machines: dict = {}
lyzr_agents.init(_db, _lock)


def stat_new() -> dict:
    return {"n": 0, "mean": 0.0, "m2": 0.0}


def new_machine(mid: str) -> dict:
    return {
        "machine_id": mid,
        "history": [],
        "rejected_events": [],
        "idle_windows": [],
        "in_idle": False,
        "consecutive_wear_hits": 0,
        "current_tier": "green",     # backend-derived
        "device_tier": "green",      # as reported by device (informational only)
        "active_incident": None,
        "closed_tickets": [],
        "rebaseline_required": False,
        "baseline": {},              # bucket -> {"rms": stat, "e_high": stat}
        "temp_base": stat_new(),
        "last_ts": None,
        "suppress_until_ts": 0,
    }


def get_machine(mid: str) -> dict:
    m = machines.get(mid)
    if m is None:
        row = _db.execute("SELECT state FROM machines WHERE machine_id=?", (mid,)).fetchone()
        m = json.loads(row[0]) if row else new_machine(mid)
        machines[mid] = m
    return m


def save(m: dict) -> None:
    _db.execute(
        "INSERT OR REPLACE INTO machines (machine_id, state) VALUES (?, ?)",
        (m["machine_id"], json.dumps(m)),
    )
    _db.commit()


def reset_machine(mid: Optional[str] = None) -> None:
    with _lock:
        if mid is None:
            _db.execute("DELETE FROM machines")
            _db.execute("DELETE FROM seen")
            machines.clear()
        else:
            _db.execute("DELETE FROM machines WHERE machine_id=?", (mid,))
            _db.execute("DELETE FROM seen WHERE machine_id=?", (mid,))
            machines.pop(mid, None)
        _db.commit()


# ---------------- stats helpers ----------------
def stat_add(s: dict, x: float) -> None:
    s["n"] += 1
    d = x - s["mean"]
    s["mean"] += d / s["n"]
    s["m2"] += d * (x - s["mean"])


def stat_z(s: dict, x: float) -> Optional[float]:
    if s["n"] < BASE_MIN:
        return None
    sd = math.sqrt(s["m2"] / (s["n"] - 1))
    sd = max(sd, 0.02 * abs(s["mean"]), 1e-6)
    return (x - s["mean"]) / sd


def bucket_of(current_a: float) -> str:
    if current_a < OFF_A:
        return "OFF"
    if current_a < IDLE_A:
        return "IDLE"
    if current_a < HEAVY_A:
        return "NORMAL"
    return "HEAVY_LOAD"


# ---------------- Lyzr agents (see lyzr_agents.py) ----------------
def trigger_lyzr_agent1(machine_id: str, incident: dict) -> dict:
    return lyzr_agents.run_agent1(machine_id, incident)


def trigger_lyzr_agent2(machine_id: str, incident: dict, idle_windows: list) -> dict:
    return lyzr_agents.run_agent2(machine_id, incident, idle_windows)


# ---------------- core deterministic engine ----------------
def process_packet(m: dict, pkt: SensorPacket) -> dict:
    ts = pkt.timestamp
    cur = pkt.current_a
    is_cut = pkt.power_cut or pkt.event_type == "power_cut"
    m["last_ts"] = ts

    # idle windows: collapse consecutive idle/off packets into {start,end}
    if cur < IDLE_A and not is_cut:
        if m["in_idle"] and m["idle_windows"]:
            w = m["idle_windows"][-1]
            w["end"] = ts
            w["duration_s"] = ts - w["start"]
        else:
            m["idle_windows"].append({"start": ts, "end": ts, "duration_s": 0})
            m["idle_windows"] = m["idle_windows"][-20:]
        m["in_idle"] = True
    else:
        m["in_idle"] = False

    # non-wear events never count and never open incidents
    if is_cut or pkt.event_type == "mount_event":
        m["rejected_events"].append(pkt.model_dump())
        m["rejected_events"] = m["rejected_events"][-20:]
        m["consecutive_wear_hits"] = 0
        return {"timestamp": ts, "action": "filtered_non_wear"}

    b = bucket_of(cur)
    if b == "OFF":
        return {"timestamp": ts, "action": "off_ignored"}

    base = m["baseline"].setdefault(b, {"rms": stat_new(), "e_high": stat_new()})
    reasons = []

    bz = stat_z(base["rms"], pkt.rms)
    if bz is None:
        z = pkt.z_score
        reasons.append("device_z_fallback")
    else:
        z = bz

    ez = None
    if pkt.e_high is None:
        hf_ok = True
        reasons.append("e_high_missing")
    else:
        ez = stat_z(base["e_high"], pkt.e_high)
        if ez is None:
            hf_ok = True
            reasons.append("e_high_no_baseline")
        else:
            hf_ok = ez >= Z_HF

    tb = m["temp_base"]
    dT = (pkt.temp_c - tb["mean"]) if tb["n"] >= TEMP_BASE_N else None
    prev = [h["temp_c"] for h in m["history"][-3:]]
    dTdt = (pkt.temp_c - prev[0]) if len(prev) == 3 else None

    surge = z >= Z_SURGE
    heat_ok = dT is not None and dT >= DT_MIN_C
    dir_ok = pkt.drift_rate > 0 and dTdt is not None and dTdt >= 0  # directional guard
    hit = bool((pkt.drift_rate > 0 and surge and hf_ok) or (dTdt is not None and dTdt >= 0 and heat_ok))

    # learn healthy baseline only from non-suspicious packets, then freeze
    if not hit and (bz is None or bz < 2.0):
        if base["rms"]["n"] < BASE_MAX:
            stat_add(base["rms"], pkt.rms)
            if pkt.e_high is not None:
                stat_add(base["e_high"], pkt.e_high)
        if tb["n"] < TEMP_BASE_N:
            stat_add(tb, pkt.temp_c)

    dev_hits = {"green": 0, "amber": 1, "red": 2 * PERSISTENCE_WINDOW}.get(pkt.alert_tier, 0)
    m["consecutive_wear_hits"] = max(m["consecutive_wear_hits"] + 1 if hit else 0, dev_hits) if (hit or dev_hits > 0) else 0
    hits = m["consecutive_wear_hits"]
    tier = "green" if hits == 0 else ("red" if hits >= 2 * PERSISTENCE_WINDOW else "amber")
    m["current_tier"] = tier
    m["device_tier"] = pkt.alert_tier
    if pkt.alert_tier in ("amber", "red"):
        tier = pkt.alert_tier
        m["current_tier"] = tier
        hits = max(m["consecutive_wear_hits"], 1 if tier == "amber" else 2 * PERSISTENCE_WINDOW)
        m["consecutive_wear_hits"] = hits

    rec = pkt.model_dump()
    rec.update({
        "bucket": b, "bucket_z": bz, "e_high_z": ez, "dT": dT, "dTdt": dTdt,
        "wear_hit": hit, "backend_tier": tier, "reasons": reasons,
    })
    m["history"].append(rec)
    m["history"] = m["history"][-HISTORY_MAX:]

    action = "logged"
    suppressed = ts < m.get("suppress_until_ts", 0)
    if hits >= PERSISTENCE_WINDOW and m["active_incident"] is None and not suppressed:
        inc = {
            "machine_id": pkt.machine_id,
            "opened_at": ts,
            "tier": tier,
            "drift_rate": pkt.drift_rate,
            "confidence": "medium",
            "worker_tap": None,
            "owner_approved": None,
            "agent1_response": None,
            "agent2_output": None,
            "evidence": {"bucket": b, "bucket_z": bz, "e_high_z": ez, "dT": dT,
                         "dTdt": dTdt, "hits": hits, "reasons": reasons},
        }
        inc["agent1_response"] = trigger_lyzr_agent1(pkt.machine_id, inc)
        m["active_incident"] = inc
        action = "incident_opened_agent1_triggered"

    return {"timestamp": ts, "action": action, "wear_hit": hit, "tier": tier, "reasons": reasons}


def ingest_packets(packets: List[SensorPacket]) -> dict:
    packets = sorted(packets, key=lambda p: p.timestamp)
    results, dups, touched = [], 0, {}
    with _lock:
        for pkt in packets:
            m = get_machine(pkt.machine_id)
            c = _db.execute(
                "INSERT OR IGNORE INTO seen (machine_id, ts) VALUES (?, ?)",
                (pkt.machine_id, pkt.timestamp),
            )
            if c.rowcount == 0:
                dups += 1
                results.append({"timestamp": pkt.timestamp, "action": "duplicate_ignored"})
                continue
            results.append(process_packet(m, pkt))
            touched[pkt.machine_id] = m
        for m in touched.values():
            save(m)
        _db.commit()
        rebase = bool(packets) and get_machine(packets[0].machine_id)["rebaseline_required"]
    return {
        "processed": len(results) - dups,
        "duplicates": dups,
        "rebaseline_required": rebase,
        "results": results,
    }


# ---------------- endpoints ----------------
@app.get("/health")
def health():
    return {"ok": True, "dry_run_lyzr": DRY_RUN_LYZR}


@app.post("/ingest")
def ingest_data(payload: Union[SensorPacket, List[SensorPacket]]):
    packets = payload if isinstance(payload, list) else [payload]
    return ingest_packets(packets)


@app.get("/status")
def get_status(machine_id: str = "loom_03"):
    with _lock:
        return get_machine(machine_id)


@app.get("/history")
def get_history(machine_id: str = "loom_03", limit: int = 100):
    with _lock:
        h = get_machine(machine_id)["history"][-max(1, limit):]
    return {"machine_id": machine_id, "count": len(h), "history": h}


@app.post("/worker/checkin")
def worker_checkin(data: WorkerCheckin):
    with _lock:
        m = get_machine(data.machine_id)
        inc = m["active_incident"]
        if inc is None:
            raise HTTPException(
                status_code=400,
                detail="No active drift incident. Worker input never triggers an alert alone.",
            )
        labels = {1: "Louder sound", 2: "Same as usual", 3: "Burning smell"}
        inc["worker_tap"] = labels[data.tap_code]
        inc["confidence"] = "high" if data.tap_code in (1, 3) else "low"
        save(m)
        return {"status": "confidence_updated", "incident": inc}


@app.post("/owner/approve")
def owner_approve(data: OwnerApproval):
    with _lock:
        m = get_machine(data.machine_id)
        inc = m["active_incident"]
        if inc is None:
            raise HTTPException(status_code=400, detail="No active incident awaiting approval.")
        if inc["owner_approved"] is not None:
            if inc["owner_approved"] == data.approved:
                return {"status": "already_approved", "incident": inc}   # no Agent 2 re-fire
            raise HTTPException(status_code=409, detail="Decision already recorded for this incident.")
        inc["owner_approved"] = data.approved
        if data.approved:
            inc["agent2_output"] = trigger_lyzr_agent2(data.machine_id, inc, m["idle_windows"])
            save(m)
            return {"status": "approved_agent2_triggered", "incident": inc}
        m["active_incident"] = None
        m["consecutive_wear_hits"] = 0
        m["current_tier"] = "green"
        m["suppress_until_ts"] = (m["last_ts"] or 0) + REJECT_COOLDOWN_S
        save(m)
        return {"status": "rejected_by_owner_machine_running"}


@app.post("/ticket/close")
def close_ticket(data: TicketClose, manual: bool = False):
    with _lock:
        m = get_machine(data.machine_id)
        inc = m["active_incident"]
        if inc is None and not manual:
            raise HTTPException(
                status_code=400,
                detail="No active incident. Use ?manual=true to log a manual ticket.",
            )
        if inc is not None and inc["owner_approved"] is not True:
            raise HTTPException(status_code=409, detail="Owner has not approved this incident.")
        m["closed_tickets"].append({
            "label": data.mechanic_label,
            "incident": inc,
            "manual": inc is None,
            "closed_at": m["last_ts"],
        })
        m["active_incident"] = None
        m["consecutive_wear_hits"] = 0
        m["rebaseline_required"] = True
        m["current_tier"] = "green"
        m["baseline"] = {}
        m["temp_base"] = stat_new()
        m["suppress_until_ts"] = 0
        save(m)
        return {"status": "ticket_closed_rebaseline_flagged", "weak_labels_count": len(m["closed_tickets"])}


@app.post("/device/ack_rebaseline")
def ack_rebaseline(machine_id: str = "loom_03"):
    with _lock:
        m = get_machine(machine_id)
        m["rebaseline_required"] = False
        save(m)
        return {"status": "rebaseline_acknowledged"}


@app.post("/demo/reset")
def demo_reset(machine_id: Optional[str] = None):
    reset_machine(machine_id)
    return {"status": "reset", "machine_id": machine_id or "ALL"}


@app.post("/demo/seed")
def demo_seed(machine_id: str = "loom_03"):
    """Warm start: SYNTHETIC healthy data through the real pipeline (labelled simulated)."""
    rng = random.Random(7)
    plan = [("NORMAL", 30), ("HEAVY_LOAD", 30), ("IDLE", 12), ("NORMAL", 5)]
    spec = {"NORMAL": (2.5, 0.30, 40.0), "HEAVY_LOAD": (6.5, 0.45, 42.0), "IDLE": (0.12, 0.10, 36.0)}
    total = sum(n for _, n in plan)
    ts = int(time.time()) - (total + 1) * 60
    pkts = []
    for b, n in plan:
        cur, rms, temp = spec[b]
        for _ in range(n):
            pkts.append(SensorPacket(
                machine_id=machine_id, timestamp=ts,
                rms=max(0.01, rng.gauss(rms, 0.02)),
                kurtosis=rng.gauss(3.0, 0.1),
                crest_factor=rng.gauss(3.2, 0.1),
                current_a=max(0.0, rng.gauss(cur, cur * 0.03)),
                temp_c=rng.gauss(temp, 0.3),
                ae_error=abs(rng.gauss(0.05, 0.005)),
                z_score=0.0, drift_rate=0.0,
                event_type="normal", alert_tier="green", power_cut=False,
                e_high=abs(rng.gauss(0.05, 0.005)),
            ))
            ts += 60
    with _lock:
        reset_machine(machine_id)
        out = ingest_packets(pkts)
        m = get_machine(machine_id)
        return {
            "status": "seeded_synthetic",
            "packets": out["processed"],
            "idle_windows": m["idle_windows"],
            "baseline_n": {k: v["rms"]["n"] for k, v in m["baseline"].items()},
        }

@app.get("/lyzr/usage")
def lyzr_usage():
    return lyzr_agents.usage()


# ---------------- self-serve scripted demo (SIMULATED data) ----------------
_demo = {"running": False, "phase": "", "done": 0, "total": 0, "waiting": False}


def _demo_set(**kw):
    with _lock:
        _demo.update(kw)


def _run_demo(mid: str, delay: float):
    rng = random.Random(42)
    clock = [int(time.time())]
    n = lambda x, sd: rng.gauss(x, sd)

    def mk(**kw):
        clock[0] += 10
        d = dict(machine_id=mid, timestamp=clock[0], rms=n(0.30, 0.015), kurtosis=n(3.0, 0.1), crest_factor=n(3.2, 0.1),
                 current_a=max(0.0, n(2.5, 0.07)), temp_c=n(40.0, 0.3), ae_error=abs(n(0.05, 0.005)), z_score=0.0,
                 drift_rate=0.0, event_type="normal", alert_tier="green", power_cut=False, e_high=abs(n(0.05, 0.004)))
        d.update(kw)
        return SensorPacket(**d)

    steps = ([("Normal running", mk) for _ in range(12)]
             + [("Idle / lunch break", lambda: mk(current_a=max(0.0, n(0.1, 0.01)), rms=n(0.10, 0.01), temp_c=n(36.0, 0.3))) for _ in range(6)]
             + [("Heavy-load surge (device amber, backend stays green)", lambda: mk(current_a=n(6.5, 0.15), rms=n(0.45, 0.02), temp_c=n(42.0, 0.3), ae_error=0.14, z_score=4.0, alert_tier="amber")) for _ in range(12)]
             + [("Sensor remount spike (filtered)", lambda: mk(event_type="mount_event", rms=n(1.4, 0.1), kurtosis=6.0, alert_tier="amber")) for _ in range(2)]
             + [("Power cut (filtered)", lambda: mk(event_type="power_cut", power_cut=True, current_a=0.0, rms=0.0, temp_c=38.0, alert_tier="amber")) for _ in range(2)])
    def burst():
        pk = [mk() for _ in range(8)]
        rng.shuffle(pk)
        return pk

    steps += [("Offline burst (8 packets, shuffled, one POST)", burst)]
    ramp_n = 18

    def ramp(i):
        p = i / (ramp_n - 1)
        tier = "green" if p < 0.3 else ("amber" if p < 0.7 else "red")
        return lambda: mk(rms=n(0.30 + 0.5 * p, 0.01), e_high=0.05 + 0.09 * p + abs(n(0, 0.002)), temp_c=40.0 + 20.0 * p + n(0, 0.1),
                          drift_rate=0.01 + 0.07 * p, ae_error=0.05 + 0.4 * p, z_score=0.5 + 5.0 * p, event_type="wear_drift", alert_tier=tier)

    steps += [("Slow wear-drift ramp", ramp(i)) for i in range(ramp_n)]
    total = len(steps) + 10
    try:
        demo_seed(mid)
        _demo_set(done=0, total=total, waiting=False)
        for i, (phase, f) in enumerate(steps):
            _demo_set(phase=phase, done=i + 1)
            pk = f()
            ingest_packets(pk if isinstance(pk, list) else [pk])
            time.sleep(delay)
        _demo_set(phase="Incident open: worker tap, owner YES, then close the ticket", waiting=True, done=len(steps))
        t0 = time.time()
        while time.time() - t0 < 300:                       # wait for the human loop to finish
            with _lock:
                if get_machine(mid)["active_incident"] is None:
                    break
            time.sleep(0.5)
        _demo_set(waiting=False)
        for i in range(10):
            _demo_set(phase="Repaired, smoother machine (stays green)", done=len(steps) + i + 1)
            ingest_packets([mk(rms=n(0.26, 0.01), drift_rate=-0.02, temp_c=n(40.0, 0.2))])
            time.sleep(delay)
        _demo_set(phase="Finished. Press Play again to rerun.", done=total)
    except Exception as e:
        _demo_set(phase="Demo error: %s" % str(e)[:120])
    finally:
        _demo_set(running=False, waiting=False)


@app.post("/demo/play")
def demo_play(machine_id: str = "loom_03", delay: float = 0.4):
    """Plays the scripted SIMULATED scenario server-side so a visitor needs no local simulator."""
    if not lyzr_agents.DRY_RUN:
        raise HTTPException(status_code=409, detail="Scripted demo is disabled while Lyzr live mode is on (protects credits).")
    with _lock:
        if _demo["running"]:
            raise HTTPException(status_code=409, detail="A demo is already running.")
        _demo.update(running=True, phase="Starting", done=0, total=0, waiting=False)
    threading.Thread(target=_run_demo, args=(machine_id, min(max(delay, 0.0), 3.0)), daemon=True).start()
    return {"status": "started", "machine_id": machine_id}


@app.get("/demo/state")
def demo_state():
    with _lock:
        return dict(_demo)


import os as _os
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

_UI = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "dashboard")
if _os.path.isdir(_UI):
    app.mount("/ui", StaticFiles(directory=_UI, html=True), name="ui")

    @app.get("/", include_in_schema=False)
    def _root():
        return RedirectResponse("/ui/")
