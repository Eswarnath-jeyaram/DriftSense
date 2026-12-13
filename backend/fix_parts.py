import os

here = os.path.dirname(os.path.abspath(__file__))
rows = [
    "sku,description,machine_type,price_inr",
    "SKF 6205-2RS,Deep groove ball bearing 25x52x15 mm sealed,powerloom,450",
    "SKF 6204-2RS,Deep groove ball bearing 20x47x14 mm sealed,powerloom,",
    "SKF 6203-2RS,Deep groove ball bearing 17x40x12 mm sealed,powerloom,",
    "SKF 6305-2RS,Deep groove ball bearing 25x62x17 mm sealed,flour_mill,",
    "SKF 6306-2RS,Deep groove ball bearing 30x72x19 mm sealed,flour_mill,",
    "SKF 6205-2RS,Deep groove ball bearing 25x52x15 mm sealed,flour_mill,450",
    "SKF 6206-2RS,Deep groove ball bearing 30x62x16 mm sealed,agri_pump,",
    "SKF 6306-2RS,Deep groove ball bearing 30x72x19 mm sealed,agri_pump,",
    "SKF 6205-2RS,Deep groove ball bearing 25x52x15 mm sealed,agri_pump,450",
]
csv_path = os.path.join(here, "parts_kb.csv")
with open(csv_path, "w", newline="", encoding="utf-8") as f:
    f.write("\n".join(rows) + "\n")
print("wrote", csv_path)

py = os.path.join(here, "lyzr_agents.py")
s = open(py, encoding="utf-8").read()
s = s.replace('"spare_parts.csv"', '"parts_kb.csv"')
s = s.replace('encoding="utf-8") as f:\n            for r in csv.DictReader(f):',
              'encoding="utf-8-sig") as f:\n            for r in csv.DictReader(f):')
open(py, "w", encoding="utf-8").write(s)

import lyzr_agents as L
print("PARTS_CSV =", L.PARTS_CSV)
print("powerloom parts loaded:", len(L._load_parts("powerloom")))