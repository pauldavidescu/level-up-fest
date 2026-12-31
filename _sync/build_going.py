#!/usr/bin/env python3
"""Rebuild club/going.json ("Who's going" chips) from the Members Sheet.

Usage: python3 _sync/build_going.py profiles.json bookings.json lunches.json club/going.json
Each input is a Google Sheets get_values result ({"values": [[header...], [row...]]})
for Profiles!A1:BK1000, Bookings!A1:H1000 and Lunches!A1:D100.

Rules (keep in step with the portal's goingInner()):
- Only bookings with Status "Booked", only for events whose date is today or later (Vancouver time).
- Named (first name + last initial, photo) only if the member's "Share bio OK" is TRUE;
  everyone else is counted in "more". Test accounts are skipped.
- A member with no "Member since" date is still in review: shown with pend:true.
- Also writes club/table.json (homepage "Who's at the table" strip).
- Hand-set fields are kept: "hosts", "open", and each person's private profile link token "t"
  (tokens are made locally from profile-links.json, never by this script).
Prints CHANGED or UNCHANGED.
"""
import json, sys, datetime, re

def table(path):
    d = json.load(open(path))
    rows = d.get("values", d) if isinstance(d, dict) else d
    head = rows[0]
    return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in rows[1:]]

def short(full):
    parts = str(full).split()
    if not parts: return ""
    if len(parts) == 1: return parts[0]
    first = " ".join(parts[:2]) if parts[0] in ("José", "Jose") and len(parts) > 2 else parts[0]
    rest = parts[len(first.split()):]
    return f"{first} {rest[0][0]}." if rest else first

def photo(url):
    url = str(url).strip()
    if not url: return ""
    if "googleusercontent.com/d/" in url and "=" not in url.rsplit("/", 1)[-1]:
        return url + "=w96-h96-c"
    return url

def parse_date(s):
    try: return datetime.datetime.strptime(str(s).strip(), "%a %b %d, %Y").date()
    except ValueError: return None

def main(pf, bf, lf, out):
    allp = table(pf)
    profiles = {p["Member ID (Clerk)"]: p for p in allp if str(p.get("Member ID (Clerk)", "")).strip()}
    # Paul 2026-12-31: people he adds by hand (no account yet) have no Member ID, so match their booking to a profile by email
    byemail = {str(p.get("Email", "")).strip().lower(): p for p in allp if str(p.get("Email", "")).strip()}
    bookings = table(bf)
    lunches = {l["Lunch ID"]: l for l in table(lf)}
    old = json.load(open(out))
    today = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=8)).date()
    tok = {}
    for k, v in old.items():
        if isinstance(v, dict):
            for p in v.get("people", []) + v.get("hosts", []):
                if p.get("t"): tok[p["n"]] = p["t"]
    new = {"_note": "Who's going, built from the Bookings tab (status Booked) by _sync/build_going.py. Named only if Share bio OK."}
    seen = {}
    for b in bookings:
        if str(b.get("Status", "")).strip() != "Booked": continue
        lid = b.get("Lunch ID", "")
        d = parse_date(lunches.get(lid, {}).get("Date", ""))
        if not d or d < today: continue
        mid = b.get("Member ID (Clerk)", "")
        em = str(b.get("Email", "")).strip().lower()
        if (lid, mid or em) in seen: continue
        seen[(lid, mid or em)] = 1
        p = profiles.get(mid) or byemail.get(em, {})
        full = p.get("Full name") or b.get("Name", "")
        if "test" in str(full).lower() or "example.com" in str(b.get("Email", "")): continue
        g = new.setdefault(lid, {"people": []})
        if str(p.get("Share bio OK", "")).upper() == "TRUE":
            n = short(full)
            e = {"n": n}
            if tok.get(n): e["t"] = tok[n]
            if photo(p.get("Photo link")): e["ph"] = photo(p.get("Photo link"))
            if not str(p.get("Member since", "")).strip(): e["pend"] = True
            g["people"].append(e)
        else:
            g["more"] = g.get("more", 0) + 1
    for k, v in old.items():
        if not isinstance(v, dict): continue
        d = parse_date(lunches.get(k, {}).get("Date", ""))
        if d and d < today: continue
        for f in ("hosts", "open"):
            if f in v: new.setdefault(k, {"people": []})[f] = v[f]
    # Homepage "Who's at the table" strip: approved members who said yes to sharing, with a photo. Written next to going.json.
    import os
    tpath = os.path.join(os.path.dirname(out), "table.json")
    try: told = json.load(open(tpath))
    except Exception: told = {}
    mem, seen_n, paul = [], set(), None
    for p in profiles.values():
        full = str(p.get("Full name", "")).strip()
        if not full or "test" in full.lower() or full in seen_n: continue
        if full in ("Tariq K",): continue  # Paul 2026-12-31: placeholder photo, left off the strip
        if str(p.get("Share bio OK", "")).upper() != "TRUE" or not str(p.get("Member since", "")).strip() or not photo(p.get("Photo link")): continue
        seen_n.add(full)
        w = full.split()
        e = {"n": " ".join(w[:2]) if w[0] in ("José", "Jose") and len(w) > 2 else w[0], "ph": photo(p.get("Photo link")).replace("=w96-h96-c", "=w120-h120-c")}
        if tok.get(short(full)): e["t"] = tok[short(full)]
        if full == "Paul Davidescu": paul = e
        else: mem.append(e)
    if paul: mem.append(paul)
    tnew = {"_note": "Homepage Who's at the table, built by _sync/build_going.py: approved members with Share bio OK and a photo.", "members": mem}
    changed = False
    if os.environ.get("TABLE") == "1" and tnew.get("members") != told.get("members"):  # opt-in until the hourly job is allowed to commit table.json
        json.dump(tnew, open(tpath, "w"), ensure_ascii=False, indent=1); changed = True
    strip = lambda x: {k: v for k, v in x.items() if k != "_note"}
    if strip(new) != strip(old):
        json.dump(new, open(out, "w"), ensure_ascii=False, indent=1); changed = True
    print("CHANGED" if changed else "UNCHANGED")

if __name__ == "__main__":
    main(*sys.argv[1:5])
