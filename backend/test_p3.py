import json
import sqlite3
import threading

import lyzr_agents as L

db = sqlite3.connect(":memory:", check_same_thread=False)
L.init(db, threading.RLock())
res = []


def check(name, cond):
    res.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name)


def inc(t):
    return {"machine_id": "loom_03", "opened_at": t, "tier": "amber", "worker_tap": None,
            "evidence": {"bucket": "NORMAL", "bucket_z": 4.2, "e_high_z": 3.1, "dT": 14.3, "dTdt": 0.2, "hits": 3}}


WINS = [{"start": 1000, "end": 4600, "duration_s": 3600}, {"start": 9000, "end": 9600, "duration_s": 600}]
EN = ("Loom loom_03: unusual vibration 4.2 and heat 14.3 C above normal, 3 times. "
      "Machine is NOT stopped. Reply YES to book repair, NO to keep running.")
GOOD = {"cards": {lg: EN for lg in L.LANGS}}
facts = L._facts(inc(0))


def boom(*a, **k):
    raise AssertionError("network call attempted")


# dry run
L.DRY_RUN = True
L._call_lyzr = boom
o = L.run_agent1("loom_03", inc(1))
check("dry-run: canned, 4 languages, no network",
      o["mode"] == "dry_run" and o["source"] == "canned" and set(o["cards"]) == set(L.LANGS))


def rejects(cards):
    try:
        L._validate_a1({"cards": cards}, "loom_03", facts)
        return False
    except ValueError:
        return True


try:
    L._validate_a1({"cards": o["cards"]}, "loom_03", facts)
    check("canned cards pass the validator", True)
except ValueError:
    check("canned cards pass the validator", False)

check("invented number rejected",
      rejects({**GOOD["cards"], "en": "Loom loom_03 may fail in 48 hours. Reply YES or NO. 4.2"}))
check("missing YES/NO rejected", rejects({**GOOD["cards"], "en": "Loom vibration 4.2 heat 14.3"}))
check("over 60 words rejected", rejects({**GOOD["cards"], "en": "word " * 61 + "YES NO 3"}))

# live (mocked)
L.DRY_RUN = False
L.API_KEY, L.AGENT1_ID, L.AGENT2_ID, L.MAX_LIVE = "k", "a1", "a2", 2
calls = []
reply = {"v": "```json\n" + json.dumps(GOOD) + "\n```"}


def fake(agent_id, sid, msg):
    calls.append(agent_id)
    return reply["v"]


L._call_lyzr = fake
o = L.run_agent1("loom_03", inc(2))
check("live valid reply accepted", o["source"] == "lyzr" and len(calls) == 1)
o = L.run_agent1("loom_03", inc(2))
check("same incident served from cache (no extra call)", o.get("cached") is True and len(calls) == 1)

reply["v"] = "sorry, cannot do that"
o = L.run_agent1("loom_03", inc(3))
check("garbage reply -> canned fallback", o["source"] == "fallback" and set(o["cards"]) == set(L.LANGS))

o = L.run_agent1("loom_03", inc(4))
check("call cap blocks live call", len(calls) == 2 and "cap" in o.get("error", ""))

# agent 2
L.MAX_LIVE = 10
reply["v"] = json.dumps({"slot_index": 0, "sku": "SKF 6205-2RS",
                         "ticket": {"title": "Inspect motor bearing",
                                    "steps": ["Inspect housing", "Replace if worn",
                                              "After repair, press Reset Baseline on the node."],
                                    "est_minutes": 45}})
o2 = L.run_agent2("loom_03", inc(5), WINS)
check("agent2 valid -> lyzr, CSV sku, slot from windows",
      o2["source"] == "lyzr" and o2["part_sku"] == "SKF 6205-2RS" and o2["scheduled_slot"] == WINS[0])

reply["v"] = json.dumps({"slot_index": 0, "sku": "FAKE-123",
                         "ticket": {"title": "x", "steps": ["a", "b", "c"], "est_minutes": 30}})
o3 = L.run_agent2("loom_03", inc(6), WINS)
check("agent2 invented SKU -> fallback with real CSV SKU",
      o3["source"] == "fallback" and o3["part_sku"].startswith("SKF"))
check("agent2 badge always SIMULATED", o2["badge"] == "SIMULATED" and o3["badge"] == "SIMULATED")

print(f"\n{sum(res)}/{len(res)} passed")
raise SystemExit(0 if all(res) else 1)