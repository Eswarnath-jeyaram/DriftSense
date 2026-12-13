import argparse
import os
import sys

import requests
from scipy.io import loadmat

# CWRU file numbers, 12 kHz drive-end, 1797-1730 rpm
FILES = {
    97: "Normal baseline, 0 HP", 98: "Normal baseline, 1 HP",
    99: "Normal baseline, 2 HP", 100: "Normal baseline, 3 HP",
    105: "Inner race 0.007in, 0 HP", 106: "Inner race 0.007in, 1 HP",
    107: "Inner race 0.007in, 2 HP", 108: "Inner race 0.007in, 3 HP",
}
MINIMAL = [97, 105]
ALL = [97, 98, 99, 100, 105, 106, 107, 108]

# Candidate mirrors, tried in order. These URL patterns are from memory and unverified.
URL_PATTERNS = [
    "http://csegroups.case.edu/sites/default/files/bearingdatacenter/files/Datafiles/{n}.mat",
    "https://engineering.case.edu/sites/default/files/bearingdatacenter/files/Datafiles/{n}.mat",
    "https://engineering.case.edu/sites/default/files/{n}.mat",
]

MANUAL = """
Automatic download failed for: {missing}
Manual fallback (2 minutes):
  1. Open https://engineering.case.edu/bearingdatacenter/download-data-file
  2. 'Normal Baseline Data' -> download 97.mat (0 HP)
  3. '12k Drive End Bearing Fault Data' -> Inner Race 0.007 -> download 105.mat (0 HP)
  4. Save them into: {out}
  5. Re-run this script; it validates the files.
Alternative: a 10 MB CWRU.zip on figshare (https://figshare.com/articles/dataset/CWRU_zip/28606778).
Check its file names before relying on it.
"""


def valid(path):
    try:
        d = loadmat(path)
        return any(k.endswith("DE_time") for k in d)
    except Exception:
        return False


def fetch(n, out, extra_base):
    dest = os.path.join(out, f"{n}.mat")
    if os.path.exists(dest) and valid(dest):
        return True, "already present"
    pats = ([extra_base.rstrip("/") + "/{n}.mat"] if extra_base else []) + URL_PATTERNS
    for p in pats:
        url = p.format(n=n)
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code != 200 or len(r.content) < 10000:
                continue
            tmp = dest + ".part"
            with open(tmp, "wb") as f:
                f.write(r.content)
            if valid(tmp):
                os.replace(tmp, dest)
                return True, url
            os.remove(tmp)
        except requests.RequestException:
            continue
    return False, "no mirror worked"


def main():
    ap = argparse.ArgumentParser(description="Download CWRU bearing .mat files")
    ap.add_argument("--out", default="data/cwru")
    ap.add_argument("--all", action="store_true", help="all 4 loads (normal + inner race 0.007in)")
    ap.add_argument("--base-url", default="", help="override mirror base URL")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    want = ALL if a.all else MINIMAL
    missing = []
    for n in want:
        ok, how = fetch(n, a.out, a.base_url)
        print(f"{'OK  ' if ok else 'FAIL'} {n}.mat  {FILES[n]:<28} {how}")
        if not ok:
            missing.append(f"{n}.mat")

    for n in want:
        p = os.path.join(a.out, f"{n}.mat")
        if os.path.exists(p) and valid(p):
            d = loadmat(p)
            k = next(k for k in d if k.endswith("DE_time"))
            rpm = [int(d[x].flat[0]) for x in d if x.endswith("RPM")]
            print(f"     {n}.mat: DE samples={d[k].size}, rpm={rpm[0] if rpm else '?'}")

    if missing:
        print(MANUAL.format(missing=", ".join(missing), out=os.path.abspath(a.out)))
        sys.exit(1)
    print("\nAll files present and valid.")


if __name__ == "__main__":
    main()