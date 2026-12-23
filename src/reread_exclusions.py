#!/usr/bin/env python3
"""
Select the automated exclusions that a reviewer re-read (selection Step 4b).

The automated title and abstract screens match expressions as character
strings, so a short exclusion term can match inside a longer word ("port" in
"reports") and an abstract can be excluded for naming an out-of-scope topic
only as an application.  To recover such records, every automated exclusion
whose TITLE names both a vessel and a performance quantity was re-read by a
reviewer.  This script reproduces that selection from the screening files and
checks it against the recorded decisions in data/automated_exclusion_review.csv.

Needs no API key.  Run:  python3 src/reread_exclusions.py
"""
import collections
import csv
import re
import sys
from pathlib import Path

csv.field_size_limit(10**9)
DATA = Path(__file__).resolve().parent.parent / "data"

VESSEL = re.compile(
    r"(?<![a-z])(ships?|vessels?|maritime|marine|tankers?|bulk carriers?|container ?ships?|"
    r"ferr(y|ies)|tugs?|tugboats?|cruise|shipping|naval|hull|propeller)(?![a-z])")
PERFORMANCE = re.compile(
    r"fuel|(?<![a-z])speed|propulsion|shaft power|engine power|"
    r"power (prediction|estimation|demand|consumption)|energy (consumption|efficiency)|"
    r"performance|consumption|resistance|fouling|emission|carbon intensity|(?<![a-z])cii(?![a-z])")


def rows(rel):
    with open(DATA / rel, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def selected(title):
    t = title.lower()
    return bool(VESSEL.search(t) and PERFORMANCE.search(t))


def key(r):
    return r["doi"].strip().lower() or re.sub(r"[^a-z0-9]", "", r["title"].lower())


def automated_exclusions():
    """(search, stage, record) for every record removed by an automated screen
    and not re-read by a reviewer before."""
    out = []
    # April and July: title exclusions.  Abstract exclusions of these searches
    # were all re-read in July (data/abstract_reconsider_2026-07.csv), and so
    # were the title exclusions listed there.
    reread = {(r["arm"], r["dedup_id"]) for r in rows("abstract_reconsider_2026-07.csv")}
    april = rows("title_screened.csv")
    for r in april:
        if r["title_screen"] == "FAIL" and ("original", r["dedup_id"]) not in reread:
            out.append(("April", "title", r))
    # July records carry the prefix U in the merged corpus; records already
    # found in April (same DOI or title) were not screened again.
    known = {key(r) for r in april}
    for r in rows("update_2026/title_screened_merged.csv"):
        if key(r) in known:
            continue
        if r["title_screen"] == "FAIL" and ("update-2026", r["dedup_id"]) not in reread:
            out.append(("July", "title", dict(r, dedup_id="U" + r["dedup_id"])))
    # December: title and abstract exclusions (none had been re-read).
    for r in rows("reharvest_2026-12/new_title_screened.csv"):
        if r["title_screen"] == "FAIL":
            out.append(("December", "title", r))
    for r in rows("reharvest_2026-12/new_abstract_screened.csv"):
        if r["abstract_screen"] == "EXCLUDE":
            out.append(("December", "abstract", r))
    return out


def main():
    excl = automated_exclusions()
    sel = [(s, st, r) for s, st, r in excl if selected(r["title"])]
    review = {r["dedup_id"]: r for r in rows("automated_exclusion_review.csv")}
    print(f"automated exclusions not re-read before: {len(excl):,}")
    print(f"title names a vessel and a performance quantity: {len(sel)}")
    print(collections.Counter((s, st) for s, st, _ in sel))
    ids = {r["dedup_id"] for _, _, r in sel}
    missing, extra = ids - set(review), set(review) - ids
    if missing or extra:
        sys.exit(f"selection and review file differ: missing {sorted(missing)[:10]}, extra {sorted(extra)[:10]}")
    print("decisions:", dict(collections.Counter(r["decision"] for r in review.values())))


if __name__ == "__main__":
    main()
