#!/usr/bin/env python3
"""Page history for levelupfest.com.

Rebuilds history/ from git: for every page, keeps one copy per day of the
version that was replaced that day (the last one), plus history/index.json
for the viewer at /history/. Safe to run any time; output is deterministic.
Run from the repo root with full git history (not a shallow clone).
"""
import json, os, re, subprocess, html
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Vancouver")
OUT = "history"
MIN_BYTES = 5000          # skip tiny redirect stubs
NAMES = {"index.html": "Level Up Fest home", "why.html": "Why", "faq.html": "FAQ",
         "club/index.html": "Level Up Club", "club/sprint/index.html": "Squad Sprint"}
PRIVATE = ("SEAT_REAL=",)  # never republish a copy that holds admin-only member data

def git(*a, binary=False):
    r = subprocess.run(["git", *a], capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")

def pages():
    out = []
    for p in git("ls-files", "*.html").split():
        if p.startswith(OUT + "/") or p.startswith("_"): continue
        if os.path.getsize(p) >= MIN_BYTES: out.append(p)
    return sorted(out)

def slug(p):
    s = p[:-len("/index.html")] if p.endswith("/index.html") else p[:-5]
    return "home" if s == "index" else s.replace("/", "-")

def headline(doc):
    for tag in ("h1", "title", "h2"):
        for m in re.finditer(rf"<{tag}[^>]*>(.*?)</{tag}>", doc, re.S | re.I):
            t = re.sub(r"<[^>]+>", " ", m.group(1))
            if "${" in t: continue
            t = re.sub(r"\s+", " ", html.unescape(t)).strip()
            if t: return t[:120]
    return ""

def stamp(doc, page):
    d = "/" + (page.rsplit("/", 1)[0] + "/" if "/" in page else "")
    tag = f'<base href="{d}"><meta name="robots" content="noindex,nofollow">'
    m = re.search(r"<head[^>]*>", doc, re.I)
    return doc[:m.end()] + tag + doc[m.end():] if m else tag + doc

def day(ts):
    return datetime.fromtimestamp(int(ts), TZ).strftime("%Y-%m-%d")

def main():
    index, keep = [], set()
    for page in pages():
        log = [l.split("\t", 2) for l in git("log", "--follow", "--format=%H\t%ct\t%s", "--", page).splitlines() if l]
        log.reverse()                                   # oldest first
        if len(log) < 2: continue
        versions = {}
        for i in range(len(log) - 1):
            sha, ts, subj = log[i]
            versions[day(log[i + 1][1])] = (sha, ts, subj, log[i + 1][1])   # later same-day versions win
        for down, (sha, ts, subj, down_ts) in sorted(versions.items()):
            try: doc = git("show", f"{sha}:{page}", binary=True).decode("utf-8", "replace")
            except subprocess.CalledProcessError: continue
            if any(k in doc for k in PRIVATE): continue
            rel = f"{OUT}/{slug(page)}/{down}.html"
            keep.add(rel); os.makedirs(os.path.dirname(rel), exist_ok=True)
            new = stamp(doc, page)
            if not os.path.exists(rel) or open(rel, encoding="utf-8").read() != new:
                open(rel, "w", encoding="utf-8").write(new)
            index.append({"page": page, "name": NAMES.get(page, page), "file": "/" + rel,
                          "live": "/" + (page[:-10] if page.endswith("index.html") else page),
                          "headline": headline(doc), "change": subj[:140],
                          "from": day(ts), "down": down, "downAt": int(down_ts), "commit": sha[:7]})
    for root, _, files in os.walk(OUT):
        for f in files:
            p = os.path.join(root, f)
            if p.endswith(".html") and os.path.dirname(p) != OUT and p not in keep: os.remove(p)
    index.sort(key=lambda x: (x["name"], -x["downAt"]))
    j = json.dumps({"pages": sorted({x["name"]: x["live"] for x in index}.items()), "versions": index}, indent=1)
    if not os.path.exists(f"{OUT}/index.json") or open(f"{OUT}/index.json").read() != j:
        open(f"{OUT}/index.json", "w").write(j)
    print(f"{len(index)} saved versions across {len({x['page'] for x in index})} pages")

if __name__ == "__main__":
    main()
