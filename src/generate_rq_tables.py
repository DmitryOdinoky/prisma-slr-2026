#!/usr/bin/env python3
"""
Generate the per-RQ summary tables (LaTeX fragments) from the extraction data.

Every row is traceable: study identity, vessel, data source, methods, protocol
and R^2 come from the extraction JSONs / protocol classification; pattern,
physics baseline and reported-gain fields come from regex evidence in the
paper's own full text (workspace/outputs/paper_texts). Fields with no evidence
stay blank ("--"); nothing is guessed. "Best method" in Table RQ1 is filled
ONLY for studies whose best-performing method is already asserted in the
manuscript text; otherwise "n/s" (not stated here).

Outputs (LaTeX fragments, \\input into the manuscript):
  workspace/deliverables/rq_table_41.tex   representative comparative studies
  workspace/deliverables/rq_table_43.tex   the 18 genuine physics-hybrid studies
  workspace/deliverables/rq_table_44.tex   feature-engineering evidence
  workspace/deliverables/rq_table_45.tex   online-adaptation studies

Run:  python3 src/generate_rq_tables.py
"""
import csv
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEXTS = REPO / "workspace/outputs/paper_texts"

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
by_id = {p["dedup_id"]: p for p in extr}
proto = {r["dedup_id"]: r for r in csv.DictReader(open(REPO / "data/protocol_classification.csv", encoding="utf-8"))}
keymap = json.load(open(REPO / "workspace/outputs/corpus_bibkeys.json", encoding="utf-8"))
PROTO_LBL = {"random_kfold": "random $k$-fold", "blocked_cv": "blocked CV",
             "temporal_holdout": "temporal holdout", "unclear": "n/s"}


import sys
sys.path.insert(0, str(REPO / "src"))
from generate_corpus_bib import latexsafe


def esc(s):
    return latexsafe(s or "").replace("&", r"\&").replace("%", r"\%").replace("#", r"\#").replace("_", r"\_")


def cite(did):
    return f"\\cite{{{keymap[did]}}}" if did in keymap else ""


# Long first-author names abbreviated so the tables fit the text width.
NAME = {"XREC-00041": "Hamzah bin Fansuri", "UREC-018": "Habib Zahmani", "REC-092": "De Haas",
        "UREC-017": "Mporchas"}


def study(did):
    p = by_id[did]
    first = NAME.get(did) or esc((p.get("authors") or "").split(",")[0].strip()) or "Anon."
    # surname only ("Jinfeng Zhang" -> "Zhang", "Li Z." -> "Li") to save table width
    toks = first.split()
    if did not in NAME and len(toks) > 1:
        first = toks[0] if re.fullmatch(r"(?:[A-Z]\.)+", toks[-1]) else toks[-1]
    first += " et~al." if "," in (p.get("authors") or "") else ""
    return f"{first} ({p.get('year','')})~{cite(did)}"


def vessel(did):
    st = by_id[did].get("data", {}).get("ship_types", [])
    return esc(st[0]) if st else "--"


def source(did):
    ss = by_id[did].get("data", {}).get("sources", [])
    return esc(ss[0]) if ss else "--"


def text_of(did):
    f = TEXTS / f"{did}.txt"
    return f.read_text(encoding="utf-8", errors="ignore") if f.exists() else ""


# All four tables are built from the reviewer-verified study characteristics
# (data/study_characteristics_verified.csv), recorded when the full texts were
# read in the full-corpus reassessment of December 2026. Nothing in these
# tables comes from keyword extraction.
ver = {r["dedup_id"]: r for r in csv.DictReader(open(REPO / "data/study_characteristics_verified.csv", encoding="utf-8"))}
key2did = {}
for _d, _k in keymap.items():
    if _d in ver:
        key2did.setdefault(_k, _d)


def tex(s):
    s = esc(s)
    return (s.replace("$", r"\$").replace("^", r"\^{}").replace("~", r"\~{}")
             .replace("{", r"\{").replace("}", r"\}").replace("\\\\_", r"\_")) if False else esc(s)


