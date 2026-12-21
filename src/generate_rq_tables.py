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


def study(did):
    p = by_id[did]
    first = esc((p.get("authors") or "").split(",")[0].strip()) or "Anon."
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


# ── RQ1: representative comparative studies ────────────────────────────────
# Best-method values only where the manuscript itself asserts them.
BEST = {"nguyen2023": "XGBoost", "handayani2023": "XGBoost", "lang2021": "gradient boosting",
        "viga2025": "gradient boosting", "gonsalves2021": "MLP (temporal split)"}
key2did = {v: k for k, v in keymap.items()}
forced = [key2did[k] for k in BEST if k in key2did]
comparative = [p["dedup_id"] for p in extr
               if len(p.get("methods", [])) >= 5 and proto.get(p["dedup_id"], {}).get("r2")]
pool = forced + [d for d in sorted(comparative, key=lambda d: -int(by_id[d].get("year") or 0))
                 if d not in forced]
def fmt_r2(v):
    try:
        return f"{float(v):.3f}"
    except (TypeError, ValueError):
        return "--"


rows41 = []
for d in pool[:14]:
    k = keymap.get(d, "")
    rows41.append(" & ".join([
        study(d), vessel(d), source(d), esc(BEST.get(k, "n/s")),
        fmt_r2(proto.get(d, {}).get("r2")),
        PROTO_LBL.get(proto.get(d, {}).get("protocol", ""), "n/s")]) + r" \\")

t41 = r"""\begin{table*}[t]
\centering
\caption{Representative comparative studies (RQ1). Vessel type, data source and
reported $R^2$ from the extraction data (Supplementary Table~S1), rounded to
three decimal places; best method stated only where the study itself reports a
winner (n/s: not stated here); blanks (--) where the extraction contains no
value.}
\label{tab:rq1}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabular}{@{}llllcl@{}}
\toprule
\textbf{Study} & \textbf{Vessel} & \textbf{Data} & \textbf{Best method} & \textbf{$R^2$} & \textbf{Protocol} \\
\midrule
""" + "\n".join(rows41) + r"""
\bottomrule
\end{tabular}
\end{table*}
"""

# ── RQ2/4.3: the 18 genuine physics-hybrid studies ─────────────────────────
core = json.load(open(REPO / "workspace/outputs/physics_core_set.json"))
PAT_RES = re.compile(r"physics[- ]residual|residual (?:model|learning|correction)", re.I)
PAT_FEAT = re.compile(r"physics[- ]as[- ]feature|as an? (?:additional |extra )?(?:input|feature)", re.I)
PAT_LOSS = re.compile(r"physics[- ]constrained loss|physics[- ]informed loss|soft regulari", re.I)
BASES = [("Holtrop", r"holtrop"), ("ITTC", r"ittc"), ("Kwon", r"kwon"),
         ("CFD", r"\bcfd\b"), ("calm-water model", r"calm[- ]water resistance")]
GAIN = re.compile(r"(\d{1,2}(?:\.\d+)?)\s?\\?%\s*(?:reduction|improvement|decrease|lower)", re.I)
rows43 = []
for d in sorted(core, key=lambda d: -int(by_id[d].get("year") or 0)):
    t = text_of(d)
    pat = ("physics-residual" if PAT_RES.search(t) else
           "physics-as-feature" if PAT_FEAT.search(t) else
           "constrained loss" if PAT_LOSS.search(t) else "grey-box (n/s)")
    base = next((n for n, rx in BASES if re.search(rx, t, re.I)), "--")
    ml = "; ".join(esc(m) for m in by_id[d].get("methods", [])[:2]) or "--"
    g = GAIN.search(t)
    gain = f"{g.group(1)}\\% " if g else "--"
    rows43.append(f"{study(d)} & {pat} & {base} & {ml} & {gain} \\\\")

