#!/usr/bin/env python3
"""
Merge the December 2026 re-harvest into the corpus.

Reads   workspace/outputs/reharvest_2026-12/
            screening_review.csv            reviewer screening of 1,272 records
            candidates_with_pdf.csv         records with a retrieved full text
            fulltext_assessment_2026-12.csv full-text decisions
            new_abstract_screened.csv       record metadata
            extractions_reharvest.json      structured extraction of retrieved texts
        data/final_corpus_updated.csv       corpus before the re-harvest
        data/not_retrievable_updated.csv

Writes  data/final_corpus_updated.csv       combined corpus
        data/not_retrievable_updated.csv    combined not-retrievable list
        data/prisma_flow_reharvest.txt      PRISMA flow of the re-harvest + combined totals
        data/fulltext_assessment_2026-12.csv
        data/reharvest_2026-12/screening_review.csv
        workspace/outputs/reharvest_2026-12/extractions_included.json

Safe to re-run: records carrying an XREC- id are dropped from the corpus and
not-retrievable files before the current decisions are appended.
"""
import csv
import json
from collections import Counter
from pathlib import Path

csv.field_size_limit(10**9)
REPO = Path(__file__).resolve().parent.parent
RH = REPO / "workspace" / "outputs" / "reharvest_2026-12"
DATA = REPO / "data"
MIRROR = REPO / "workspace" / "outputs" / "update_2026_final"   # working copy read by older scripts


def read(p, enc="utf-8-sig"):
    return list(csv.DictReader(open(p, encoding=enc)))


