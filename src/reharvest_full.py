#!/usr/bin/env python3
"""
Complete re-harvest of all five databases over the full publication window.

The first searches kept only the first page of each OpenAlex query (100 records
of several thousand) and the first page of each Semantic Scholar sub-query. This
driver re-runs every database with full paging and reports, for every query, the
number of hits against the number retrieved, so truncation cannot pass silently.

OpenAlex meters requests per day; the harvest is therefore resumable: every page
is written to disk with its cursor, and a re-run continues where the last one
stopped. Set OPENALEX_API_KEY to raise the daily allowance.

Stages (run in order; each is idempotent):
  openalex   cursor-paged OpenAlex harvest            -> openalex_records.csv
  others     arXiv, Scopus, IEEE Xplore (full paging) -> others_records.csv
  (Semantic Scholar: python3 src/ss_reharvest.py --out <dir>)
  merge      combine, deduplicate, drop records already screened in the earlier
             searches, title-screen the new ones      -> new_title_screened.csv

Run:  PRISMA_YEAR_MIN=2015 PRISMA_YEAR_MAX=2026 \
      python3 -u src/reharvest_full.py --out workspace/outputs/reharvest_2026-12 <stage>
"""
import argparse
import collections
import csv
import json
import os
import sys
import time
from pathlib import Path

import requests
from rapidfuzz import fuzz, process

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prisma_pipeline as P

REPO = Path(__file__).resolve().parent.parent
RAW_FIELDS = ["record_id", "title", "authors", "year", "venue", "doi", "url",
              "abstract", "source_database", "string_id"]
LOG_FIELDS = ["run_number", "date", "database", "string_id", "string_label",
              "raw_hits", "records_retrieved", "notes"]
# Record sets already deduplicated and screened by the earlier searches.
PRIOR = [REPO / "data" / "records_deduplicated.csv",
         REPO / "data" / "update_2026" / "records_deduplicated_merged.csv"]
csv.field_size_limit(10 ** 9)


def load(p):
    with open(p, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write(p, rows, fields):
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"  wrote {p} ({len(rows)} rows)")


# ── OpenAlex ──────────────────────────────────────────────────────────────────

def stage_openalex(D):
    out, state_f = D / "openalex_records.csv", D / "openalex_state.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {}
    new_file = not out.exists()
    f = open(out, "a", newline="", encoding="utf-8")
    w = csv.DictWriter(f, fieldnames=RAW_FIELDS)
    if new_file:
        w.writeheader()
    stopped = False
    for sid in "ABCD":
        # Numbered pages work without a key (up to the 10,000th result); cursor
        # paging needs OPENALEX_API_KEY. A string keeps the mode it started in.
        st = state.setdefault(sid, {"mode": "cursor" if P.OPENALEX_API_KEY else "page",
                                    "cursor": "*", "page": 1, "retrieved": 0,
                                    "total": 0, "done": False})
        while not st["done"]:
            params = {"search": P.STRINGS[sid],
                      "filter": f"publication_year:{P.YEAR_MIN}-{P.YEAR_MAX}",
                      "per-page": 200, "select": P.OPENALEX_SELECT}
            if st["mode"] == "cursor":
                params["cursor"] = st["cursor"]
            else:
                params["page"] = st["page"]
            if P.OPENALEX_API_KEY:
                params["api_key"] = P.OPENALEX_API_KEY
            r = requests.get("https://api.openalex.org/works", params=params, timeout=90)
            if r.status_code == 429:
                print(f"  String {sid}: daily request allowance exhausted "
                      f"(resets in {r.headers.get('X-RateLimit-Reset', '?')} s)")
                stopped = True
                break
            if r.status_code >= 500:
                time.sleep(10)
                continue
            r.raise_for_status()
            data = r.json()
            works = data.get("results", [])
            for wk in works:
                w.writerow(P.openalex_record(wk, sid))
            f.flush()
            st["total"] = data["meta"].get("count", st["total"])
            st["retrieved"] += len(works)
            st["cursor"] = data["meta"].get("next_cursor")
            st["page"] += 1
            st["date"] = P.TODAY
            if st["mode"] == "page" and st["total"] > 10000:
                raise SystemExit(f"String {sid}: {st['total']} hits exceed the 10,000 "
                                 "reachable without a key — set OPENALEX_API_KEY")
            if not works or (st["mode"] == "cursor" and not st["cursor"]) \
                    or st["retrieved"] >= st["total"]:
                st["done"] = True
            state_f.write_text(json.dumps(state, indent=1))
            print(f"  String {sid}: {st['retrieved']}/{st['total']}  "
                  f"(allowance left: {r.headers.get('X-RateLimit-Remaining', '?')})", flush=True)
            time.sleep(0.3)
        if stopped:
            break
    f.close()
    for sid, st in state.items():
        print(f"  {sid}: {st['retrieved']}/{st['total']} {'complete' if st['done'] else 'INCOMPLETE'}")
    if not all(state.get(s, {}).get("done") for s in "ABCD"):
        print("  INCOMPLETE — re-run this stage to resume.")
        sys.exit(1)


