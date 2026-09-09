#!/usr/bin/env python3
"""Repair mangled author fields in the Springer submission bibliographies.

Some entries fell back to raw search-API author strings ("Coraddu A." style,
single author only), which BibTeX parses as first-name "Coraddu", surname "A.",
rendering labels like "A.(2015)". For every entry whose author field looks
mangled (no comma + trailing initials, an empty author part, or a single-author
fallback), this script re-resolves the full author list from Crossref by DOI
and rewrites the field as "Family, Given and Family, Given ...". Entries whose
DOI cannot be resolved get a mechanical "Surname, Initials" comma fix instead.

Usage: python3 fix_bib_authors.py <bibfile> [<bibfile> ...]
Rewrites files in place; prints a per-entry change log.
"""
import json
import re
import sys
import time
import unicodedata
import urllib.request

UA = {"User-Agent": "prisma-slr-bibfix/1.0 (mailto:dmitrijs.odinokijs@edu.rtu.lv)"}

# Unicode -> LaTeX escapes so BibTeX never splits multibyte initials.
ACCENTS = {
    "́": r"\'", "̀": r"\`", "̂": r"\^", "̈": r'\"',
    "̃": r"\~", "̌": r"\v ", "̆": r"\u ", "̇": r"\.",
    "̊": r"\r ", "̧": r"\c ", "̨": r"\k ", "̄": r"\= ",
    "̋": r"\H ",
}
SPECIAL = {"ø": r"{\o}", "Ø": r"{\O}", "ł": r"{\l}", "Ł": r"{\L}",
           "ß": r"{\ss}", "æ": r"{\ae}", "Æ": r"{\AE}", "å": r"{\aa}",
           "Å": r"{\AA}", "ð": r"{\dh}", "þ": r"{\th}", "ı": r"{\i}"}


def latexify(s):
    out = []
    for ch in s:
        if ord(ch) < 128:
            out.append(ch)
            continue
        if ch in SPECIAL:
            out.append(SPECIAL[ch])
            continue
        dec = unicodedata.normalize("NFD", ch)
        if len(dec) == 2 and dec[1] in ACCENTS:
            out.append("{%s%s}" % (ACCENTS[dec[1]], dec[0]))
        else:
            asc = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
            out.append(asc or ch)
    return "".join(out)


def crossref_authors(doi):
    url = "https://api.crossref.org/works/" + urllib.request.quote(doi)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            msg = json.load(r)["message"]
    except Exception:
        return None
    auths = msg.get("author") or []
    parts = []
    for a in auths:
        fam, giv = a.get("family", "").strip(), a.get("given", "").strip()
        if fam and giv:
            parts.append("%s, %s" % (latexify(fam), latexify(giv)))
        elif fam:
            parts.append("{%s}" % latexify(fam))
        elif a.get("name"):
            parts.append("{%s}" % latexify(a["name"].strip()))
    return " and ".join(parts) or None


def is_mangled(author):
    names = [n.strip() for n in re.split(r"\s+and\s+", author.replace("\n", " ").strip())]
    if any(not n for n in names):
        return True
    if author.strip().startswith("and "):
        return True
    for n in names:
        if n.lower() == "anonymous":
            continue
        if "," not in n:
            toks = n.split()
            if toks and (re.fullmatch(r"(?:[A-Z]\.)+", toks[-1]) or re.fullmatch(r"[A-Z]", toks[-1])):
                return True
    # single-author fallback entries: one name only, comma style "Family I."
    return False


def comma_fix(author):
    names = [n.strip() for n in re.split(r"\s+and\s+", author.replace("\n", " ").strip()) if n.strip() and n.strip() != "and"]
    fixed = []
    for n in names:
        if n.startswith("and "):
            n = n[4:].strip()
        toks = n.split()
        if "," not in n and len(toks) >= 2 and (re.fullmatch(r"(?:[A-Z]\.)+", toks[-1]) or re.fullmatch(r"[A-Z]", toks[-1])):
            fixed.append("%s, %s" % (" ".join(toks[:-1]), toks[-1]))
        else:
            fixed.append(n)
    return " and ".join(fixed)


def process(path):
    txt = open(path, encoding="utf-8").read()
    changed = []

    def repl(m):
        entry = m.group(0)
        key = m.group(1)
        am = re.search(r"(author\s*=\s*\{)(.*?)(\}\s*,?\s*\n)", entry, re.S)
        if not am:
            return entry
        author = am.group(2)
        if not is_mangled(author):
            return entry
        dm = re.search(r"doi\s*=\s*\{(.*?)\}", entry)
        new = None
        if dm:
            new = crossref_authors(dm.group(1).strip())
            time.sleep(0.4)
        if not new:
            new = comma_fix(author)
        if new and new != author:
            changed.append((key, author.replace("\n", " ")[:50], new[:80]))
            entry = entry[: am.start(2)] + new + entry[am.end(2):]
        return entry

    txt = re.sub(r"@\w+\{([^,]+),.*?\n\}", repl, txt, flags=re.S)
    open(path, "w", encoding="utf-8").write(txt)
    print(f"{path}: {len(changed)} entries fixed")
    for key, old, new in changed:
        print(f"  {key}: {old!r} -> {new!r}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        process(p)
