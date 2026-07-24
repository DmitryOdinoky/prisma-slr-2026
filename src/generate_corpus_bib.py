#!/usr/bin/env python3
"""
Generate BibTeX for every corpus study from data/final_corpus_updated.csv.

Bibliographic data comes from Crossref (resolved by DOI) so that author lists,
venues, volumes and pages are authoritative rather than scraped search-API
metadata. Responses are cached (workspace/outputs/crossref_cache.json) so
re-runs are cheap and reproducible. Records without a DOI (8/272) fall back to
the corpus metadata verbatim; nothing is invented.

Keys: <firstauthor-surname><year><suffix>. Where a corpus study already has an
entry in the manuscript bibliography (matched by DOI), the EXISTING key is
reused so in-text citations stay stable; those entries are not re-emitted.

Outputs
  workspace/deliverables/corpus_refs.bib   entries for corpus studies not yet
                                           in SLR_final.bib
  workspace/outputs/corpus_bibkeys.json    dedup_id -> bibkey map (for citation
                                           group selection and Table S1)

Run:  python3 src/generate_corpus_bib.py
"""
import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CORPUS = REPO / "data" / "final_corpus_updated.csv"
MAIN_BIB = REPO / "workspace" / "deliverables" / "SLR_final.bib"
OUT_BIB = REPO / "workspace" / "deliverables" / "corpus_refs.bib"
OUT_MAP = REPO / "workspace" / "outputs" / "corpus_bibkeys.json"
CACHE = REPO / "workspace" / "outputs" / "crossref_cache.json"
UA = {"User-Agent": "PRISMA-SLR/1.0 (mailto:dmitry.odinoky@gmail.com)"}


def crossref(doi, cache):
    if doi in cache:
        return cache[doi]
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            m = json.load(r)["message"]
    except Exception:
        m = None
    cache[doi] = m
    time.sleep(1.1)
    return m


def ascii_key(s):
    s = re.sub(r"[^A-Za-z]", "", s)
    return (s or "anon").lower()


GREEK = {"α":"a","β":"b","γ":"g","δ":"d","ε":"e","ζ":"z","η":"i","θ":"th","ι":"i",
         "κ":"k","λ":"l","μ":"m","ν":"n","ξ":"x","ο":"o","π":"p","ρ":"r","σ":"s","ς":"s",
         "τ":"t","υ":"y","φ":"f","χ":"ch","ψ":"ps","ω":"o",
         "Α":"A","Β":"B","Γ":"G","Δ":"D","Ε":"E","Ζ":"Z","Η":"I","Θ":"Th","Ι":"I",
         "Κ":"K","Λ":"L","Μ":"M","Ν":"N","Ξ":"X","Ο":"O","Π":"P","Ρ":"R","Σ":"S",
         "Τ":"T","Υ":"Y","Φ":"F","Χ":"Ch","Ψ":"Ps","Ω":"O"}

def latexsafe(s):
    """pdflatex-safe: romanise Greek, decompose Latin accents to combining-free
    ASCII, drop anything else non-ASCII. Lossy but never invents data."""
    import unicodedata
    s = "".join(GREEK.get(c, c) for c in (s or ""))
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.encode("ascii", "ignore").decode()


def esc(s):
    return latexsafe(s or "").replace("&", r"\&").replace("%", r"\%").replace("#", r"\#")


def main():
    corpus = list(csv.DictReader(open(CORPUS, encoding="utf-8")))
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}

    # existing keys by DOI (do not duplicate; reuse the key)
    main_bib = MAIN_BIB.read_text(encoding="utf-8")
    existing = {}
    for m in re.finditer(r"@\w+\{([^,]+),(.*?)\n\}", main_bib, re.S):
        d = re.search(r"doi\s*=\s*\{([^}]*)\}", m.group(2))
        if d:
            existing[d.group(1).strip().lower()] = m.group(1)

    used_keys = set(re.findall(r"@\w+\{([^,]+),", main_bib))
    entries, keymap, n_cr, n_fallback = [], {}, 0, 0

    for i, r in enumerate(corpus, 1):
        did, doi = r["dedup_id"], (r.get("doi") or "").strip()
        if doi and doi.lower() in existing:
            keymap[did] = existing[doi.lower()]
            continue
        m = crossref(doi, cache) if doi else None
        if m:
            n_cr += 1
            auths = esc(" and ".join(
                f"{a.get('family','')}, {a.get('given','')}".strip(", ")
                for a in m.get("author", []))) or esc(r.get("authors") or "Anonymous")
            title = esc(" ".join(m.get("title") or [r["title"]]))
            venue = esc(" ".join(m.get("container-title") or [r.get("venue") or ""]))
            year = (m.get("issued", {}).get("date-parts") or [[r.get("year")]])[0][0] or r.get("year")
            vol = m.get("volume", "")
            pages = m.get("page", "")
            fam = (m.get("author") or [{}])[0].get("family", "") or (r.get("authors") or "anon").split(",")[0]
            typ = "inproceedings" if m.get("type") == "proceedings-article" else "article"
        else:
            n_fallback += 1
            auths = esc((r.get("authors") or "Anonymous").replace(",", " and"))
            title, venue, year, vol, pages = esc(r["title"]), esc(r.get("venue") or ""), r.get("year"), "", ""
            fam = (r.get("authors") or "anon").split(",")[0].split()[-1] if r.get("authors") else "anon"
            typ = "article"
        base = f"{ascii_key(fam)}{year}"
        key, suf = base, "a"
        while key in used_keys:
            key, suf = base + suf, chr(ord(suf) + 1)
        used_keys.add(key)
        keymap[did] = key
        f = [f"  author = {{{auths}}}", f"  title = {{{title}}}", f"  year = {{{year}}}"]
        f.append(("  booktitle" if typ == "inproceedings" else "  journal") + f" = {{{venue or 'n.a.'}}}")
        if vol: f.append(f"  volume = {{{vol}}}")
        if pages: f.append(f"  pages = {{{pages}}}")
        if doi: f.append(f"  doi = {{{doi}}}")
        entries.append(f"@{typ}{{{key},\n" + ",\n".join(f) + "\n}")
        if i % 40 == 0:
            CACHE.write_text(json.dumps(cache))
            print(f"  {i}/{len(corpus)} processed...", flush=True)

    CACHE.write_text(json.dumps(cache))
    OUT_BIB.write_text("\n\n".join(entries), encoding="utf-8")
    OUT_MAP.write_text(json.dumps(keymap, indent=1))
    print(f"corpus records : {len(corpus)}")
    print(f"reuse existing : {len(corpus) - len(entries)}")
    print(f"new entries    : {len(entries)}  (Crossref {n_cr}, metadata fallback {n_fallback})")
    print(f"-> {OUT_BIB.name}, {OUT_MAP.name}")


if __name__ == "__main__":
    main()