# ── arXiv, Scopus, IEEE ───────────────────────────────────────────────────────

def stage_others(D, want):
    for name, fn in [("arxiv", P.search_arxiv), ("scopus", P.search_scopus), ("ieee", P.search_ieee)]:
        if name not in want:
            continue
        P.all_raw.clear(); P.search_log.clear(); P.errors.clear()
        fn()
        if P.errors or any(e["notes"] for e in P.search_log):
            print(f"  {name}: errors {P.errors or [e['notes'] for e in P.search_log]} — not saved; re-run")
            continue
        write(D / f"{name}_records.csv", P.all_raw, RAW_FIELDS)
        write(D / f"{name}_log.csv", P.search_log, LOG_FIELDS)


# ── Merge, deduplicate, diff against earlier searches, title-screen ───────────

def norm(t):
    return " ".join((t or "").lower().split())


def stage_merge(D):
    raw, log = [], []
    ss_state = json.loads((D / "ss_harvest_state.json").read_text())
    ss = load(D / "ss_records.csv")
    for sid in "ABCD":
        subs = P.SS_QUERIES[sid]
        log.append({"database": "Semantic Scholar", "string_id": P.STRING_LABELS[sid],
                    "string_label": " | ".join(subs),
                    "raw_hits": sum(ss_state["hits"][q] for q in subs),
                    "records_retrieved": sum(1 for r in ss if r["string_id"] == sid),
                    "notes": f"{len(subs)} keyword sub-queries, paged; retrieved count "
                             f"is after removing records repeated across sub-queries"})
    raw += ss
    oa_state = json.loads((D / "openalex_state.json").read_text())
    # A page interrupted between writing its rows and saving its position is
    # fetched again on resume; keep one copy of each work per search string.
    seen_oa, oa = set(), []
    for r in load(D / "openalex_records.csv"):
        k = (r["string_id"], r["url"] or r["title"])
        if k not in seen_oa:
            seen_oa.add(k)
            oa.append(r)
    for sid in "ABCD":
        st = oa_state[sid]
        assert st["done"], f"OpenAlex string {sid} incomplete"
        log.append({"database": "OpenAlex", "string_id": P.STRING_LABELS[sid],
                    "string_label": P.STRINGS[sid], "raw_hits": st["total"],
                    "records_retrieved": sum(1 for r in oa if r["string_id"] == sid),
                    "notes": "full paging",
                    "date": st.get("date", P.TODAY)})
    raw += oa
    for name in ["arxiv", "scopus", "ieee"]:
        raw += load(D / f"{name}_records.csv")
        log += load(D / f"{name}_log.csv")
    for i, e in enumerate(log, 1):
        e["run_number"] = i
        e.setdefault("date", P.TODAY)
    for i, r in enumerate(raw, 1):
        r["record_id"] = f"RAW-{i:05d}"
    write(D / "search_log.csv", log, LOG_FIELDS)
    write(D / "records_raw.csv", raw, RAW_FIELDS)

    deduped, fuzzy = dedup_fast(raw)
    print(f"\n  {len(raw)} raw -> {len(deduped)} unique ({fuzzy} title matches)")
    ded_fields = ["dedup_id", "title", "authors", "year", "venue", "doi", "url", "abstract",
                  "source_database", "string_id", "also_found_in"]
    write(D / "records_deduplicated.csv", deduped, ded_fields)

    prior = [r for p in PRIOR for r in load(p)]
    prior_dois = {r["doi"].strip().lower() for r in prior if (r.get("doi") or "").strip()}
    prior_titles = [norm(r["title"]) for r in prior if r.get("title")]
    prior_exact = set(prior_titles)
    new = []
    for r in deduped:
        doi, t = (r.get("doi") or "").strip().lower(), norm(r.get("title"))
        if doi and doi in prior_dois:
            continue
        if t and (t in prior_exact or process.extractOne(
                t, prior_titles, scorer=fuzz.ratio, score_cutoff=90)):
            continue
        new.append(r)
    for r in new:
        r["title_screen"], r["title_fail_reason"] = P.screen_title(r.get("title", ""))
        if r["title_screen"] == "MAYBE":
            res = P.screen_title_pass2(r.get("title", ""), r.get("abstract", ""))
            if res:
                r["title_screen"], r["title_fail_reason"] = res
    write(D / "new_title_screened.csv", new, ded_fields + ["title_screen", "title_fail_reason"])

    print(f"\n  Records identified      : {len(raw)}")
    for db, n in collections.Counter(r["source_database"] for r in raw).most_common():
        print(f"    {db:20s}: {n}")
    print(f"  After deduplication     : {len(deduped)}")
    print(f"  Already screened earlier: {len(deduped) - len(new)}")
    print(f"  New records             : {len(new)}")
    ts = collections.Counter(r["title_screen"] for r in new)
    print(f"  Title screen: PASS={ts['PASS']} MAYBE={ts['MAYBE']} FAIL={ts['FAIL']}")
    print(f"  -> forward to abstract screening: {ts['PASS'] + ts['MAYBE']}")