def write(p, rows, fields):
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    meta = {r["dedup_id"]: r for r in read(RH / "new_abstract_screened.csv")}
    review = read(RH / "screening_review.csv")
    for r in review:
        r["decision"] = r.get("reviewer_decision") or r["proposed_decision"]
        r["reason"] = r.get("reviewer_note") or r["proposed_reason"]
    forward = [r for r in review if r["decision"] == "FORWARD"]
    cand = {r["dedup_id"]: r for r in read(RH / "candidates_with_pdf.csv")}
    ft = read(RH / "fulltext_assessment_2026-12.csv")
    assert {r["dedup_id"] for r in ft} == set(cand), "assessment and retrieved set differ"
    assert set(cand) <= {r["dedup_id"] for r in forward}
    included = [r for r in ft if r["decision"] == "INCLUDE"]
    excluded = [r for r in ft if r["decision"] != "INCLUDE"]
    missing = [r for r in forward if r["dedup_id"] not in cand]

    # ── corpus ──
    corpus = [r for r in read(DATA / "final_corpus_updated.csv") if not r["dedup_id"].startswith("XREC-")]
    # Full-corpus reassessment of December 2026: every study of the earlier
    # corpus was re-read against the eligibility criteria; the records listed
    # in fulltext_reassessment_2026-12.csv were excluded (reasons per record).
    reassessed = {r["dedup_id"] for r in read(DATA / "fulltext_reassessment_2026-12.csv")}
    n_before = len({r["dedup_id"] for r in corpus} | reassessed)
    corpus = [r for r in corpus if r["dedup_id"] not in reassessed]
    n_kept = len(corpus)
    fields = list(corpus[0])
    corpus += [cand[r["dedup_id"]] for r in included]
    assert len({r["dedup_id"] for r in corpus}) == len(corpus)
    dois = Counter(r["doi"].lower().strip() for r in corpus if r["doi"].strip())
    assert not [d for d, n in dois.items() if n > 1], [d for d, n in dois.items() if n > 1]

    nr = [r for r in read(DATA / "not_retrievable_updated.csv") if not r["dedup_id"].startswith("XREC-")]
    nr_before = len(nr)
    nr_fields = list(nr[0])
    for r in missing:
        m = meta[r["dedup_id"]]
        nr.append({"dedup_id": r["dedup_id"], "title": m["title"], "year": m["year"], "doi": m["doi"],
                   "source_database": m["source_database"], "abstract_screen": m["abstract_screen"],
                   "reason": "not-retrievable (paywalled or no PDF located)"})

    for d in (DATA, MIRROR):
        write(d / "final_corpus_updated.csv", corpus, fields)
        write(d / "not_retrievable_updated.csv", nr, nr_fields)
    write(DATA / "fulltext_assessment_2026-12.csv", ft, list(ft[0]))
    write(DATA / "reharvest_2026-12" / "screening_review.csv", review,
          ["dedup_id", "year", "title", "venue", "doi", "source_database", "automated_screen", "decision", "reason"])

    inc_ids = {r["dedup_id"] for r in included}
    papers = [p for p in json.load(open(RH / "extractions_reharvest.json", encoding="utf-8"))["papers"]
              if p["dedup_id"] in inc_ids]
    assert len(papers) == len(inc_ids)
    json.dump({"papers": papers}, open(RH / "extractions_included.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # ── PRISMA flow ──
    log = read(RH / "search_log.csv")
    key = next(k for k in log[0] if "retriev" in k.lower() or "kept" in k.lower() or "records" in k.lower())
    dbkey = next(k for k in log[0] if "database" in k.lower() or k.lower() in ("db", "source"))
    by_db = Counter()
    for r in log:
        by_db[r[dbkey]] += int(r[key] or 0)
    n_dedup = len(read(RH / "records_deduplicated.csv"))
    title = read(RH / "new_title_screened.csv")
    n_new = len(title)
    n_abs = len(meta)
    auto = Counter(r["automated_screen"] for r in review)
    scr_ex = Counter()
    for r in review:
        if r["decision"] != "FORWARD":
            t = r["reason"]
            g = ("no abstract and title outside scope" if t.startswith("no abstract") else
                 "grey literature (thesis, report)" if t.startswith("grey") else
                 "no English full text" if t.startswith("no English") else
                 "duplicate preprint" if t.startswith("duplicate") else
                 "review, book or proceedings volume" if t.startswith("review") else
                 "machinery fault diagnosis or maintenance" if t.startswith("machinery") else
                 "design-stage hydrodynamics or ship motions" if t.startswith("design") else
                 "other domain or other maritime topic")
            scr_ex[g] += 1
    ft_ex = Counter(r["reason"] for r in excluded)
    L = []
    a = L.append
    a("PRISMA 2020 flow — complete re-harvest of 15 December 2026 (2015-2026)")
    a("=" * 78)
    a(f"Records identified (databases)                         {sum(by_db.values()):>7}")
    for db, n in by_db.most_common():
        a(f"  {db:<52} {n:>7}")
    a(f"After deduplication                                    {n_dedup:>7}")
    a(f"  already screened in the April/July 2026 searches     {n_dedup - n_new:>7}")
    a(f"  new records screened                                 {n_new:>7}")
    a(f"After title screening                                  {n_abs:>7}")
    a(f"After automated abstract screening                     {len(review):>7}")
    a(f"  INCLUDE                                              {auto['INCLUDE']:>7}")
    a(f"  no abstract available (screened on title)            {auto['UNCERTAIN']:>7}")
    a(f"Excluded at reviewer screening                         {len(review) - len(forward):>7}")
    for g, n in scr_ex.most_common():
        a(f"  {g:<52} {n:>7}")
    a(f"Reports sought for retrieval                           {len(forward):>7}")
    a(f"Not retrievable                                        {len(missing):>7}")
    a(f"Full texts assessed                                    {len(ft):>7}")
    a(f"Excluded at full-text assessment                       {len(excluded):>7}")
    for g, n in ft_ex.most_common():
        a(f"  {g[:70]:<70} {n:>3}")
    a(f"Studies included from the re-harvest                   {len(included):>7}")
    a("-" * 78)
    a(f"Corpus before the re-harvest (11 November 2026)        {n_before:>7}")
    a(f"  excluded at the full-corpus reassessment (Dec 2026)  {n_before - n_kept:>7}")
    a(f"  retained                                             {n_kept:>7}")
    a(f"COMBINED CORPUS                                        {len(corpus):>7}")
    a(f"Not retrievable, combined                              {len(nr):>7}   ({nr_before} + {len(missing)})")
    a("")
    a("Year distribution of combined corpus (re-harvest share in brackets):")
    yc = Counter(r["year"] for r in corpus)
    yn = Counter(r["year"] for r in included)
    for y in sorted(yc):
        a(f"  {y}: {yc[y]:>3}  (+{yn.get(y, 0)})")
    txt = "\n".join(L) + "\n"
    (DATA / "prisma_flow_reharvest.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
