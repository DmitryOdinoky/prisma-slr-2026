#!/usr/bin/env python3
"""
Classify each corpus paper by validation protocol and pair it with its headline
R^2, so the review's central RQ1 claim — that reported accuracy is governed by
validation protocol more than by algorithm choice — is backed by corpus-wide
COUNTS and per-group medians, not just a table of typical ranges and a few
illustrative citations (co-author review comment, T. Parandjuks).

Protocol is inferred from the full text via keyword signatures, in priority
order (a paper matching several is assigned its most rigorous protocol, since a
temporal/blocked scheme is the binding constraint on the reported number):

  temporal_holdout  chronological / out-of-time / train-past-test-future split
  blocked_cv        time-series / blocked / voyage-block cross-validation
  random_kfold      k-fold or shuffled split with no temporal safeguard
  unclear           no protocol language detected

Headline R^2 per paper = the value the study itself states as its result: the
abstract, else the conclusions, else the body (see headline_r2). Sentences that
carry a citation are skipped, so values quoted from other work are never
attributed to the study, and negative R^2 values are kept. Papers reporting no
R^2 contribute to the counts but not to the median.

This is a transparent heuristic over PDF text, not a hand audit; the per-paper
assignments are written out (protocol_classification.csv) so they can be spot-
checked and corrected.

Run:  python3 src/analyze_validation_protocol.py
"""
import csv
import json
import re
import statistics
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEXTS = REPO / "workspace" / "outputs" / "paper_texts"
CORPUS = REPO / "workspace" / "outputs" / "update_2026_final" / "final_corpus_updated.csv"
EXTR = [REPO / "workspace" / "outputs" / "paper_extractions.json",
        REPO / "workspace" / "outputs" / "update_2026_final" / "extractions_2026_all.json",
        REPO / "workspace" / "outputs" / "update_2026_final" / "extractions_recovered.json",
        REPO / "workspace" / "outputs" / "reharvest_2026-12" / "extractions_included.json",
        REPO / "workspace" / "outputs" / "audit_2026-12" / "extractions_included.json"]
OUT = REPO / "workspace" / "outputs" / "update_2026_final"

# Signatures, checked most-rigorous first.
TEMPORAL = [
    "temporal holdout", "temporal split", "chronological split", "chronologically split",
    "out-of-time", "out of time", "train on the first", "trained on the first",
    "past data", "future period", "future unseen", "hold-out period", "held-out period",
    "last voyage", "final voyage", "later voyages", "train/validation/test split by time",
    "temporally disjoint", "walk-forward", "rolling-origin", "rolling origin",
]
BLOCKED = [
    "blocked cross-validation", "blocked cv", "time series split", "time-series split",
    "timeseriessplit", "voyage-block", "voyage block", "grouped cross-validation",
    "group k-fold", "groupkfold", "temporal cross-validation", "leave-one-voyage",
    "leave-one-ship", "leave one vessel",
]
RANDOM = [
    "k-fold", "kfold", "k fold", "cross-validation", "cross validation",
    "randomly split", "random split", "randomly divided", "shuffled", "shuffle",
    "80/20", "70/30", "holdout", "hold-out", "train-test split", "train/test split",
    "randomly selected",
]

# R^2 appears many ways in these papers: "R2 = 0.95", "R² of 0.95", "R2 score
# 0.95", "coefficient of determination ... 0.95". Match the label then the first
# nearby value. A leading minus sign is part of the value: a negative R^2 is a
# legitimate (and informative) result and must not be discarded.
_NUM = r"([-−–]?\s?[01]?\.\d{2,6})(?!\d)"
_LINK = r"\s*(?:score|value)?\s*(?:[=:]|of|was|is|reached|reaching|equal to)\s*(?:of\s*)?"
R2_PATTERNS = [
    re.compile(r"R\s*[\^]?\s*[²2]" + _LINK + _NUM, re.I),
    re.compile(r"\bR\s*-?\s*squared\b(?:\s*\(R\s*\^?\s*[²2]\))?" + _LINK + _NUM, re.I),
    re.compile(r"coefficient of determination(?:\s*\(R\s*\^?\s*[²2]\))?" + _LINK + _NUM, re.I),
]
# What follows the number shows when it is not an R^2 level: a difference
# ("0.004 higher"), or a value that belongs to the next metric ("0.08 RMSE").
NOT_A_LEVEL = re.compile(r"^\s*(?:(?:and|,)\s*[\d.]+\s*)?(?:%|points?\b|higher|lower|more\b|less\b|better|worse|"
                         r"improv|increas|decreas|RMSE|MAE|MAPE|MSE)", re.I)
