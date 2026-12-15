#!/usr/bin/env python3
"""
Fetch open-access PDFs for screened records via OpenAlex OA locations.

Input : a CSV with dedup_id, title, doi (rows filtered by --where col=value)
Output: PDFs named <dedup_id>_<title>.pdf in --pdf-dir, and a log CSV listing,
        per record, the OA status, the URLs tried and the landing page for the
        records that still need a manual (browser / library) download.

Run:  OPENALEX_API_KEY=... python3 src/helpers/fetch_openalex_oa.py \
          --in <review.csv> --where proposed_decision=FORWARD \
          --pdf-dir workspace/pdfs_reharvest --log <log.csv>
"""
import argparse
import csv
import os
import re
import time
from pathlib import Path

import requests

KEY = os.environ.get("OPENALEX_API_KEY", "")
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) PRISMA-SLR/1.0",
     "Accept": "application/pdf,*/*;q=0.8"}


def stem(did, title):
    return f"{did}_" + re.sub(r"[^A-Za-z0-9]+", "_", title or "")[:80].strip("_")


def oa_lookup(dois):
    """DOI -> (oa_status, [pdf urls], landing url), 50 DOIs per request."""
    out = {}
    for i in range(0, len(dois), 50):
        chunk = dois[i:i + 50]
        params = {"filter": "doi:" + "|".join(chunk), "per-page": 50,
                  "select": "doi,open_access,best_oa_location,locations"}
        if KEY:
            params["api_key"] = KEY
        r = requests.get("https://api.openalex.org/works", params=params, timeout=60)
        r.raise_for_status()
        for w in r.json().get("results", []):
            doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
            urls = []
            for loc in [w.get("best_oa_location")] + (w.get("locations") or []):
                if loc and loc.get("pdf_url") and loc["pdf_url"] not in urls:
                    urls.append(loc["pdf_url"])
            oa = w.get("open_access") or {}
            if oa.get("oa_url") and oa["oa_url"] not in urls:
                urls.append(oa["oa_url"])
            out[doi] = (oa.get("oa_status", ""), urls, f"https://doi.org/{doi}")
        time.sleep(0.2)
    return out


def download(url, dest):
    try:
        r = requests.get(url, headers=H, timeout=60, allow_redirects=True)
        if r.status_code != 200:
            return f"HTTP {r.status_code}"
        if not r.content.startswith(b"%PDF") or len(r.content) < 8192:
            return "not a PDF"
        dest.write_bytes(r.content)
        return "OK"
    except requests.RequestException as e:
        return type(e).__name__


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--where", default="")
    ap.add_argument("--pdf-dir", required=True)
    ap.add_argument("--log", required=True)
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.inp, newline="", encoding="utf-8-sig")))
    if a.where:
        col, val = a.where.split("=", 1)
        rows = [r for r in rows if r.get(col) == val]
    pdf_dir = Path(a.pdf_dir)
    pdf_dir.mkdir(parents=True, exist_ok=True)
    have = {p.name.split("_")[0] for p in pdf_dir.glob("*.pdf") if p.stat().st_size >= 8192}
    info = oa_lookup([r["doi"].strip().lower() for r in rows if r.get("doi", "").strip()])
    log, ok = [], 0
    for i, r in enumerate(rows, 1):
        doi = r.get("doi", "").strip().lower()
        status, urls, landing = info.get(doi, ("", [], f"https://doi.org/{doi}" if doi else ""))
        if doi.startswith("10.48550/arxiv."):
            urls.insert(0, "https://arxiv.org/pdf/" + doi.split("arxiv.", 1)[1])
        dest = pdf_dir / f"{stem(r['dedup_id'], r['title'])}.pdf"
        tried, got = [], r["dedup_id"] in have
        if not got:
            for u in urls:
                res = download(u, dest)
                tried.append(f"{res}: {u}")
                if res == "OK":
                    got = True
                    break
                time.sleep(0.5)
        ok += got
        log.append({"dedup_id": r["dedup_id"], "year": r.get("year", ""), "title": r["title"],
                    "venue": r.get("venue", ""), "doi": doi, "oa_status": status,
                    "retrieved": "YES" if got else "NO", "landing_url": landing,
                    "attempts": " | ".join(tried)})
        if i % 20 == 0:
            print(f"  {i}/{len(rows)}  retrieved={ok}", flush=True)
    with open(a.log, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(log[0]))
        w.writeheader()
        w.writerows(log)
    print(f"  retrieved {ok}/{len(rows)}; log: {a.log}")


if __name__ == "__main__":
    main()
