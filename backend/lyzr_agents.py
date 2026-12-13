import csv
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone

import requests

DRY_RUN = os.getenv("DRY_RUN_LYZR", "1") != "0"
API_URL = os.getenv("LYZR_API_URL", "https://agent-prod.studio.lyzr.ai/v3/inference/chat/")
API_KEY = os.getenv("LYZR_API_KEY", "")
AGENT1_ID = os.getenv("LYZR_AGENT1_ID", "")
AGENT2_ID = os.getenv("LYZR_AGENT2_ID", "")
MAX_LIVE = int(os.getenv("LYZR_MAX_LIVE_CALLS", "20"))
TIMEOUT_S = float(os.getenv("LYZR_TIMEOUT_S", "12"))
PARTS_CSV = os.getenv("PARTS_CSV", os.path.join(os.path.dirname(os.path.abspath(__file__)), "parts_kb.csv"))
LANGS = ("en", "ta", "kn", "hi")
MAX_WORDS = 60
IST = timezone(timedelta(hours=5, minutes=30))

CARD_TEMPLATES = {
    "en": "Machine {mid}: unusual vibration ({z}) and heat {dT} C above normal, seen {hits} times in a row. "
          "The machine is NOT being stopped. You decide. Reply YES to book a repair in the next idle slot, "
          "or NO to keep running.",
    "ta": "இயந்திரம் {mid}: அசாதாரண அதிர்வு ({z}) மற்றும் வெப்பம் சாதாரணத்தை விட {dT} C அதிகம், "
          "தொடர்ந்து {hits} முறை பதிவானது. இயந்திரம் தானாக நிறுத்தப்படாது. முடிவு உங்களுடையது. "
          "அடுத்த காலி நேரத்தில் பழுது பார்க்க YES, தொடர்ந்து இயங்க NO என பதில் அனுப்பவும்.",
    "kn": "ಯಂತ್ರ {mid}: ಅಸಾಮಾನ್ಯ ಕಂಪನ ({z}) ಮತ್ತು ಶಾಖ ಸಾಮಾನ್ಯಕ್ಕಿಂತ {dT} C ಹೆಚ್ಚು, "
          "ಸತತ {hits} ಬಾರಿ ದಾಖಲಾಗಿದೆ. ಯಂತ್ರ ತಾನಾಗಿ ನಿಲ್ಲುವುದಿಲ್ಲ. ತೀರ್ಮಾನ ನಿಮ್ಮದು. "
          "ಮುಂದಿನ ಖಾಲಿ ಸಮಯದಲ್ಲಿ ದುರಸ್ತಿಗೆ YES, ಓಡಿಸಲು NO ಎಂದು ಉತ್ತರಿಸಿ.",
    "hi": "मशीन {mid}: असामान्य कंपन ({z}) और गर्मी सामान्य से {dT} C ज़्यादा, लगातार {hits} बार दर्ज हुई। "
          "मशीन अपने आप बंद नहीं होगी। फैसला आपका है। "
          "अगले खाली समय में मरम्मत के लिए YES, चलाते रहने के लिए NO भेजें।",
}

_db = None
_lock = None


def init(db, lock):
    global _db, _lock
    _db, _lock = db, lock
    with _lock:
        _db.execute("CREATE TABLE IF NOT EXISTS lyzr_cache (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
        _db.execute(
            "CREATE TABLE IF NOT EXISTS lyzr_usage (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "ts INTEGER NOT NULL, agent TEXT NOT NULL, machine_id TEXT NOT NULL)"
        )
        _db.commit()


def _cache_get(k):
    row = _db.execute("SELECT v FROM lyzr_cache WHERE k=?", (k,)).fetchone()
    return json.loads(row[0]) if row else None


def _cache_put(k, v):
    _db.execute("INSERT OR REPLACE INTO lyzr_cache (k, v) VALUES (?, ?)", (k, json.dumps(v)))
    _db.commit()


def _live_count():
    return _db.execute("SELECT COUNT(*) FROM lyzr_usage").fetchone()[0]


