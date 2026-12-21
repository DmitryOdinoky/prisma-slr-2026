#!/usr/bin/env python3
"""
Corpus-level statistics from the reviewer-verified study characteristics.

data/study_characteristics_verified.csv holds, for every study of the final
corpus, the characteristics recorded when the full text was read in the
full-corpus reassessment of December 2026: publication type, number and type
of vessels, validation protocol with the supporting quote, the R^2 the study
reports for its own best model on test data, multi-step forecasting,
physics-hybrid pattern, online adaptation and any quantified
feature-engineering effect. The keyword classification in
analyze_validation_protocol.py is kept as a screening aid only; the numbers in
the manuscript come from this file.

Run:  python3 src/summarise_verified.py
"""
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import median

REPO = Path(__file__).resolve().parent.parent
rows = list(csv.DictReader(open(REPO / "data/study_characteristics_verified.csv", encoding="utf-8")))
N = len(rows)


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def q(v, p):
    v = sorted(v)
    k = (len(v) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


out = {"n_corpus": N, "protocol": {}}
print(f"Corpus: {N} studies\n")
print(f"{'Protocol':<14}{'N':>5}{'share':>8}{'n R2':>6}{'median':>8}   IQR")
for p in ["random", "blocked", "temporal", "both", "other", "not stated"]:
    g = [r for r in rows if r["protocol"] == p]
    v = [f(r["r2_test"]) for r in g if f(r["r2_test"]) is not None]
    d = {"n": len(g), "share": round(len(g) / N, 3), "n_r2": len(v)}
    if v:
        d.update(median=round(median(v), 3), q1=round(q(v, .25), 3), q3=round(q(v, .75), 3),
                 ge_099=sum(x >= .99 for x in v), lt_090=sum(x < .90 for x in v))
    out["protocol"][p] = d
    print(f"{p:<14}{d['n']:>5}{d['share']:>8.1%}{d['n_r2']:>6}"
          + (f"{d['median']:>8.3f}   {d['q1']:.3f}-{d['q3']:.3f}   >=0.99: {d['ge_099']}  <0.90: {d['lt_090']}" if v else ""))

a = [f(r["r2_test"]) for r in rows if r["protocol"] == "random" and f(r["r2_test"]) is not None]
b = [f(r["r2_test"]) for r in rows if r["protocol"] in ("temporal", "blocked") and f(r["r2_test"]) is not None]
try:
    from scipy.stats import mannwhitneyu
    out["mwu_random_gt_timeaware_p"] = round(float(mannwhitneyu(a, b, alternative="greater").pvalue), 4)
    print(f"\nMann-Whitney, random > temporal+blocked: p = {out['mwu_random_gt_timeaware_p']}  (n = {len(a)}, {len(b)})")
    print(f"  time-aware (temporal+blocked): median {median(b):.3f}, IQR {q(b,.25):.3f}-{q(b,.75):.3f}, >=0.99: {sum(x>=.99 for x in b)}, <0.90: {sum(x<.9 for x in b)}")
    out["timeaware"] = dict(n_r2=len(b), median=round(median(b), 3), q1=round(q(b, .25), 3), q3=round(q(b, .75), 3),
                            ge_099=sum(x >= .99 for x in b), lt_090=sum(x < .9 for x in b))
except ImportError:
    pass

pairs = [(r["dedup_id"], f(r["r2_test"]), f(r["r2_temporal"])) for r in rows
         if r["protocol"] == "both" and f(r["r2_test"]) is not None and f(r["r2_temporal"]) is not None]
out["both_pairs"] = pairs
print(f"\nStudies reporting both designs with both R2 values: {len(pairs)}")
for i, x, y in pairs:
    print(f"  {i:<12} random {x:.3f}  time-aware {y:.3f}")
if pairs:
    print(f"  lower under the time-aware design in {sum(y < x for _, x, y in pairs)} of {len(pairs)}; "
          f"median drop {median([x - y for _, x, y in pairs]):.3f}")

nv = [int(r["n_vessels"]) for r in rows if r["n_vessels"].strip().isdigit()]
out["vessels"] = {"stated": len(nv), "single": sum(x == 1 for x in nv), "two_to_five": sum(2 <= x <= 5 for x in nv),
                  "more_than_five": sum(x > 5 for x in nv), "not_stated": N - len(nv)}
print(f"\nVessels: stated in {len(nv)}; single vessel {out['vessels']['single']} "
      f"({out['vessels']['single']/N:.0%} of corpus, {out['vessels']['single']/len(nv):.0%} of stated); "
      f"2-5: {out['vessels']['two_to_five']}; >5: {out['vessels']['more_than_five']}; not stated {N-len(nv)}")
out["multi_step"] = sum(r["multi_step"] == "True" for r in rows)
out["hybrid"] = dict(Counter(r["hybrid"] for r in rows if r["hybrid"] not in ("", "none")))
out["online"] = sum(r["online"] == "True" for r in rows)
out["doc_type"] = dict(Counter(r["doc_type"] for r in rows))
out["fe_effect"] = sum(bool(r["fe_effect"].strip()) for r in rows)
print(f"Multi-step forecasting: {out['multi_step']}")
print(f"Physics-hybrid: {sum(out['hybrid'].values())}  {out['hybrid']}")
print(f"Online adaptation: {out['online']}")
print(f"Quantified feature-engineering effect: {out['fe_effect']}")
print(f"Publication type: {out['doc_type']}")
json.dump(out, open(REPO / "data/verified_summary.json", "w"), indent=1)
