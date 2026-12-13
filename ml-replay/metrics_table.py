"""Print ml-replay/metrics.json as a markdown table for the README / deck. Numbers come only from train_and_export.py."""
import json, os
m = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "metrics.json")))
n, f, w = m["heldout_normal_false_positive_rate"], m["fault_detection_rate"], m["windows"]
print("| Windows | AE vote | Z-score vote | Either | Both |\n|---|---|---|---|---|")
print("| Held-out normal, false positives (n=%d) | %.1f%% | %.1f%% | %.1f%% | %.1f%% |" % (w["heldout_normal"], *(100 * n[k] for k in ("ae", "zscore", "either", "both"))))
print("| Inner-race fault, detected (n=%d) | %.1f%% | %.1f%% | %.1f%% | %.1f%% |" % (w["fault"], *(100 * f[k] for k in ("ae", "zscore", "either", "both"))))
print("\nLimitations:"); [print("- " + x) for x in m["limitations"]]
