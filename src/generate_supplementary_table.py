#!/usr/bin/env python3
"""
Generate Supplementary Table S1: per-study characteristics for all included
studies, entirely from the extraction data and protocol classification. Fields
that the extraction does not contain are left blank, never guessed.

Columns: ID; First author (Year); Vessel type(s); Data source(s);
Method families; Prediction target(s); Validation protocol; Reported R^2.

Run:  python3 src/generate_supplementary_table.py
Out:  workspace/outputs/table_S1.csv
"""
import csv
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

extr = []
for f in ["workspace/outputs/paper_extractions.json",
          "workspace/outputs/update_2026_final/extractions_2026_all.json",
          "workspace/outputs/update_2026_final/extractions_recovered.json",
          "workspace/outputs/reharvest_2026-12/extractions_included.json"]:
    extr += json.load(open(REPO / f, encoding="utf-8"))["papers"]
proto = {r["dedup_id"]: r for r in csv.DictReader(open(REPO / "data/protocol_classification.csv", encoding="utf-8"))}
PROTO_LBL = {"random_kfold": "random k-fold", "blocked_cv": "blocked CV",
             "temporal_holdout": "temporal holdout", "unclear": "not stated"}

rows = []
for p in sorted(extr, key=lambda x: (x.get("year") or "", x["dedup_id"])):
    did = p["dedup_id"]
    first = (p.get("authors") or "").split(",")[0].strip()
    pr = proto.get(did, {})
    rows.append({
        "ID": did,
        "Study": f"{first} ({p.get('year','')})" if first else f"({p.get('year','')})",
        "Vessel type": "; ".join(p.get("data", {}).get("ship_types", [])),
        "Data source": "; ".join(p.get("data", {}).get("sources", [])),
        "Method families": "; ".join(p.get("methods", [])),
        "Prediction target": "; ".join(p.get("targets", [])),
        "Validation protocol": PROTO_LBL.get(pr.get("protocol", ""), ""),
        "Reported R2": pr.get("r2", ""),
    })

out = REPO / "workspace/outputs/table_S1.csv"
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
blanks = sum(1 for r in rows for v in r.values() if not v)
print(f"S1: {len(rows)} rows -> {out.name} (blank cells: {blanks}, left blank by design)")
assert len(rows) == sum(1 for _ in open(REPO / "data/final_corpus_updated.csv", encoding="utf-8")) - 1