# A sentence carrying a citation reports somebody else's result.
CITED = re.compile(r"\[\d+(?:\s*[,–-]\s*\d+)*\]"
                   r"|\(\s*[A-Z][A-Za-z-]+(?: et al\.?| and [A-Z][a-z]+)?,? \d{4}\s*\)"
                   r"|\bet al\.")
TRAINING = re.compile(r"\btrain(?:ing)?\b", re.I)
TESTING = re.compile(r"\btest(?:ing|ed)?\b|\bvalidation\b", re.I)
# Marks a sentence as the study's own statement even when it follows a citation.
OWN = re.compile(r"\b(?:we|our|this (?:study|paper|work|article|research)|present (?:study|work)|"
                 r"proposed|Table|Fig(?:ure|\.)?)\b")


def classify(text):
    t = text.lower()
    if any(k in t for k in TEMPORAL):
        return "temporal_holdout"
    if any(k in t for k in BLOCKED):
        return "blocked_cv"
    if any(k in t for k in RANDOM):
        return "random_kfold"
    return "unclear"


def _sections(text):
    """(abstract span, conclusion span or None) as character offsets."""
    lo = text.lower()
    a = lo.find("abstract")
    a = 0 if a < 0 or a > 4000 else a
    intro = re.search(r"\n\s*(?:1\.?\s*)?introduction\b", lo)
    a_end = intro.start() if intro and a < intro.start() < 8000 else min(len(text), a + 3500)
    refs = [m.start() for m in re.finditer(r"\n\s*references\b", lo)]
    c_end = refs[-1] if refs else len(text)
    concl = [m.start() for m in re.finditer(
        r"\n\s*(?:\d+\.?\s*)?(?:conclusions?|concluding remarks)\b", lo) if m.start() < c_end]
    return (a, a_end), ((concl[-1], c_end) if concl else None)


def headline_r2(text):
    """Return (value, source) for the R^2 the study itself reports as its result.

    Only the paper's own statements count: any sentence that carries a citation
    is skipped, so a value quoted from related work cannot be attributed to the
    study. The value is taken from where the authors state their result, in
    order of precedence:
      abstract    -> the best value stated in the abstract
      conclusion  -> otherwise the best value stated in the conclusions
      body        -> otherwise the best value in the body, ignoring sentences
                     about training-set fit alone and sentences that continue
                     a citation
    Values are accepted over [-5, 1]; negative R^2 is retained.
    """
    hits = []
    for rx in R2_PATTERNS:
        for m in rx.finditer(text):
            try:
                v = float(m.group(1).replace("−", "-").replace("–", "-").replace(" ", ""))
            except ValueError:
                continue
            if not -5 <= v <= 1:
                continue
            if NOT_A_LEVEL.match(text[m.end():m.end() + 30]):
                continue
            s0 = max(text.rfind(". ", 0, m.start()), text.rfind("\n\n", 0, m.start()))
            s1 = text.find(". ", m.end())
            sent = text[s0 + 1: s1 if s1 >= 0 else len(text)]
            if CITED.search(sent):
                continue
            # A literature survey often cites in one sentence and gives the
            # number in the next ("X et al. [13] used ... . The model achieved
            # R2 of ..."): the value still belongs to the cited work.
            p0 = max(text.rfind(". ", 0, max(s0, 0)), text.rfind("\n\n", 0, max(s0, 0)))
            prev = text[p0 + 1: s0 + 1] if s0 > 0 else ""
            if CITED.search(prev) and not OWN.search(sent):
                continue
            # Training-set fit is not a result: drop the value when the sentence
            # is about training alone, or when "train..." directly governs this
            # number ("train R2 = 0.993 and ... test R2 = 0.949").
            lead = text[max(s0 + 1, m.start() - 70): m.start()]
            governed = TRAINING.search(lead) and not TESTING.search(lead[TRAINING.search(lead).end():])
            train_only = bool(governed) or (bool(TRAINING.search(sent)) and not TESTING.search(sent))
            hits.append((m.start(), v, train_only))
    if not hits:
        return None, ""
    (a0, a1), concl = _sections(text)
    in_abs = [v for p, v, _ in hits if a0 <= p < a1]
    if in_abs:
        return max(in_abs), "abstract"
    if concl:
        in_con = [v for p, v, _ in hits if concl[0] <= p < concl[1]]
        if in_con:
            return max(in_con), "conclusion"
    body = [v for _, v, tr in hits if not tr]
    if body:
        return max(body), "body"
    return None, ""