def dedup_fast(records):
    """Same rule as prisma_pipeline.deduplicate (DOI, then title similarity >= 90),
    with an indexed title lookup so it stays tractable at ~20,000 records.
    New-record ids are namespaced 'XREC-' so they cannot collide with the REC-/UREC-
    ids of the earlier searches."""
    keys = ["title", "authors", "year", "venue", "doi", "url", "abstract"]
    by_doi, no_doi = collections.OrderedDict(), []
    for r in records:
        doi = (r.get("doi") or "").strip().lower()
        (by_doi.setdefault(doi, []) if doi else no_doi).append(r)
    deduped = []
    for group in by_doi.values():
        best = dict(max(group, key=lambda r: sum(1 for k in keys if r.get(k))))
        best["_src"] = {f"{r['source_database']}/{r['string_id']}" for r in group}
        deduped.append(best)
    # Collapse the same title appearing under different DOIs / without DOI.
    titles, index, out, matched = [], {}, [], 0
    for r in deduped + [dict(r, _src={f"{r['source_database']}/{r['string_id']}"}) for r in no_doi]:
        t = norm(r.get("title"))
        hit = None
        if t:
            if t in index:
                hit = index[t]
            elif not (r.get("doi") or "").strip():
                m = process.extractOne(t, titles, scorer=fuzz.ratio, score_cutoff=90)
                if m:
                    hit = index[m[0]]
        if hit is not None and not ((r.get("doi") or "").strip() and (out[hit].get("doi") or "").strip()):
            d = out[hit]
            d["_src"] |= r["_src"]
            for k in keys[1:]:
                if not d.get(k) and r.get(k):
                    d[k] = r[k]
            matched += 1
            continue
        if t and t not in index:
            index[t] = len(out)
            titles.append(t)
        out.append(r)
    for i, r in enumerate(out, 1):
        r["dedup_id"] = f"XREC-{i:05d}"
        r["also_found_in"] = "; ".join(sorted(r.pop("_src")))
    return out, matched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["openalex", "others", "merge"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--db", default="arxiv,scopus,ieee")
    a = ap.parse_args()
    D = Path(a.out)
    D.mkdir(parents=True, exist_ok=True)
    {"openalex": stage_openalex, "merge": stage_merge,
     "others": lambda d: stage_others(d, set(a.db.split(",")))}[a.stage](D)


if __name__ == "__main__":
    main()
