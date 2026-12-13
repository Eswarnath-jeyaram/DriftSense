\# DriftSense - software half



Offline-first vibration/current anomaly watch for Indian SME machines (powerlooms, flour mills, pumps).

The edge node sends a JSON packet; the backend decides urgency with \*\*deterministic rules\*\*.

LLM agents only write advisory text. They never diagnose or stop a machine.



```mermaid

flowchart LR

&#x20; N\[Edge node ESP32 or simulator] -->|POST /ingest| B\[FastAPI rule engine + SQLite]

&#x20; B -->|incident opened| A1\[Agent 1 triage: EN/TA/KN/HI card]

&#x20; A1 --> O\[Owner card YES/NO]

&#x20; O -->|YES only| A2\[Agent 2 repair prep - SIMULATED]

&#x20; A2 --> M\[Mechanic ticket]

&#x20; M -->|ticket close| B

&#x20; B --> D\[Dashboard polls /status]

```



\## Rules enforced in code

1\. Owner Approval Lock: Agent 2 runs only after `approved=true`, once per incident. The machine is never auto-stopped.

2\. Persistence: 3 consecutive wear hits open an incident; one active incident per machine.

3\. `power\_cut` and `mount\_event` never count as wear.

4\. Directional guard: drift\_rate > 0 and temperature rising.

5\. Worker taps change confidence only; they cannot open an incident.

6\. Load conditioning: per-bucket (IDLE/NORMAL/HEAVY\_LOAD) z-score from `current\_a`; OFF ignored.

7\. Ticket close stores a weak label and sets `rebaseline\_required`.

8\. Replayed timestamps are deduplicated per (machine\_id, timestamp).



\## Run

```

cd backend

pip install -r requirements.txt

uvicorn main:app --port 8000          # dashboard at http://127.0.0.1:8000/

python simulator.py --speed 2          # scripted scenario

```

Lyzr stays in DRY RUN unless `DRY\_RUN\_LYZR=0` plus `LYZR\_API\_KEY`, `LYZR\_AGENT1\_ID`, `LYZR\_AGENT2\_ID` are set (cap: `LYZR\_MAX\_LIVE\_CALLS`, default 20).



\## Reproducible checks

| Command | Expected |

|---|---|

| `python test\_p0.py` | 17/17 passed (rules, dedupe, approval lock, persistence) |

| `python test\_p3.py` | 12/12 passed (agent validation, cache, call cap, fallback) |

| `python simulator.py --speed 20 --auto-human` | 12/12 checks passed |



No accuracy or lead-time figures are claimed yet: the CWRU/NASA ML evaluation is not part of this repo's results.



\## Real vs simulated

| Real (runs in this repo) | Simulated |

|---|---|

| FastAPI rule engine, SQLite state, dedupe | All sensor data (simulator or seeded baseline) |

| Approval lock, persistence, directional guard | Agent outputs in dry run (canned text) |

| Dashboard, idle-window extraction | Agent 2 dispatch and WhatsApp delivery (UI mock only) |

| Schema validation and credit cap for Lyzr | Mechanic ticket (generated, not sent to anyone) |

