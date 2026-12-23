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
          "workspace/outputs/reharvest_2026-12/extractions_included.json",
          "workspace/outputs/audit_2026-12/extractions_included.json"]:
    extr += json.load(open(REPO / f, encoding="utf-8"))["papers"]
# keep only studies of the final corpus (the extraction files also hold records
# excluded at the full-corpus reassessment of December 2026)
_ids = {r["dedup_id"] for r in csv.DictReader(open(REPO / "data/final_corpus_updated.csv", encoding="utf-8"))}
extr = [p for p in extr if p["dedup_id"] in _ids]
# All characteristics were recorded from the full text of each study
# (data/study_characteristics_verified.csv, data/study_methods_sources_verified.csv).
ms = {r["dedup_id"]: r for r in csv.DictReader(open(REPO / "data/study_methods_sources_verified.csv", encoding="utf-8"))}
ver = {r["dedup_id"]: r for r in csv.DictReader(open(REPO / "data/study_characteristics_verified.csv", encoding="utf-8"))}

rows = []
for p in sorted(extr, key=lambda x: (x.get("year") or "", x["dedup_id"])):
    did = p["dedup_id"]
    first = (p.get("authors") or "").split(",")[0].strip()
    v = ver[did]
    rows.append({
        "ID": did,
        "Study": f"{first} ({p.get('year','')})" if first else f"({p.get('year','')})",
        "Publication type": v["doc_type"],
        "Vessel type": v["vessel_type"],
        "Number of vessels": v["n_vessels"],
        "Validation protocol": v["protocol"],
        "Reported test R2": v["r2_test"],
        "R2 under time-aware design (studies reporting both)": v["r2_temporal"],
        "Physics-hybrid pattern": "" if v["hybrid"] == "none" else v["hybrid"],
        "Prediction target": v["target"],
        "Predicted quantity (as stated)": ms[did]["target_detail"],
        "Data sources": ms[did]["data_sources"],
        "Sampling interval": ms[did]["sampling"],
        "Method families evaluated": ms[did]["methods"],
        "Proposed or best family": ms[did]["proposed"],
    })

out = REPO / "workspace/outputs/table_S1.csv"
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
blanks = sum(1 for r in rows for v in r.values() if not v)
print(f"S1: {len(rows)} rows -> {out.name} (blank cells: {blanks}, left blank by design)")
assert len(rows) == sum(1 for _ in open(REPO / "data/final_corpus_updated.csv", encoding="utf-8")) - 1
