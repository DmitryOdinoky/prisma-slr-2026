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
# Families a study itself trains and evaluates, recorded from the full text
# (data/study_methods_sources_verified.csv); the six most frequent are shown.
_ids = {r["dedup_id"] for r in csv.DictReader(open(REPO / "data/final_corpus_updated.csv", encoding="utf-8"))}
_ms = [r for r in csv.DictReader(open(REPO / "data/study_methods_sources_verified.csv", encoding="utf-8"))
       if r["dedup_id"] in _ids]
assert len(_ms) == N
LABEL = {"MLP/ANN": "MLP/ANN", "gradient boosting": "Gradient boosting", "random forest": "Random forest",
         "linear regression": "Linear regression", "SVM": "SVM/SVR", "recurrent network": "LSTM/GRU"}
counts = [(lab, sum(1 for r in _ms if fam in r["methods"].split("; "))) for fam, lab in LABEL.items()]
counts.sort(key=lambda x: x[1])

fig, ax = plt.subplots(figsize=(4.7, 2.1))
ys = range(len(counts))
ax.barh(ys, [c for _, c in counts], height=0.62, color=GRAY, edgecolor="white", linewidth=0.5)
for y, (n, c) in zip(ys, counts):
    ax.text(c + 3, y, str(c), va="center", fontsize=7.5, color=INK)
ax.set_yticks(ys)
ax.set_yticklabels([n for n, _ in counts], fontsize=8.5)
ax.set_xlabel(f"Studies evaluating the family (of {N}; families overlap)", fontsize=8.5)
ax.set_xlim(0, max(c for _, c in counts) * 1.14)
ax.spines[["top", "right"]].set_visible(False)
ax.tick_params(length=0)
fig.tight_layout()
fig.savefig(OUT / "fig_method_prevalence.pdf")
print("fig_method_prevalence.pdf:", counts)
