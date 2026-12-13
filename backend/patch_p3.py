import sys

src = open("main.py", encoding="utf-8").read()
if "lyzr_agents" in src:
    print("main.py already patched")
    sys.exit(0)

a = "from pydantic import BaseModel, Field\n"
assert a in src, "import anchor not found"
src = src.replace(a, a + "\nimport lyzr_agents\n", 1)

b = "machines: dict = {}\n"
assert b in src, "machines anchor not found"
src = src.replace(b, b + "lyzr_agents.init(_db, _lock)\n", 1)

start = src.index("# ---------------- Lyzr stubs")
end = src.index("# ---------------- core deterministic engine")
block = '''# ---------------- Lyzr agents (see lyzr_agents.py) ----------------
def trigger_lyzr_agent1(machine_id: str, incident: dict) -> dict:
    return lyzr_agents.run_agent1(machine_id, incident)


def trigger_lyzr_agent2(machine_id: str, incident: dict, idle_windows: list) -> dict:
    return lyzr_agents.run_agent2(machine_id, incident, idle_windows)


'''
src = src[:start] + block + src[end:]

src += '''

@app.get("/lyzr/usage")
def lyzr_usage():
    return lyzr_agents.usage()
'''
open("main.py", "w", encoding="utf-8").write(src)
print("main.py patched")