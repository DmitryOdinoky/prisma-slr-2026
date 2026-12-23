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
          "workspace/outputs/reharvest_2026-12/extractions_included.json",
          "workspace/outputs/audit_2026-12/extractions_included.json"]:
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


ver = {r["dedup_id"]: r for r in csv.DictReader(open(REPO / "data/study_characteristics_verified.csv", encoding="utf-8"))}
ms = {r["dedup_id"]: r for r in csv.DictReader(open(REPO / "data/study_methods_sources_verified.csv", encoding="utf-8"))}
year = {d: int(float(r["year"])) for d, r in ver.items()}


def has(field, value, table=ms):
    return [d for d, r in table.items() if d in _ids and value in r[field].split("; ")]


groups = [group(name, ids) for name, ids in [
    ("MLP/ANN", has("methods", "MLP/ANN")),
    ("Gradient boosting", has("methods", "gradient boosting")),
    ("Random forest", has("methods", "random forest")),
    ("Linear regression", has("methods", "linear regression")),
    ("SVM/SVR", has("methods", "SVM")),
    ("Recurrent", has("methods", "recurrent network")),
    ("Transformers", has("methods", "transformer")),
    ("Target: fuel consumption", has("target", "fuel consumption", ver)),
    ("Target: power", has("target", "power", ver)),
    ("Target: speed", has("target", "speed", ver)),
    ("Source: onboard sensors", has("data_sources", "onboard sensors")),
    ("Source: external metocean", has("data_sources", "external metocean")),
    ("Source: noon reports", has("data_sources", "noon reports")),
    ("Source: AIS", has("data_sources", "AIS")),
    ("Protocol: random", has("protocol", "random", ver)),
    ("Protocol: temporal", has("protocol", "temporal", ver)),
    ("Protocol: blocked", has("protocol", "blocked", ver)),
]]

out = REPO / "workspace/outputs/citation_groups.json"
out.write_text(json.dumps(groups, indent=1))
for g in groups:
    print(f"{g['claim']:38s} n={g['n_total']:3d}  cite {len(g['members'])}: {g['cite'][:74]}")
print(f"-> {out}")
