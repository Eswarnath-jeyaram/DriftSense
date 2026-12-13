"""Check the Lyzr wiring with the fewest credits possible.

  python lyzr_live_check.py            OFFLINE (0 credits): shows the exact HTTP request and runs a self-test
  python lyzr_live_check.py --send 1   ONE live call to Agent 1, then validates the reply like the backend does
  python lyzr_live_check.py --send 2   ONE live call to Agent 2

Needs env vars for --send: LYZR_API_KEY, LYZR_AGENT1_ID, LYZR_AGENT2_ID (optional LYZR_API_URL). Nothing is stored.
"""
import argparse
import json
import os
import sys
import time

import lyzr_agents as L

NOW = int(time.time())
INC = {"tier": "amber", "opened_at": NOW, "worker_tap": None,
       "evidence": {"bucket": "NORMAL", "bucket_z": 4.2, "dT": 14.3, "hits": 3}}
WINS = [{"start": NOW - 1800, "end": NOW - 600, "duration_s": 1200}]
MID = "loom_03"


def request_for(which):
    facts = L._facts(INC)
    if which == 1:
        return L.AGENT1_ID, L.build_msg_a1(MID, INC), facts, None, None
    wins, opts = L._slot_options(WINS)
    parts = L._load_parts(L._machine_type(MID))
    return L.AGENT2_ID, L.build_msg_a2(MID, INC, opts, parts), facts, wins, parts


def show(which):
    aid, msg, *_ = request_for(which)
    key = L.API_KEY
    print("--- Agent %d request (not sent) ---" % which)
    print("POST", L.API_URL)
    print("headers: x-api-key=%s  Content-Type=application/json" % (key[:4] + "..." + key[-3:] if len(key) > 8 else "(not set)"))
    print(json.dumps({"user_id": "driftsense-demo", "agent_id": aid or "(not set)", "session_id": "<agent_id>-<machine>-<opened_at>", "message": json.loads(msg)}, indent=2)[:1400])


def selftest():
    ok = []
    ok.append(L._extract_text({"response": "hi"}) == "hi")
    ok.append(L._extract_text({"message": '{"a":1}'}) == '{"a":1}')
    try:
        L._extract_text({"weird": 1}); ok.append(False)
    except ValueError:
        ok.append(True)
    try:
        L._parse_json("sorry no json"); ok.append(False)
    except ValueError as e:
        ok.append("sorry no json" in str(e))
    ok.append(bool(L._load_parts("powerloom")))
    print("offline self-test: %d/%d passed" % (sum(ok), len(ok)))
    return all(ok)


def send(which):
    aid = L.AGENT1_ID if which == 1 else L.AGENT2_ID
    if not L.API_KEY or not aid:
        sys.exit("Set LYZR_API_KEY and LYZR_AGENT%d_ID first." % which)
    aid, msg, facts, wins, parts = request_for(which)
    if input("This spends ONE Lyzr call on Agent %d. Type YES to continue: " % which).strip() != "YES":
        sys.exit("cancelled, 0 credits used")
    try:
        text = L._call_lyzr(aid, "%s-check-%d" % (aid, NOW), msg)
    except Exception as e:
        sys.exit("CALL FAILED (%s: %s). Check URL, key and agent id. The backend would use the canned fallback." % (type(e).__name__, str(e)[:300]))
    print("--- raw reply (first 900 chars) ---\n" + text[:900])
    try:
        obj = L._parse_json(text)
        if which == 1:
            cards = L._validate_a1(obj, MID, facts)
            print("\nPASS: all 4 cards valid. en: " + cards["en"])
        else:
            idx, part, ticket = L._validate_a2(obj, wins, parts)
            print("\nPASS: slot_index=%s sku=%s ticket=%s" % (idx, part and part["sku"], ticket["title"]))
        print("The backend would accept this reply.")
    except Exception as e:
        print("\nFAIL: %s: %s\nThe backend would discard this reply and use the canned fallback. Fix the agent prompt, then retry once." % (type(e).__name__, e))
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--send", type=int, choices=[1, 2])
    a = ap.parse_args()
    if a.send:
        send(a.send)
    else:
        show(1); show(2)
        sys.exit(0 if selftest() else 1)
