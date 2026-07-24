#!/usr/bin/env python3
"""
Prepare Springer-submission copies of the two bibliography files.

spbasic.bst renders the `doi` field itself (as "DOI ..." via \\doi{}) for every
entry type, so the DOI remains the locator for entries lacking volume/pages
without any modification; no note injection is needed (an earlier version
injected the DOI into `note`, which duplicated it in the rendered reference).
This script only normalises entry boundaries (single-line and multi-line
entries alike) and drops any stray non-entry text.

Inputs : workspace/deliverables/SLR_final.bib, corpus_refs.bib
Outputs: workspace/jmst_submission/refs_main.bib, refs_corpus.bib

Run:  python3 src/prepare_springer_bibs.py
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "workspace/deliverables"
DST = REPO / "workspace/jmst_submission"


def process(text):
    # split on entry boundaries so single-line and multi-line entries both survive
    chunks = [c.strip() for c in re.split(r"\n(?=@)", text) if c.strip().startswith("@")]
    return "\n\n".join(chunks), len(chunks)


for src, dst in [("SLR_final.bib", "refs_main.bib"), ("corpus_refs.bib", "refs_corpus.bib")]:
    t, n = process((SRC / src).read_text(encoding="utf-8"))
    (DST / dst).write_text(t, encoding="utf-8")
    print(f"{dst}: {n} entries")