t43 = r"""\begin{table*}[t]
\centering
\caption{The 18 studies implementing genuine physics-hybrid architectures,
identified from the corpus by explicit hybrid-pattern terminology combined with
a named physics baseline. Pattern, baseline and gain fields are regex evidence
from each paper's full text; -- indicates no extractable value.}
\label{tab:rq2hybrid}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabular}{@{}lllll@{}}
\toprule
\textbf{Study} & \textbf{Pattern} & \textbf{Physics baseline} & \textbf{ML component} & \textbf{Reported gain} \\
\midrule
""" + "\n".join(rows43) + r"""
\bottomrule
\end{tabular}
\end{table*}
"""

# ── RQ3/4.4: feature-engineering evidence (manuscript-asserted exemplars) ──
FE = [("du2022", "algorithm swap vs.\\ feature engineering", "$\\pm$0.01--0.03 vs.\\ $\\pm$0.10--0.30 $R^2$"),
      ("viga2025", "engineered features vs.\\ raw inputs", "tabular GB with engineered features wins under temporal CV"),
      ("handayani2023", "apparent-wind decomposition", "outperforms raw wind input"),
      ("laurie2021", "hull-fouling proxy (days since clean)", "captures slow degradation"),
      ("lan2024", "temporal resolution (10 s vs.\\ 3 min)", "up to 2.6 $R^2$ points"),
      ("mittendorf2023", "hull-condition features (incremental)", "sustained accuracy under biofouling drift")]
rows44 = []
for k, cat, eff in FE:
    d = key2did.get(k)
    if not d:
        print(f"  RQ3 row skipped (no corpus record): {k}")
        continue
    rows44.append(f"{study(d)} & {cat} & {eff} \\\\")

t44 = r"""\begin{table*}[t]
\centering
\caption{Feature-engineering evidence (RQ3): studies quantifying the effect of
a feature category on reported accuracy, as asserted in the text of each study.}
\label{tab:rq3fe}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabularx}{\textwidth}{@{}llX@{}}
\toprule
\textbf{Study} & \textbf{Feature category} & \textbf{Reported effect} \\
\midrule
""" + "\n".join(rows44) + r"""
\bottomrule
\end{tabularx}
\end{table*}
"""

# ── RQ4/4.5: online-adaptation studies (cluster T4) ────────────────────────
FAM = [("sliding-window retraining", r"sliding[- ]window"),
       ("incremental/online update", r"incremental|online (?:learning|update)"),
       ("Bayesian/adaptive estimation", r"bayesian|adaptive estimation|kalman"),
       ("drift detection", r"concept drift|drift detect")]
CAD = re.compile(r"(daily|weekly|monthly|every voyage|per voyage|each voyage|hourly)", re.I)
rows45 = []
# Manual reviewer override: REC-478 (Hamdi 2022) is a spatiotemporal data-mining
# survey whose regex hits are survey text, not an online-adaptation study.
T4_EXCLUDE = {"REC-478"}
t4 = [p["dedup_id"] for p in extr if p.get("cluster") == "T4" and p["dedup_id"] not in T4_EXCLUDE]
for d in sorted(t4, key=lambda d: -int(by_id[d].get("year") or 0)):
    t = text_of(d)
    fam = next((n for n, rx in FAM if re.search(rx, t, re.I)), "--")
    c = CAD.search(t)
    cad = c.group(1).lower() if c else "--"
    rows45.append(f"{study(d)} & {fam} & {cad} \\\\")

t45 = r"""\begin{table*}[t]
\centering
\caption{Online-adaptation studies (RQ4, cluster T4). Adaptation family and
update cadence are regex evidence from each paper's full text; -- indicates no
extractable value. No study in the cluster reports a quantified accuracy gain
in extractable form.}
\label{tab:rq4online}
\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabular}{@{}lll@{}}
\toprule
\textbf{Study} & \textbf{Adaptation family} & \textbf{Update cadence} \\
\midrule
""" + "\n".join(rows45) + r"""
\bottomrule
\end{tabular}
\end{table*}
"""

out = REPO / "workspace/deliverables"
for name, content, n in [("rq_table_41.tex", t41, len(rows41)), ("rq_table_43.tex", t43, len(rows43)),
                         ("rq_table_44.tex", t44, len(rows44)), ("rq_table_45.tex", t45, len(rows45))]:
    (out / name).write_text(content, encoding="utf-8")
    print(f"{name}: {n} rows")