def _log_call(agent, machine_id):
    _db.execute(
        "INSERT INTO lyzr_usage (ts, agent, machine_id) VALUES (?, ?, ?)",
        (int(time.time()), agent, machine_id),
    )
    _db.commit()


def _can_go_live(agent_id):
    if DRY_RUN:
        return False, "dry_run"
    if not API_KEY or not agent_id:
        return False, "missing LYZR_API_KEY or agent id"
    if _live_count() >= MAX_LIVE:
        return False, f"live call cap reached ({MAX_LIVE})"
    return True, ""


def usage():
    with _lock:
        return {
            "dry_run": DRY_RUN,
            "live_calls_used": _live_count(),
            "cap": MAX_LIVE,
            "api_key_set": bool(API_KEY),
            "agent1_configured": bool(AGENT1_ID),
            "agent2_configured": bool(AGENT2_ID),
        }


def _machine_type(mid):
    m = mid.lower()
    if m.startswith("mill"):
        return "flour_mill"
    if m.startswith("pump"):
        return "agri_pump"
    return "powerloom"


def _load_parts(mtype):
    rows = []
    try:
        with open(PARTS_CSV, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if (r.get("machine_type") or "").strip() == mtype:
                    price = (r.get("price_inr") or "").strip()
                    rows.append({
                        "sku": r["sku"].strip(),
                        "description": r["description"].strip(),
                        "price_inr": int(price) if price.isdigit() else None,
                    })
    except OSError:
        pass
    return rows[:4]


def _fmt(ts):
    return datetime.fromtimestamp(ts, IST).strftime("%H:%M")


def _facts(incident):
    ev = incident.get("evidence") or {}

    def r(x):
        return None if x is None else round(float(x), 1)

    return {
        "tier": incident.get("tier"),
        "vibration_z": r(ev.get("bucket_z")),
        "heat_rise_c": r(ev.get("dT")),
        "consecutive_hits": ev.get("hits"),
        "load_bucket": ev.get("bucket"),
    }


def _canned_cards(mid, f):
    v = {
        "mid": mid,
        "z": "high" if f["vibration_z"] is None else f["vibration_z"],
        "dT": "n/a" if f["heat_rise_c"] is None else f["heat_rise_c"],
        "hits": f["consecutive_hits"],
    }
    return {lg: t.format(**v) for lg, t in CARD_TEMPLATES.items()}


def _numbers_ok(text, machine_id, facts):
    allowed = [float(v) for v in (facts["vibration_z"], facts["heat_rise_c"], facts["consecutive_hits"])
               if isinstance(v, (int, float))]
    allowed += [float(x) for x in re.findall(r"[0-9]+", machine_id)]
    t = text.replace(machine_id, " ")
    for tok in re.findall(r"[0-9]+(?:\.[0-9]+)?", t):
        v = float(tok)
        if not any(abs(v - a) <= 0.5 for a in allowed):
            return False
    return True


def _validate_a1(obj, machine_id, facts):
    if not isinstance(obj, dict) or not isinstance(obj.get("cards"), dict):
        raise ValueError("no cards object")
    cards = {}
    for lg in LANGS:
        c = obj["cards"].get(lg)
        if not isinstance(c, str) or not c.strip():
            raise ValueError(f"missing card {lg}")
        c = c.strip()
        if len(c.split()) > MAX_WORDS:
            raise ValueError(f"{lg} card over {MAX_WORDS} words")
        if not re.search(r"(?<![A-Za-z])YES(?![A-Za-z])", c) or not re.search(r"(?<![A-Za-z])NO(?![A-Za-z])", c):
            raise ValueError(f"{lg} card missing YES/NO instruction")
        if not re.search(r"[0-9]", c):
            raise ValueError(f"{lg} card has no numbers")
        if not _numbers_ok(c, machine_id, facts):
            raise ValueError(f"{lg} card contains a number not in facts")
        cards[lg] = c
    return cards


def _slot_options(idle_windows):
    wins = [w for w in idle_windows if w.get("duration_s", 0) > 0][-5:]
    opts = [{"index": i, "start_local": _fmt(w["start"]), "end_local": _fmt(w["end"]),
             "minutes": max(1, round(w["duration_s"] / 60))} for i, w in enumerate(wins)]
    return wins, opts


def _best_slot(wins):
    if not wins:
        return None
    return max(range(len(wins)), key=lambda i: (wins[i]["duration_s"], wins[i]["start"]))


def _canned_ticket(mid, part):
    sku = part["sku"] if part else "the matching bearing"
    return {
        "title": f"Inspect motor bearing on {mid}",
        "steps": [
            "Inspect bearing housing for heat and looseness",
            f"Replace bearing {sku} if worn",
            "Lubricate and tighten mounting bolts",
            "Run 10 minutes and check vibration by hand",
            "After repair, press Reset Baseline on the node",
        ],
        "est_minutes": 60,
    }


def _a2_out(mode, source, wins, win_idx, part, ticket, error=None):
    win = wins[win_idx] if win_idx is not None else None
    out = {
        "mode": mode,
        "source": source,
        "badge": "SIMULATED",
        "scheduled_slot": win if win else "Next discovered idle window",
        "slot_local": f"{_fmt(win['start'])}-{_fmt(win['end'])} IST" if win else None,
        "part_sku": part["sku"] if part else "UNSPECIFIED",
        "part_description": part["description"] if part else "Parts KB not loaded",
        "part_price_inr": part["price_inr"] if part else None,
        "ticket": ticket,
    }
    out["indicative_parts"] = f"{out['part_sku']} - {out['part_description']}"
    if error:
        out["error"] = error
    return out


def _validate_a2(obj, wins, parts):
    if not isinstance(obj, dict):
        raise ValueError("not an object")
    idx = obj.get("slot_index")
    if wins:
        if not isinstance(idx, int) or isinstance(idx, bool) or not 0 <= idx < len(wins):
            raise ValueError("bad slot_index")
    else:
        idx = None
    part = None
    if parts:
        part = next((p for p in parts if p["sku"] == obj.get("sku")), None)
        if part is None:
            raise ValueError("sku not in parts list")
    t = obj.get("ticket")
    if not isinstance(t, dict):
        raise ValueError("no ticket")
    title, steps, est = t.get("title"), t.get("steps"), t.get("est_minutes")
    if not isinstance(title, str) or not title.strip() or len(title) > 100:
        raise ValueError("bad ticket title")
    if not isinstance(steps, list) or not 3 <= len(steps) <= 6 or \
            not all(isinstance(s, str) and s.strip() for s in steps):
        raise ValueError("bad ticket steps")
    if not isinstance(est, int) or isinstance(est, bool) or not 5 <= est <= 480:
        raise ValueError("bad est_minutes")
    return idx, part, {"title": title.strip(), "steps": [s.strip() for s in steps], "est_minutes": est}


def _parse_json(text):
    t = text.strip()
    a, b = t.find("{"), t.rfind("}")
    if a == -1 or b <= a:
        raise ValueError("no JSON object in reply: " + t[:100].replace("\n", " "))
    return json.loads(t[a:b + 1])


def _extract_text(data):
    """Documented shape is {"response": "<text>"}; tolerate a few other common keys."""
    if isinstance(data, dict):
        for k in ("response", "message", "output", "text", "result", "answer"):
            if k in data and data[k] not in (None, ""):
                return _extract_text(data[k])
        raise ValueError("unrecognised Lyzr reply keys: " + ",".join(list(data)[:6]))
    if isinstance(data, (dict, list)):
        return json.dumps(data)
    return str(data)


def _call_lyzr(agent_id, session_id, message):
    r = requests.post(
        API_URL,
        headers={"x-api-key": API_KEY, "Content-Type": "application/json"},
        json={"user_id": "driftsense-demo", "agent_id": agent_id, "session_id": session_id, "message": message},
        timeout=TIMEOUT_S,
    )
    r.raise_for_status()
    data = r.json()
    if isinstance(data, list):
        return json.dumps(data)
    return _extract_text(data)


def build_msg_a1(machine_id, incident):
    return json.dumps({
        "machine_id": machine_id,
        "machine_type": _machine_type(machine_id),
        "tier": incident.get("tier"),
        "facts": _facts(incident),
        "worker_tap": incident.get("worker_tap"),
    })


def build_msg_a2(machine_id, incident, slot_opts, parts):
    return json.dumps({
        "machine_id": machine_id,
        "machine_type": _machine_type(machine_id),
        "tier": incident.get("tier"),
        "facts": _facts(incident),
        "worker_tap": incident.get("worker_tap"),
        "slot_options": slot_opts,
        "part_options": parts,
    })


def run_agent1(machine_id, incident):
    with _lock:
        key = f"a1:{machine_id}:{incident.get('opened_at')}"
        cached = _cache_get(key)
        if cached:
            cached["cached"] = True
            return cached
        facts = _facts(incident)
        out = {
            "mode": "dry_run" if DRY_RUN else "live",
            "source": "canned" if DRY_RUN else "fallback",
            "facts": facts,
            "cards": _canned_cards(machine_id, facts),
        }
        ok, why = _can_go_live(AGENT1_ID)
        if not ok:
            if DRY_RUN:
                print(f"[DRY RUN] Agent 1 canned cards for {machine_id} (0 credits)")
            else:
                out["error"] = why
                print(f"[LIVE->FALLBACK] Agent 1: {why}")
            return out
        msg = build_msg_a1(machine_id, incident)
        _log_call("agent1", machine_id)
        try:
            text = _call_lyzr(AGENT1_ID, f"{AGENT1_ID}-{machine_id}-{incident.get('opened_at')}", msg)
            cards = _validate_a1(_parse_json(text), machine_id, facts)
            out.update({"source": "lyzr", "cards": cards})
            _cache_put(key, out)
            print(f"[LIVE] Agent 1 ok for {machine_id}")
        except Exception as e:
            out["error"] = f"{type(e).__name__}: {e}"[:200]
            print(f"[LIVE->FALLBACK] Agent 1: {out['error']}")
        return out


def run_agent2(machine_id, incident, idle_windows):
    with _lock:
        key = f"a2:{machine_id}:{incident.get('opened_at')}"
        cached = _cache_get(key)
        if cached:
            cached["cached"] = True
            return cached
        mtype = _machine_type(machine_id)
        wins, slot_opts = _slot_options(idle_windows)
        parts = _load_parts(mtype)
        best = _best_slot(wins)
        part0 = parts[0] if parts else None
        mode = "dry_run" if DRY_RUN else "live"
        source = "canned" if DRY_RUN else "fallback"
        out = _a2_out(mode, source, wins, best, part0, _canned_ticket(machine_id, part0))
        ok, why = _can_go_live(AGENT2_ID)
        if not ok:
            if DRY_RUN:
                print(f"[DRY RUN] Owner APPROVED. Agent 2 canned plan for {machine_id}, slot={out['slot_local']}")
            else:
                out["error"] = why
                print(f"[LIVE->FALLBACK] Agent 2: {why}")
            return out
        msg = build_msg_a2(machine_id, incident, slot_opts, parts)
        _log_call("agent2", machine_id)
        try:
            text = _call_lyzr(AGENT2_ID, f"{AGENT2_ID}-{machine_id}-{incident.get('opened_at')}", msg)
            idx, part, ticket = _validate_a2(_parse_json(text), wins, parts)
            out = _a2_out(mode, "lyzr", wins, idx, part, ticket)
            _cache_put(key, out)
            print(f"[LIVE] Agent 2 ok for {machine_id}")
        except Exception as e:
            out["error"] = f"{type(e).__name__}: {e}"[:200]
            print(f"[LIVE->FALLBACK] Agent 2: {out['error']}")
        return out