# ── RQ2: studies that evaluate the same data under both designs ────────────
# (bibkey, vessel, random-design result, time-aware result) - wording checked
# against the quotes stored in the verified file.
BOTH = [
    ("gonsalves2021", "cruise ship", "MAPE 0.75\\%", "MAPE 6.33\\% (later period)"),
    ("du2022", "2 container ships", "$R^2$ 0.977", "$R^2$ below 0.5, partly negative"),
    ("wang2022a", "ore carrier", "$R^2$ 0.934 (5-fold CV)", "$R^2$ below 0.15 (four later voyages)"),
    ("nguyen2023", "56 container ships", "$R^2$ 0.972", "$R^2$ 0.879 (unseen size class)"),
    ("vorkapi2026", "LPG carrier", "$R^2$ 0.978", "$R^2$ 0.788 (chronological)"),
    ("habibzahmani2026", "bulk carrier", "$R^2$ 0.998", "7\\% lower $R^2$ (chronological)"),
    ("chittamuru2026", "coast guard ship", "$R^2$ 0.99 (random forest)", "$R^2$ $-0.36$ (chronological)"),
    ("du2026", "21 vessels", "$R^2$ 0.962", "$R^2$ 0.637 (chronological)"),
]
rows41 = [" & ".join([study(key2did[k]), v, a, b]) + r" \\" for k, v, a, b in BOTH]

t41 = r"""\begin{table*}[t]
\centering
\caption{Studies that evaluate the same data and model under a random split and
under a time-aware design (RQ2). Values are those stated by each study for its
test data and were verified against the full text.}
\label{tab:rq2methods}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabular}{@{}llll@{}}
\toprule
\textbf{Study} & \textbf{Vessel} & \textbf{Random split} & \textbf{Time-aware design} \\
\midrule
""" + "\n".join(rows41) + r"""
\bottomrule
\end{tabular}
\end{table*}
"""

# ── RQ1: physics-hybrid studies ────────────────────────────────────────────
PAT_LBL = {"physics-as-feature": "feature", "physics-residual": "residual",
           "constrained loss": "loss", "serial/parallel grey-box": "serial/parallel"}
# Short forms of the verified free-text fields, so that the table fits the page.
HYB = json.load(open(REPO / "data/hybrid_table_fields.json", encoding="utf-8"))
hyb = [d for d, r in ver.items() if r["hybrid"] not in ("", "none")]
rows43, rows43b = [], []
for d in sorted(hyb, key=lambda d: (-int(float(ver[d]["year"])), d)):
    h = HYB[d]
    (rows43 if int(float(ver[d]["year"])) >= 2025 else rows43b).append(
        f"{study(d)} & {PAT_LBL[ver[d]['hybrid']]} & {h['baseline']} & {h['ml']} & {h['gain']} \\\\")


def hyb_table(rows, caption, label):
    return r"""\begin{table*}[p]
\centering
\caption{""" + caption + r"""}
\label{""" + label + r"""}
\scriptsize
\setlength{\tabcolsep}{2.5pt}
\begin{tabularx}{\textwidth}{@{}L{0.16\textwidth}L{0.105\textwidth}L{0.23\textwidth}L{0.14\textwidth}>{\raggedright\arraybackslash}X@{}}
\toprule
\textbf{Study} & \textbf{Pattern} & \textbf{Physics component} & \textbf{Learned component} & \textbf{Gain over pure data-driven baseline} \\
\midrule
""" + "\n".join(rows) + r"""
\bottomrule
\end{tabularx}
\end{table*}
"""


t43 = hyb_table(rows43, "The " + str(len(hyb)) + r""" studies that build and evaluate a physics-hybrid model (RQ1);
part 1, studies published in 2025 and 2026. Pattern (physics output as feature, learned
residual on a physics model, physics-constrained loss, or other serial/parallel coupling),
physics component, learned component and the gain over the study's own pure data-driven
baseline were recorded from the full text; -- indicates that the study gives no such
comparison in numbers.""", "tab:rq1hybrid") + "\n" + hyb_table(
    rows43b, r"""Physics-hybrid studies (RQ1); part 2, studies published from 2015 to 2024.
Columns as in Table~\ref{tab:rq1hybrid}.""", "tab:rq1hybridb")
rows43 = rows43 + rows43b

