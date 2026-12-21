#!/usr/bin/env python3
"""
Select representative citation groups for the manuscript's aggregate claims.

For every corpus-wide claim (method-family counts, prediction targets, data
sources, validation-protocol groups, physics-hybrid set, online-adaptation
set), pick representative studies FROM THE EXTRACTION DATA: the most recent
first (the update's motivation), then earlier years for spread, capped at
`CAP` per group. Emits ready-to-paste \\cite{...} strings plus the full
per-group member lists (for Supplementary Table S1 cross-checking).

Everything is traceable: each selected key maps to a dedup_id in
workspace/outputs/corpus_bibkeys.json and a row in data/final_corpus_updated.csv.

Run:  python3 src/select_citation_groups.py
"""
import csv
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CAP = 7

extr = []
for f in ["workspace/outputs/paper_extractions.json",
          "workspace/outputs/update_2026_final/extractions_2026_all.json",
          "workspace/outputs/update_2026_final/extractions_recovered.json",
          "workspace/outputs/reharvest_2026-12/extractions_included.json"]:
    extr += json.load(open(REPO / f, encoding="utf-8"))["papers"]
# keep only studies of the final corpus (the extraction files also hold records
# excluded at the full-corpus reassessment of December 2026)
_ids = {r["dedup_id"] for r in csv.DictReader(open(REPO / "data/final_corpus_updated.csv", encoding="utf-8"))}
extr = [p for p in extr if p["dedup_id"] in _ids]
keymap = json.load(open(REPO / "workspace/outputs/corpus_bibkeys.json", encoding="utf-8"))
proto = {r["dedup_id"]: r for r in csv.DictReader(open(REPO / "data/protocol_classification.csv", encoding="utf-8"))}
year = {p["dedup_id"]: int(p.get("year") or 0) for p in extr}


_used = set()

def pick(dids, cap=CAP):
    """Deterministic: prefer papers not yet cited by another group (maximises
    distinct references), then most recent first, mixing in earlier years for
    temporal spread (recent : mid : early ~ 3:2:2 within the cap)."""
    cand = sorted(set(dids), key=lambda d: (d in _used, -year.get(d, 0), d))
    recent = [d for d in cand if year.get(d, 0) >= 2024][: cap - cap // 2 - cap // 4]
    mid = [d for d in cand if 2020 <= year.get(d, 0) < 2024 and d not in recent][: cap // 2]
    early = [d for d in cand if year.get(d, 0) < 2020 and d not in recent + mid][: cap // 4]
    sel = (recent + mid + early)[:cap]
    for d in cand:                       # top up if a band was empty
        if len(sel) >= cap: break
        if d not in sel: sel.append(d)
    _used.update(sel)
    return sel


def group(name, dids, cap=CAP):
    sel = pick(dids, cap)
    keys = [keymap[d] for d in sel if d in keymap]
    return {"claim": name, "n_total": len(set(dids)),
            "cite": "\\cite{" + ",".join(keys) + "}", "members": sel}


def with_method(m):
    return [p["dedup_id"] for p in extr if m in p.get("methods", [])]


def with_any_method(ms):
    return [p["dedup_id"] for p in extr if set(p.get("methods", [])) & set(ms)]


def with_target(t):
    return [p["dedup_id"] for p in extr if t in p.get("targets", [])]


def with_source(s):
    return [p["dedup_id"] for p in extr if s in p.get("data", {}).get("sources", [])]


groups = [
    group("GB variants (131)", with_any_method(["xgboost", "lightgbm", "gradient boosting", "catboost"])),
    group("MLP/ANN (184)", with_method("mlp/ann")),
    group("Random forest (140)", with_method("random forest")),
    group("SVM/SVR (132)", with_method("svm")),
    group("LSTM (114)", with_method("lstm")),
    group("Transformers (58)", with_method("transformer")),
    group("Target: fuel consumption (220)", with_target("fuel consumption")),
    group("Target: efficiency (240)", with_target("efficiency")),
    group("Target: shaft power (139)", with_target("shaft power")),
    group("Source: reanalysis-fused (144)", with_source("noon + weather")),
    group("Source: sensor/IoT (149)", with_source("sensor/iot")),
    group("Source: noon reports (86)", with_source("noon report")),
    group("Source: AIS (84)", with_source("ais")),
    group("Protocol: random k-fold (141)",
          [d for d, r in proto.items() if r["protocol"] == "random_kfold"]),
    group("Protocol: temporal holdout (26)",
          [d for d, r in proto.items() if r["protocol"] == "temporal_holdout"]),
    group("Physics-hybrid set (4.3)",
          with_any_method(["grey-box", "physics-informed"]), cap=8),
    group("Online adaptation set (4.5)",
          [p["dedup_id"] for p in extr if p.get("cluster") == "T4"], cap=10),
]

out = REPO / "workspace/outputs/citation_groups.json"
out.write_text(json.dumps(groups, indent=1))
for g in groups:
    print(f"{g['claim']:38s} n={g['n_total']:3d}  cite {len(g['members'])}: {g['cite'][:74]}")
print(f"-> {out}")
