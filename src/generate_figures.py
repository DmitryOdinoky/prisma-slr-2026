#!/usr/bin/env python3
"""
Generate the manuscript figures (vector PDF, grayscale-safe) from the corpus
metadata and extraction data.

Figure 2  publications per year 2015-2026 (2026 marked as first half-year);
          bars are programmatically verified to sum to 253.
Figure 3  method-family prevalence (categories overlap: a study may use
          several families; noted in the caption).

Single-series charts: neutral gray fill, direct value labels, no legend,
recessive axes (journal print style; grayscale-safe by construction).

Run:  python3 src/generate_figures.py
Out:  workspace/deliverables/fig_pubs_per_year.pdf
      workspace/deliverables/fig_method_prevalence.pdf
"""
import csv
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "workspace/deliverables"
GRAY, HATCH_GRAY, INK = "#9a9a9a", "#c8c8c8", "#333333"

plt.rcParams.update({"font.family": "serif", "font.size": 9,
                     "axes.edgecolor": "#bbbbbb", "axes.linewidth": 0.6})

# ── Figure 2: publications per year ────────────────────────────────────────
corpus = list(csv.DictReader(open(REPO / "data/final_corpus_updated.csv", encoding="utf-8")))
years = Counter(int(r["year"]) for r in corpus if r.get("year"))
N = len(corpus)
assert sum(years.values()) == N
xs = list(range(2015, 2027))
vals = [years.get(y, 0) for y in xs]

fig, ax = plt.subplots(figsize=(4.7, 2.4))
bars = ax.bar(xs, vals, width=0.72, color=GRAY, edgecolor="white", linewidth=0.5)
bars[-1].set_color(HATCH_GRAY); bars[-1].set_hatch("//"); bars[-1].set_edgecolor(GRAY)
for x, v in zip(xs, vals):
    ax.text(x, v + 1.2, str(v), ha="center", va="bottom", fontsize=7.5, color=INK)
ax.set_xticks(xs)
ax.set_xticklabels([str(y) if y != 2026 else "2026*" for y in xs], fontsize=8,
                   rotation=30, ha="right")
ax.set_ylabel("Included studies", fontsize=8.5)
ax.set_ylim(0, max(vals) * 1.18)
ax.spines[["top", "right"]].set_visible(False)
ax.tick_params(length=0)
fig.tight_layout()
fig.savefig(OUT / "fig_pubs_per_year.pdf")
print(f"fig_pubs_per_year.pdf: sum={sum(vals)} (verified {N})")

# ── Figure 3: method-family prevalence ─────────────────────────────────────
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
fams = [
    ("MLP/ANN", lambda m: "mlp/ann" in m),
    ("Random forest", lambda m: "random forest" in m),
    ("SVM/SVR", lambda m: "svm" in m),
    ("Gradient boosting", lambda m: bool(set(m) & {"xgboost", "lightgbm", "gradient boosting", "catboost"})),
    ("LSTM", lambda m: "lstm" in m),
    ("Transformers", lambda m: "transformer" in m),
]
counts = [(n, sum(1 for p in extr if f(p.get("methods", [])))) for n, f in fams]
expected = {"Gradient boosting": 136, "MLP/ANN": 169, "Random forest": 126,
            "SVM/SVR": 119, "LSTM": 96, "Transformers": 56}
for n, c in counts:
    assert c == expected[n], f"{n}: computed {c} != manuscript {expected[n]}"
counts.sort(key=lambda x: x[1])

fig, ax = plt.subplots(figsize=(4.7, 2.1))
ys = range(len(counts))
ax.barh(ys, [c for _, c in counts], height=0.62, color=GRAY, edgecolor="white", linewidth=0.5)
for y, (n, c) in zip(ys, counts):
    ax.text(c + 3, y, str(c), va="center", fontsize=7.5, color=INK)
ax.set_yticks(ys)
ax.set_yticklabels([n for n, _ in counts], fontsize=8.5)
ax.set_xlabel(f"Studies employing the family (of {N}; families overlap)", fontsize=8.5)
ax.set_xlim(0, max(c for _, c in counts) * 1.14)
ax.spines[["top", "right"]].set_visible(False)
ax.tick_params(length=0)
fig.tight_layout()
fig.savefig(OUT / "fig_method_prevalence.pdf")
print("fig_method_prevalence.pdf: counts verified against manuscript numbers")
