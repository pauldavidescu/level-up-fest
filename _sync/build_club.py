#!/usr/bin/env python3
"""Build the public levelupfest.com/club page from the full Level Up Clubhouse prototype.

Keeps only what members use: the main page, Lunch RSVP, My profile and Edit profile.
Removes every other prototype page, its example data, Paul's pre-filled profile text,
the Advisor/Building/Admin role buttons and the ?prototype switch.

Usage: python3 build_public.py <full prototype .html> <output .html>
Fails loudly if the page's code has changed shape, rather than publishing something wrong.
"""
import re
import sys

KEEP_VIEWS = {"welcome", "splash", "lunch", "experiences", "profile", "profile-edit", "survey", "seating", "member", "event", "kudos", "why", "goals"}  # seating: admin only, guarded below
DROP_CONSTS = ["EVENTS", "TODAY", "daysTo", "LEVELS", "EARN", "LOG", "IRL", "MET", "lvlIdx", "LV",
               "MONTHS", "ROUTINES", "didRoutine", "streakMonths", "BADGES", "TABLES", "TEAM",
               "ADVISORS", "MATCHES", "PERKS", "SQUADS", "PEOPLE", "CRAVE", "CARDS", "adv", "NAV"]
DROP_FUNCS = ["profNums"]

# A top-level statement starts at column 0 with one of these.
STMT = re.compile(r'^(const |let |var |function |async function |V\.|V\[|document\.|window\.|if\(|try\{|'
                  r'liveLoad\(|render\(|ME\.|LIVE\.|/\*)')


def fail(msg):
    sys.exit("build_public: " + msg)


def main(src, out):
    s = open(src, encoding="utf-8").read()
    # The admin artifact carries real member data (window.SEAT_REAL). Never let it reach the public page.
    s, n_real = re.subn(r'<script>window\.SEAT_REAL=.*?;</script>\n?', '', s, flags=re.S)
    # Private notes panel (admin-only, reads Paul's CRM Sheet): never ship it, or the CRM Sheet ID, to the public site.
    s = re.sub(r'/\* Private notes \(Paul, 2026-12-31\).*?if\(t\) pnLoad\(\); \}\);\n', '', s, flags=re.S)
    s = s.replace('${pnPanel(o.name,o.p.email)}', '')
    if "SEAT_REAL=" in s:
        fail("admin member data (SEAT_REAL=) is still in the page; refusing to build")
    start = s.index("const HERO = ")
    end = s.index("</script>", start)
    lines = s[start:end].split("\n")

    starts = [i for i, l in enumerate(lines) if STMT.match(l)]
    blocks = []
    for n, i in enumerate(starts):
        j = starts[n + 1] if n + 1 < len(starts) else len(lines)
        blocks.append((i, j))

    def name_of(line):
        m = re.match(r'^V(?:\.([\w-]+)|\["([\w-]+)"\])\s*=', line)
        if m:
            return ("view", m.group(1) or m.group(2))
        m = re.match(r'^const (\w+)', line)
        if m:
            return ("const", m.group(1))
        m = re.match(r'^function (\w+)', line)
        if m:
            return ("func", m.group(1))
        return (None, None)

    drop = set()
    seen_views = set()
    for i, j in blocks:
        kind, name = name_of(lines[i])
        if kind == "view":
            seen_views.add(name)
            if name not in KEEP_VIEWS:
                drop.update(range(i, j))
        elif kind == "const" and name in DROP_CONSTS:
            drop.update(range(i, j))
        elif kind == "func" and name in DROP_FUNCS:
            drop.update(range(i, j))
    if not KEEP_VIEWS <= seen_views:
        fail("could not find all kept views: %s" % (KEEP_VIEWS - seen_views))
    # comment lines directly above a dropped block go too
    body = "\n".join(l for k, l in enumerate(lines) if k not in drop)

    def rep(old, new, count=1):
        nonlocal body
        if body.count(old) != count:
            fail("expected %d of: %s" % (count, old[:70]))
        body = body.replace(old, new)

    # Paul's pre-filled profile text: blank it (his real profile lives in the Sheet).
    body = re.sub(r'const PROFILE_DEFAULT = \{.*?\n\};',
                  'const PROFILE_DEFAULT = {full:"",squad:"",levelup:"",acts:[],dbaRole:"",dba:{name:"",url:""},'
                  'slash:[],excited:"",remember:"",innate:""};', body, count=1, flags=re.S)
    if '"Paul Davidescu"' in body.split("V.lunch")[0]:
        fail("profile default still holds Paul's text")
    # Always live; no ?prototype switch.
    body = re.sub(r'LIVE\.on = [^\n]*\n', 'LIVE.on = /^https?:$/.test(location.protocol);\n', body, count=1)
    # Only the member pages exist.
    rep('const HOME = {', 'const NAV = {guest:[],member:[],advisor:[],building:[],admin:[],lunch:[],exp:[]};\nconst HOME = {')
    rep('  if(LIVE.on&&!LIVE.admin&&!["welcome","splash","lunch","experiences","profile","profile-edit","survey","member","event","kudos","why","goals"].includes(v)) v = "lunch";',
        '  if(!V[v]||(v==="seating"&&!LIVE.admin)) v = "lunch";')
    rep('let v = (location.hash||"").slice(1); if(!V[v]) v = LIVE.on ? "lunch" : (signedIn ? "home" : "welcome");',
        'let v = (location.hash||"").slice(1); if(!V[v]) v = "lunch";')
    rep('document.body.classList.toggle("guest",role==="guest"||role==="lunch"||role==="exp"||(LIVE.on&&!LIVE.admin));',
        'document.body.classList.add("guest");')
    # Profile: keep the member card and About me; drop the example Road to Fest, meetup log and Life Team.
    body = re.sub(r'(\n  </section>)\n\n  <section class="panel stack">\n      <div class="spread"><h2>Road to Level Up Fest.*?\n  </section>((?:\n  \$\{[A-Za-z]+\(\)\})*)`;\n\};',
                  r'\1\2`;\n};', body, count=1, flags=re.S)
    rep('  const {fullChecks,ready,tables} = profNums();\n', '')
    for gone in ["Road to Level Up Fest", "Every time you showed up", "Your Life Team might already exist",
                 "Pool statement", "Data charter", "$200", "Splash draft"]:
        if gone in body:
            fail("still contains: " + gone)

    s = s[:start] + body + s[end:]

    # Header: just Main page and Lunch RSVP; no prototype badge, no Admin link.
    s, n = re.subn(r'\n  <span class="proto">Prototype · example data</span>', '', s)
    s, n2 = re.subn(r'\n    <button id="role-(member|advisor|building|admin)"[^\n]*', '', s)
    if n != 1 or n2 != 4:
        fail("header markup changed")
    s = s.replace("body.live:not(.admin) .roles,body.live:not(.admin) .adminlink{display:none}",
                  "body.live:not(.admin) .adminlink{display:none}")
    s, n3 = re.subn(r'<p class="small muted adminlink"[^\n]*</p>', '<p class="small muted adminlink" style="text-align:center"><a href="#seating">Admin: lunch seating</a></p>', s)
    if n3 != 1:
        fail("admin link markup changed")
    if "SEAT_REAL=" in s or '"bookingId"' in s:
        fail("admin member data would reach the public page; refusing to build")
    open(out, "w", encoding="utf-8").write(s)
    print("built %s (%d KB)" % (out, len(s.encode()) // 1024))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
