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


# Long first-author names abbreviated so the tables fit the text width.
NAME = {"XREC-00041": "M. H. Hamzah bin Fansuri", "XREC-00005": "S. R. Chittamuru",
        "XREC-14799": "P. R. Bellingmo"}


def study(did):
    p = by_id[did]
    first = NAME.get(did) or esc((p.get("authors") or "").split(",")[0].strip()) or "Anon."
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


# ── RQ2: representative comparative studies ───────────────────────────────
# Every field of this table was checked by a reviewer against the full text of
# the study; nothing here is taken from the keyword extraction. The automatic
# vessel/data fields list the first keyword hit in a paper and are wrong often
# enough (e.g. a cruise-ship study labelled "container ship" because a cited
# work is mentioned first) that they are not used for a table in the paper.
# (bibkey, vessel, data, best method, R2 as reported, protocol)
VERIFIED = [
    ("nguyen2023", "container fleet", "noon reports", "XGBoost", "0.972", "random, repeated"),
    ("handayani2023", "general cargo ship", "noon + sensors", "XGBoost", "0.950", "random"),
    ("lang2021", "chemical tanker", "sensors", "XGBoost", "0.995", "random (80/20)"),
    ("yuksel2026", "tugboat", "sensors", "K*", "0.954", "random $k$-fold"),
    ("viga2025", "three vessels", "sensors (5 min)", "TabPFN", "0.859", "temporal"),
    ("gonsalves2021", "cruise ship", "sensors", "MLP", "--", "both"),
    ("habibzahmani2026", "bulk carrier", "sensors (1 min)", "gradient boosting", "$>$0.99 / lower", "both"),
    ("chittamuru2026", "coast guard ship", "sensors (1 Hz)", "ridge regression", "0.99 / $-0.36$", "both"),
    ("vorkapi2026", "LPG carrier", "sensors", "n/s", "0.788--0.982", "temporal"),
]
key2did = {v: k for k, v in keymap.items()}
rows41 = []
for k, ves, dat, best, r2, pr in VERIFIED:
    rows41.append(" & ".join([study(key2did[k]), ves, dat, best, r2, pr]) + r" \\")

t41 = r"""\begin{table*}[t]
\centering
\caption{Representative comparative studies (RQ2). Vessel type, data source and
$R^2$ as stated by each study for its own best model, verified against the
full text. Where a study evaluates the same data under both protocols, $R^2$ is
given as random / temporal (for Chittamuru et~al., the random-forest values).
n/s: no single winner stated; --: $R^2$ not reported.}
\label{tab:rq2methods}
\footnotesize
\setlength{\tabcolsep}{2.5pt}
\begin{tabular}{@{}llllll@{}}
\toprule
\textbf{Study} & \textbf{Vessel} & \textbf{Data} & \textbf{Best method} & \textbf{$R^2$} & \textbf{Protocol} \\
\midrule
""" + "\n".join(rows41) + r"""
\bottomrule
\end{tabular}
\end{table*}
"""

# ── RQ1: the genuine physics-hybrid studies ─────────────────────────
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
\caption{The """ + str(len(core)) + r""" studies implementing genuine physics-hybrid architectures (RQ1),
identified from the corpus by explicit hybrid-pattern terminology combined with
a named physics baseline. Pattern, baseline and gain fields are regex evidence
from each paper's full text; -- indicates no extractable value.}
\label{tab:rq1hybrid}
\scriptsize
\setlength{\tabcolsep}{2.5pt}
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
# XREC-00750 (DAPNet) is a static attention network with no adaptation scheme;
# XREC-07349 is an incremental-learning study that the keyword clustering put in T2.
T4_EXCLUDE = {"REC-478", "XREC-00750"}
T4_INCLUDE = {"XREC-07349"}
t4 = [p["dedup_id"] for p in extr if (p.get("cluster") == "T4" or p["dedup_id"] in T4_INCLUDE)
      and p["dedup_id"] not in T4_EXCLUDE]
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
