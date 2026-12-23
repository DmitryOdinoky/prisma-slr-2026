#!/usr/bin/env python3
"""
Recompute every PRISMA stage count of the review from the released records.

Needs no API key and no full text: it only reads the CSV files in data/.
Each count is derived from the per-record files (one row per record with its
decision), the stages are checked against each other, and the script stops with
an error if a subtraction does not close.

Output: data/prisma_counts.json            all counts (two search phases + total)
        data/fulltext_exclusions_all.csv   every report excluded at full text,
                                           with its reason and reason category
        <deliverables>/prisma_flow_diagram.tex, prisma_table.tex
                                           (only if the folder exists)

Run:    python3 src/prisma_counts.py
"""
import collections
import csv
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DELIV = Path(os.environ.get("PRISMA_DELIVERABLES") or ROOT / "workspace" / "deliverables")

DATABASES = ["Semantic Scholar", "OpenAlex", "arXiv", "Scopus", "IEEE Xplore"]


def rows(rel):
    with open(DATA / rel, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def category(reason):
    """Map the free-text full-text exclusion reason to one of seven categories."""
    t = reason.lower()
    if t.startswith("duplicate") or "duplicate" in t[:40]:
        return "Duplicate of an included study"
    if "no english" in t:
        return "No English full text"
    if "preprint without" in t or "ssrn preprint" in t:
        return "Not a peer-reviewed primary study"
    if ("thesis" in t or "poster" in t or "book chapter" in t or t.startswith("publication type")
            or "proceedings" in t or "grey" in t):
        return "Not a peer-reviewed primary study"
    if ("prediction target" in t or "other maritime topic" in t or "energy-system" in t
            or "off-scope" in t or "out of scope: other" in t):
        return "Other prediction target or topic"
    if ("no ship data" in t or "not trained on operational" in t or "operational origin" in t
            or "not trained on ship operational" in t):
        return "Not trained on operational data of real ships"
    if "no learned" in t or "no supervised" in t or "unsupervised" in t or "routing" in t:
        return "No supervised learned prediction model"
    if "no quantitative" in t:
        return "No quantitative accuracy metric"
    if "review" in t:
        return "Not a peer-reviewed primary study"
    if "out of scope" in t or "non-maritime" in t or t.startswith(("e1", "i1", "e5")):
        return "Other prediction target or topic"
    raise ValueError(f"unmapped exclusion reason: {reason!r}")


CATEGORY_ORDER = [
    "Other prediction target or topic",
    "Not trained on operational data of real ships",
    "No supervised learned prediction model",
    "Not a peer-reviewed primary study",
    "No English full text",
    "No quantitative accuracy metric",
    "Duplicate of an included study",
]


def by_database(recs):
    c = collections.Counter(r["source_database"] for r in recs)
    assert set(c) <= set(DATABASES), set(c) - set(DATABASES)
    return {d: c.get(d, 0) for d in DATABASES}


def earlier_rounds():
    """Searches of 17 April and 14 July 2026 (first result page only for
    OpenAlex and Semantic Scholar)."""
    raw_a, raw_j = rows("records_raw.csv"), rows("update_2026/records_raw_merged.csv")
    ded_a, ded_j = rows("records_deduplicated.csv"), rows("update_2026/records_deduplicated_merged.csv")
    tit_a = rows("title_screened.csv")
    abs_a, abs_j = rows("abstract_screened.csv"), rows("update_2026/abstract_screened_merged.csv")
    recon = rows("abstract_reconsider_2026-07.csv")

    identified = by_database(raw_a + raw_j)
    n_identified = len(raw_a) + len(raw_j)
    # July records that were not already among the April records went to title
    # screening; the July abstract file holds exactly the July title passes.
    fwd_title_a = sum(r["title_screen"] in ("PASS", "MAYBE") for r in tit_a)
    assert fwd_title_a == len(abs_a)
    fwd_title_j = len(abs_j)
    new_j = 348                      # July records not in the April set (prisma_flow_update.txt)
    assert len(ded_j) - new_j == 7
    screened = len(ded_a) + new_j
    excl_title = (len(ded_a) - fwd_title_a) + (new_j - fwd_title_j)
    fwd_abs = sum(r["abstract_screen"] in ("INCLUDE", "UNCERTAIN") for r in abs_a + abs_j)
    readmitted = sum(r["decision"] == "READMIT" for r in recon)
    sought = fwd_abs + readmitted
    excl_abs = (fwd_title_a + fwd_title_j) - sought
    return {
        "identified": n_identified, "identified_by_database": identified,
        "duplicates_removed": n_identified - screened,
        "screened": screened,
        "excluded_title": excl_title, "excluded_abstract": excl_abs, "excluded_reviewer": 0,
        "abstract_exclusions_reconsidered": len(recon), "abstract_readmitted": readmitted,
        "sought": sought,
    }


def december():
    """Complete search of 15 December 2026 (all result pages)."""
    log = rows("reharvest_2026-12/search_log.csv")
    ded = rows("reharvest_2026-12/records_deduplicated.csv")
    tit = rows("reharvest_2026-12/new_title_screened.csv")
    ab = rows("reharvest_2026-12/new_abstract_screened.csv")
    rev = rows("reharvest_2026-12/screening_review.csv")

    identified = {d: 0 for d in DATABASES}
    for r in log:
        identified[r["database"]] += int(r["records_retrieved"])
        assert r["database"] == "Semantic Scholar" or r["raw_hits"] == r["records_retrieved"], r
    n_identified = sum(identified.values())
    fwd_title = sum(r["title_screen"] in ("PASS", "MAYBE") for r in tit)
    assert fwd_title == len(ab)
    fwd_abs = sum(r["abstract_screen"] in ("INCLUDE", "UNCERTAIN") for r in ab)
    assert fwd_abs == len(rev)
    sought = sum(r["decision"] == "FORWARD" for r in rev)
    return {
        "identified": n_identified, "identified_by_database": identified,
        "duplicates_within_search": n_identified - len(ded),
        "already_screened_in_earlier_rounds": len(ded) - len(tit),
        "duplicates_removed": n_identified - len(tit),
        "screened": len(tit),
        "excluded_title": len(tit) - fwd_title,
        "excluded_abstract": len(ab) - fwd_abs,
        "excluded_reviewer": len(rev) - sought,
        "records_without_abstract_at_reviewer_screening":
            sum(r["automated_screen"] == "UNCERTAIN" for r in rev),
        "reviewer_exclusion_reasons": dict(collections.Counter(
            r["reason"] for r in rev if r["decision"] != "FORWARD").most_common()),
        "sought": sought,
    }


def reread():
    """Automated exclusions re-read by a reviewer in December 2026 (Step 4b).
    Every automated exclusion whose title names a vessel and a performance
    quantity was re-read (selection rule: src/reread_exclusions.py);
    the re-admitted records went on to full-text retrieval."""
    out = {}
    rev = rows("automated_exclusion_review.csv")
    for ph in ("earlier", "december"):
        r = [x for x in rev if phase(x["dedup_id"]) == ph]
        out[ph] = {
            "automated_exclusions_reread": len(r),
            "reread_readmitted_title": sum(x["decision"] == "READMIT" and x["automated_stage"] == "title" for x in r),
            "reread_readmitted_abstract": sum(x["decision"] == "READMIT" and x["automated_stage"] == "abstract" for x in r),
        }
    return out


def fulltext():
    corpus = rows("final_corpus_updated.csv")
    notret = rows("not_retrievable_updated.csv")
    excl = []
    for rel, stage in [
        ("fulltext_assessment_2026-07.csv", "Full-text assessment, July 2026"),
        ("fulltext_reassessment_2026-09.csv", "Reassessment, September 2026"),
        ("fulltext_reassessment_2026-11.csv", "Reassessment, November 2026"),
        ("fulltext_reassessment_2026-12.csv", "Full-corpus reassessment, December 2026"),
        ("fulltext_assessment_2026-12.csv", "Full-text assessment, December 2026 search"),
        ("fulltext_assessment_reread_2026-12.csv", "Full-text assessment of re-admitted automated exclusions, December 2026"),
    ]:
        for r in rows(rel):
            if r["decision"] == "INCLUDE":
                continue
            excl.append({"dedup_id": r["dedup_id"], "search": phase(r["dedup_id"]), "excluded_at": stage,
                         "category": r.get("category") or category(r["reason"]), "reason": r["reason"],
                         "year": r.get("year", ""), "title": r.get("title", "")})
    ids = [e["dedup_id"] for e in excl]
    assert len(ids) == len(set(ids)), "a report is excluded twice"
    assert not set(ids) & {r["dedup_id"] for r in corpus}, "an excluded report is in the corpus"
    out = {}
    for ph in ("earlier", "december"):
        e = [x for x in excl if x["search"] == ph]
        out[ph] = {
            "not_retrieved": sum(phase(r["dedup_id"]) == ph for r in notret),
            "excluded_fulltext": len(e),
            "excluded_fulltext_by_reason": {c: sum(x["category"] == c for x in e) for c in CATEGORY_ORDER},
            "included": sum(phase(r["dedup_id"]) == ph for r in corpus),
        }
    for ph in ("earlier", "december"):
        e = [x for x in excl if x["search"] == ph]
        out[ph]["excluded_reassessment_december"] = sum("Full-corpus reassessment" in x["excluded_at"] for x in e)
        out[ph]["excluded_reread_assessment"] = sum("re-admitted" in x["excluded_at"] for x in e)
        out[ph]["excluded_first_assessment"] = (len(e) - out[ph]["excluded_reassessment_december"]
                                                - out[ph]["excluded_reread_assessment"])
    return out, excl


def phase(dedup_id):
    return "december" if dedup_id.startswith("XREC") else "earlier"


def tex_int(n):
    return f"{n:,}".replace(",", "{,}")


def diagram(T):
    """PRISMA 2020 flow diagram for the whole review (all three searches)."""
    n = lambda k: f"{T[k]:,}"
    db = "\\\\ ".join(f"{d} (n = {T['identified_by_database'][d]:,})" for d in DATABASES)
    short = {"Not trained on operational data of real ships": "not trained on ship operational data",
             "No supervised learned prediction model": "no supervised learned model"}
    reasons = "\\\\ ".join(f"{short.get(c, c[0].lower() + c[1:])} (n = {T['excluded_fulltext_by_reason'][c]})"
                           for c in CATEGORY_ORDER)
    return r"""\documentclass[border=8pt]{standalone}
\usepackage[T1]{fontenc}\usepackage{helvet}\renewcommand{\familydefault}{\sfdefault}
\usepackage{tikz}
\usetikzlibrary{positioning,arrows.meta,calc}
\begin{document}
\begin{tikzpicture}[
  box/.style={draw, rounded corners=1pt, align=left, font=\footnotesize, inner sep=6pt, text width=5.6cm},
  sbox/.style={box, text width=5.9cm},
  phase/.style={draw, fill=black!8, rotate=90, align=center, font=\footnotesize\bfseries, inner sep=5pt, minimum width=2.2cm},
  arr/.style={-{Stealth[length=2.2mm]}, thick}]

\node[box] (id) {\textbf{Records identified from databases in the three searches (n = %(identified)s)}\\
%(db)s};
\node[sbox, right=1.1cm of id] (dup) {\textbf{Records removed before screening:}\\ duplicate records, within and between searches (n = %(duplicates_removed)s)};
\node[box, below=0.9cm of id] (scr) {\textbf{Records screened}\\ (title and abstract) (n = %(screened)s)};
\node[sbox, right=1.1cm of scr] (excl) {\textbf{Records excluded (n = %(excluded_screening)s)}\\ at title screening (n = %(excluded_title)s)\\ at abstract screening (n = %(excluded_abstract)s)\\ at reviewer screening (n = %(excluded_reviewer)s)};
\node[box, below=0.9cm of scr] (sought) {\textbf{Reports sought for retrieval}\\ (n = %(sought)s)};
\node[sbox, right=1.1cm of sought] (notret) {\textbf{Reports not retrieved (n = %(not_retrieved)s)}};
\node[box, below=0.9cm of sought] (assess) {\textbf{Reports assessed for eligibility}\\ (n = %(assessed)s)};
\node[sbox, below=0.45cm of notret] (ftexcl) {\textbf{Reports excluded (n = %(excluded_fulltext)s):}\\ %(reasons)s};
\node[box] (incl) at ($(assess |- ftexcl.south)+(0,-0.2cm)$) {\textbf{Studies included in review}\\ (n = %(included)s)};

\draw[arr] (id) -- (dup);
\draw[arr] (id) -- (scr);
\draw[arr] (scr) -- (excl);
\draw[arr] (scr) -- (sought);
\draw[arr] (sought) -- (notret);
\draw[arr] (sought) -- (assess);
\draw[arr] (assess) -- (assess -| ftexcl.west);
\draw[arr] (assess) -- (incl);

\node[phase] at ($(id.west)+(-0.85cm,0)$) {Identification};
\node[phase] at ($(scr.west)!0.5!(assess.west)+(-0.85cm,0)$) {Screening};
\node[phase] at ($(incl.west)+(-0.85cm,0)$) {Included};
\end{tikzpicture}
\end{document}
""" % dict(identified=n("identified"), db=db, duplicates_removed=n("duplicates_removed"),
           screened=n("screened"), excluded_screening=n("excluded_screening"),
           excluded_title=n("excluded_title"), excluded_abstract=n("excluded_abstract"),
           excluded_reviewer=n("excluded_reviewer"), sought=n("sought"),
           not_retrieved=n("not_retrieved"), assessed=n("assessed"),
           excluded_fulltext=n("excluded_fulltext"), reasons=reasons, included=n("included"))


def table(E, D, T):
    """Body of the manuscript's stage-count table: earlier searches, December, total."""
    def line(label, key, bold=False, sub=None):
        vals = []
        for P in (E, D, T):
            v = P[key] if sub is None else P[key][sub]
            vals.append("--" if v == 0 and key == "excluded_reviewer" and P is E else tex_int(v))
        if bold:
            return f"\\textbf{{{label}}} & " + " & ".join(f"\\textbf{{{v}}}" for v in vals) + r" \\"
        return f"{label} & " + " & ".join(vals) + r" \\"
    out = [line("Records identified", "identified", bold=True)]
    out += [line(f"\\quad {d}", "identified_by_database", sub=d) for d in DATABASES]
    out += [line("Duplicates removed", "duplicates_removed"), r"\midrule",
            line("Records screened", "screened", bold=True),
            line("\\quad excluded at title screening", "excluded_title"),
            line("\\quad excluded at abstract screening", "excluded_abstract"),
            line("\\quad excluded at reviewer screening", "excluded_reviewer"), r"\midrule",
            line("Reports sought for retrieval", "sought", bold=True),
            line("\\quad not retrieved", "not_retrieved"),
            line("Reports assessed in full text", "assessed", bold=True),
            line("\\quad excluded", "excluded_fulltext"), r"\midrule",
            line("Studies included", "included", bold=True)]
    return "\n".join(out) + "\n"


def main():
    E, D = earlier_rounds(), december()
    ft, excl = fulltext()
    E.update(ft["earlier"])
    D.update(ft["december"])
    rr = reread()
    for P, ph in ((E, "earlier"), (D, "december")):
        # records re-admitted at the re-reading are no longer exclusions of the
        # automated screen that had removed them; they were sought for retrieval
        P.update(rr[ph])
        P["excluded_title"] -= P["reread_readmitted_title"]
        P["excluded_abstract"] -= P["reread_readmitted_abstract"]
        P["reread_readmitted"] = P["reread_readmitted_title"] + P["reread_readmitted_abstract"]
        P["sought"] += P["reread_readmitted"]
    for P in (E, D):
        P["excluded_screening"] = P["excluded_title"] + P["excluded_abstract"] + P["excluded_reviewer"]
        P["assessed"] = P["sought"] - P["not_retrieved"]
        # every stage has to close
        assert P["identified"] - P["duplicates_removed"] == P["screened"]
        assert P["screened"] - P["excluded_screening"] == P["sought"], P
        assert P["assessed"] - P["excluded_fulltext"] == P["included"], P
        assert sum(P["excluded_fulltext_by_reason"].values()) == P["excluded_fulltext"]
    T = {}
    for k in ("identified", "duplicates_removed", "screened", "excluded_title", "excluded_abstract",
              "excluded_reviewer", "excluded_screening", "sought", "not_retrieved", "assessed",
              "excluded_fulltext", "included", "automated_exclusions_reread", "reread_readmitted"):
        T[k] = E[k] + D[k]
    for k in ("identified_by_database", "excluded_fulltext_by_reason"):
        T[k] = {x: E[k][x] + D[k][x] for x in E[k]}
    assert T["included"] == len(rows("final_corpus_updated.csv"))

    counts = {"earlier_searches_2026-04-17_and_2026-07-14": E,
              "complete_search_2026-12-15": D, "whole_review": T}
    with open(DATA / "prisma_counts.json", "w", encoding="utf-8") as f:
        json.dump(counts, f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(DATA / "fulltext_exclusions_all.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(excl[0]))
        w.writeheader()
        w.writerows(sorted(excl, key=lambda e: (CATEGORY_ORDER.index(e["category"]), e["dedup_id"])))

    print(f"{'stage':38s}{'Apr/Jul':>10s}{'Dec':>10s}{'total':>10s}")
    for k in ("identified", "duplicates_removed", "screened", "excluded_title", "excluded_abstract",
              "excluded_reviewer", "sought", "not_retrieved", "assessed", "excluded_fulltext", "included"):
        print(f"{k:38s}{E[k]:>10,}{D[k]:>10,}{T[k]:>10,}")
    for c in CATEGORY_ORDER:
        print(f"  {c:36s}{E['excluded_fulltext_by_reason'][c]:>10}{D['excluded_fulltext_by_reason'][c]:>10}"
              f"{T['excluded_fulltext_by_reason'][c]:>10}")
    if DELIV.is_dir():
        (DELIV / "prisma_flow_diagram.tex").write_text(diagram(T), encoding="utf-8")
        (DELIV / "prisma_table.tex").write_text(table(E, D, T), encoding="utf-8")
        print(f"wrote {DELIV / 'prisma_flow_diagram.tex'} and prisma_table.tex")


if __name__ == "__main__":
    main()
