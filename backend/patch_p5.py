import os

here = os.path.dirname(os.path.abspath(__file__))
main_p = os.path.join(here, "main.py")
ui_p = os.path.join(here, "..", "dashboard", "index.html")

src = open(main_p, encoding="utf-8").read()

old = '        m["rebaseline_required"] = True\n        m["baseline"] = {}'
if old in src and 'm["current_tier"] = "green"\n        m["baseline"]' not in src:
    src = src.replace(old, '        m["rebaseline_required"] = True\n        m["current_tier"] = "green"\n        m["baseline"] = {}', 1)

old = '        m["suppress_until_ts"] = (m["last_ts"] or 0) + REJECT_COOLDOWN_S'
if old in src and 'm["current_tier"] = "green"\n        m["suppress_until_ts"]' not in src:
    src = src.replace(old, '        m["current_tier"] = "green"\n' + old, 1)

if 'name="ui"' not in src:
    src += '''

import os as _os
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

_UI = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "dashboard")
if _os.path.isdir(_UI):
    app.mount("/ui", StaticFiles(directory=_UI, html=True), name="ui")

    @app.get("/", include_in_schema=False)
    def _root():
        return RedirectResponse("/ui/")
'''
open(main_p, "w", encoding="utf-8").write(src)
print("main.py patched")

if os.path.exists(ui_p):
    h = open(ui_p, encoding="utf-8").read()
    old_js = r"let apiBase = (new URLSearchParams(location.search).get('api') || lsGet('ds_api') || 'http://127.0.0.1:8000').replace(/\/$/, '');"
    new_js = (
        "const HOSTED = location.port === '8000' || (location.protocol.startsWith('http') && !['127.0.0.1','localhost'].includes(location.hostname));\n"
        r"let apiBase = (new URLSearchParams(location.search).get('api') || (HOSTED ? location.origin : (lsGet('ds_api') || 'http://127.0.0.1:8000'))).replace(/\/$/, '');"
    )
    if "HOSTED" not in h:
        if old_js in h:
            h = h.replace(old_js, new_js, 1)
            open(ui_p, "w", encoding="utf-8").write(h)
            print("dashboard patched")
        else:
            print("WARNING: dashboard anchor not found, edit apiBase by hand")
else:
    print("WARNING: dashboard/index.html not found")

with open(os.path.join(here, "requirements.txt"), "w", encoding="utf-8") as f:
    f.write("fastapi\nuvicorn[standard]\npydantic>=2\nrequests\n")
print("requirements.txt written")