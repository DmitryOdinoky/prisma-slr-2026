#!/usr/bin/env python3
"""
Prepare Springer-submission copies of the two bibliography files.

spbasic.bst formats references as "Author AB (Year) Title. Journal Vol:pages".
For entries where Crossref supplied no volume/pages, the DOI is kept as the
locator (JMST reformatting rule 6e) by injecting it into the entry's `note`
field; entries that already carry volume/pages keep their DOI out of the
rendered reference to match the Springer style.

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
    out, n_note = [], 0
    for e in chunks:
        has_vp = re.search(r"\b(volume|pages)\s*=", e)
        doi = re.search(r"doi\s*=\s*\{([^}]*)\}", e)
        if doi and not has_vp and "note" not in e:
            e = e[: e.rfind("}")] + f",\n  note = {{https://doi.org/{doi.group(1)}}}\n}}"
            n_note += 1
        out.append(e)
    return "\n\n".join(out), n_note


for src, dst in [("SLR_final.bib", "refs_main.bib"), ("corpus_refs.bib", "refs_corpus.bib")]:
    t, n = process((SRC / src).read_text(encoding="utf-8"))
    (DST / dst).write_text(t, encoding="utf-8")
    print(f"{dst}: DOI-as-locator injected into {n} entries lacking volume/pages")