def main():
    corpus = list(csv.DictReader(open(CORPUS, encoding="utf-8")))
    metrics = {}
    for f in EXTR:
        if f.exists():
            for p in json.load(open(f, encoding="utf-8"))["papers"]:
                metrics[p["dedup_id"]] = p.get("metrics", [])

    rows = []
    for r in corpus:
        did = r["dedup_id"]
        tf = TEXTS / f"{did}.txt"
        if not tf.exists():
            rows.append({"dedup_id": did, "year": r.get("year", ""),
                         "protocol": "no_text", "r2": "", "r2_source": ""})
            continue
        text = tf.read_text(encoding="utf-8", errors="ignore")
        proto = classify(text)
        r2, src = headline_r2(text)
        rows.append({"dedup_id": did, "year": r.get("year", ""), "protocol": proto,
                     "r2": "" if r2 is None else round(r2, 4), "r2_source": src})

    with open(OUT / "protocol_classification.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["dedup_id", "year", "protocol", "r2", "r2_source"])
        w.writeheader()
        w.writerows(rows)

    # ── Aggregate ──
    order = ["random_kfold", "blocked_cv", "temporal_holdout", "unclear", "no_text"]
    label = {"random_kfold": "Random k-fold / shuffled",
             "blocked_cv": "Blocked / time-series CV",
             "temporal_holdout": "Temporal holdout",
             "unclear": "Protocol not stated",
             "no_text": "(full text unavailable)"}
    print(f"  Corpus classified: {len(rows)} papers\n")
    print(f"  {'Protocol':30s} {'N':>4s} {'w/ R²':>6s} {'median R²':>10s} {'IQR':>16s}")
    print("  " + "-" * 68)
    summary = {}
    for proto in order:
        grp = [x for x in rows if x["protocol"] == proto]
        r2s = sorted(float(x["r2"]) for x in grp if x["r2"] != "")
        n, nr = len(grp), len(r2s)
        if r2s:
            med = statistics.median(r2s)
            q1 = statistics.median(r2s[:len(r2s)//2]) if len(r2s) > 3 else min(r2s)
            q3 = statistics.median(r2s[(len(r2s)+1)//2:]) if len(r2s) > 3 else max(r2s)
            print(f"  {label[proto]:30s} {n:>4d} {nr:>6d} {med:>10.3f}   [{q1:.2f}, {q3:.2f}]")
            summary[proto] = {"n": n, "n_r2": nr, "median_r2": round(med, 3),
                              "q1": round(q1, 3), "q3": round(q3, 3)}
        else:
            print(f"  {label[proto]:30s} {n:>4d} {nr:>6d} {'—':>10s}")
            summary[proto] = {"n": n, "n_r2": nr, "median_r2": None}
    json.dump(summary, open(OUT / "protocol_summary.json", "w"), indent=1)
    print(f"\n  → protocol_classification.csv, protocol_summary.json")


if __name__ == "__main__":
    main()