# ── RQ3: quantified feature-engineering effects (verified) ─────────────────
FE = [("mohamed2025a", "metocean data fused with voyage reports", "$R^2$ 0.76 to 0.90"),
      ("abuella2023", "weather added to operational inputs", "$R^2$ 0.72 to 0.81 (fuel rate)"),
      ("chen2024", "meteorological data and noise cleaning", "$R^2$ $+0.11$ on average over seven models"),
      ("du2022", "waves, currents, sea temperature added to sensor data", "RMSE 2.49 to 0.74 t/day"),
      ("kim2026a", "environmental variables added", "RMSE $-12.8\\%$ (XGBoost)"),
      ("hu2019", "wind, wave, current added", "$R^2$ 0.979 to 0.988 (ANN)"),
      ("zhou2022", "wind speed and direction added", "mixed: $R^2$ $\\pm0.01$ depending on model"),
      ("vorkapi2026", "lags and rolling statistics of inputs", "$R^2$ 0.788 to 0.845 (chronological test)"),
      ("viga2025", "one hour of temporal context", "$R^2$ 0.742 to 0.780"),
      ("lan2024", "sampling resolution, 60 min to 10 s", "$R^2$ 0.956 to 0.982"),
      ("bassam2023", "averaging window, 15 min to 5 min", "$R^2$ about 0.80 to 0.94"),
      ("kim2021", "LASSO instead of expert variable selection", "$R^2$ 0.972 to 0.994 (ANN)"),
      ("laurie2021", "days since hull cleaning, wave height", "MAPE 1.17\\% to 1.02\\%"),
      ("park2025", "cumulative anchoring time (fouling proxy)", "MAPE 6.76\\% to 5.79\\%"),
      ("themelis2024", "days since cleaning", "$R^2$ 0.979 to 0.981"),
      ("wang2022", "forecast instead of reanalysis metocean data at test time", "$R^2$ 0.96 to 0.80"),
      ("su2026", "shaft speed and torque added", "MAE $-90\\%$ (same-period estimation)")]
rows44 = [f"{study(key2did[k])} & {cat} & {eff} \\\\" for k, cat, eff in FE]

t44 = r"""\begin{table*}[t]
\centering
\caption{Quantified effects of feature-engineering choices (RQ3), as reported by
each study for its own data and verified against the full text.}
\label{tab:rq3fe}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabularx}{\textwidth}{@{}lXl@{}}
\toprule
\textbf{Study} & \textbf{Feature-engineering choice} & \textbf{Reported effect} \\
\midrule
""" + "\n".join(rows44) + r"""
\bottomrule
\end{tabularx}
\end{table*}
"""

# ── RQ4: online-adaptation studies (verified) ──────────────────────────────
ONL = {"liu2025a": ("VLCC", "static model $R^2$ 0.930, incrementally updated 0.971 on a later month"),
       "gao2025": ("LPG carrier", "online $R^2$ of random forest 0.827 to 0.996"),
       "du2022": ("2 container ships", "monthly rolling retraining; no static comparison in numbers"),
       "taghavi2025": ("135 m vessel", "multiple-model adaptive estimation; no static comparison in numbers"),
       "lang2023": ("chemical tanker, car carrier", "voyage-wise update of the grey-box model"),
       "sun2025": ("LNG carrier", "sliding-window update, evaluated by ablation only"),
       "ma2026": ("wing-assisted VLCC", "incremental update on one voyage"),
       "li2026": ("wind-assisted VLCC", "incremental update with automatic drift identification")}
rows45 = []
for d in sorted((d for d, r in ver.items() if r["online"] == "True"), key=lambda d: (-int(float(ver[d]["year"])), d)):
    ves, res = ONL[keymap[d]]
    rows45.append(f"{study(d)} & {ver[d]['online_family']} & {ves} & {res} \\\\")

t45 = r"""\begin{table*}[t]
\centering
\caption{The """ + str(len(rows45)) + r""" studies that implement and evaluate online adaptation (RQ4), with
adaptation family and reported result, recorded from the full text.}
\label{tab:rq4online}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabularx}{\textwidth}{@{}lllX@{}}
\toprule
\textbf{Study} & \textbf{Adaptation family} & \textbf{Vessel} & \textbf{Reported result} \\
\midrule
""" + "\n".join(rows45) + r"""
\bottomrule
\end{tabularx}
\end{table*}
"""

out = REPO / "workspace/deliverables"
for name, content, n in [("rq_table_41.tex", t41, len(rows41)), ("rq_table_43.tex", t43, len(rows43)),
                         ("rq_table_44.tex", t44, len(rows44)), ("rq_table_45.tex", t45, len(rows45))]:
    (out / name).write_text(content, encoding="utf-8")
    print(f"{name}: {n} rows")
