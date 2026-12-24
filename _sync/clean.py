#!/usr/bin/env python3
"""Clean a Claude-artifact-read HTML file for deployment to levelupfest.com.

Two jobs:
 1) UNWRAP claude.ai's skeleton (keep the inner authored document).
 2) SANITIZE browser-extension + artifact-runtime cruft that the in-page editor
    bakes in when it clones the live DOM on publish (Grammarly / Superhuman /
    ChatGPT-sidebar nodes, their data-* attributes, claude runtime styles).

Rule: our authored pages use NO custom (hyphenated) HTML elements, so ANY
<word-word ...> tag is injected and gets removed.

Usage: python3 clean.py <raw-artifact-html> <cleaned-out-html>
Exit code 0 on success; prints a one-line report. Exits non-zero if the result
fails a basic structural sanity check (so callers can abort before deploying).
"""
import re, sys

# Script/style bodies and comments can contain HTML-looking text (the in-page editor
# builds '<!doctype html><html><head>…</body></html>' strings). Structural searches and
# the sanity check must ignore them, or they cut the page short or count phantom tags.
_OPAQUE = re.compile(r'(<script\b[^>]*>)([\s\S]*?)(</script\s*>)|(<style\b[^>]*>)([\s\S]*?)(</style\s*>)|<!--[\s\S]*?-->', re.I)
def mask(html: str) -> str:
    """Same length as html, with script/style bodies and comments blanked out."""
    def blank(m):
        if m.group(1): return m.group(1) + ' ' * len(m.group(2)) + m.group(3)
        if m.group(4): return m.group(4) + ' ' * len(m.group(5)) + m.group(6)
        return ' ' * len(m.group(0))
    return _OPAQUE.sub(blank, html)

# Normalize the artifact-read document WITHOUT ripping out structural tags.
# These pages come in two shapes: (a) a complete <!DOCTYPE html><html>…</html>, and
# (b) a FRAGMENT (title/meta/styles + body markup) that leans on the claude skeleton for its
# <html>/<head>/<body>. In both cases the skeleton (when present) supplies exactly one
# <html>/<head>/<body>, and its reset styles / wrapper elements are stripped later by
# sanitize(). So unwrap does the minimum: drop anything before the first doctype, and
# collapse a DUPLICATED trailing close the skeleton sometimes adds. It must never key off a
# bare '<!DOCTYPE html>' elsewhere (e.g. the editor JS literal) — that was the old bug.
def unwrap(html: str) -> str:
    i = mask(html).lower().find('<!doctype html>')
    if i > 0:
        html = html[i:]
    low = mask(html).lower()
    # Two shapes come back from the artifact read:
    #  (a) skeleton + FRAGMENT  → one <html> total (the skeleton's). Keep the whole thing;
    #      sanitize() strips the skeleton's reset styles. Our head elements sit in <body>,
    #      which browsers tolerate.
    #  (b) skeleton + COMPLETE inner doc → two <html>. Keep ONLY the inner document.
    opens = [m.start() for m in re.finditer(r'<html[\s>]', low)]
    if len(opens) >= 2:
        second = opens[1]
        ds = low.rfind('<!doctype html>', 0, second)   # doctype just before the 2nd <html>
        start = ds if ds != -1 else second
        html = html[start:]
        j = mask(html).lower().find('</html>')          # inner doc's own close (ignoring code)
        if j != -1:
            html = html[:j + len('</html>')]
    # Collapse any doubled trailing close the skeleton may add.
    html = re.sub(r'</html>\s*</body>\s*</html>\s*\Z', '</html>', html, flags=re.I)
    return html.rstrip() + '\n'

CS = re.compile(r'<[a-z][a-z0-9]*-[a-z0-9-]+\b[^>]*/>', re.I)
CI = re.compile(r'<([a-z][a-z0-9]*-[a-z0-9-]+)\b[^>]*>[^<]*?</\1\s*>', re.I)
CA = re.compile(r'</?[a-z][a-z0-9]*-[a-z0-9-]+\b[^>]*>', re.I)

def _sub(pattern, repl, html, flags=0):
    """re.sub, but only for matches that start in real markup (not inside script/style/comments)."""
    rx = re.compile(pattern, flags) if isinstance(pattern, str) else pattern
    m = mask(html)
    out, last = [], 0
    for mt in rx.finditer(html):
        if m[mt.start()] == ' ' and html[mt.start()] != ' ':
            continue  # inside code: leave it alone
        out.append(html[last:mt.start()])
        out.append(mt.expand(repl) if isinstance(repl, str) else repl(mt))
        last = mt.end()
    out.append(html[last:])
    return ''.join(out)

def sanitize(html: str) -> str:
    html = _sub(CS, '', html)
    prev = None
    while prev != html:
        prev = html
        html = _sub(CI, '', html)
    html = _sub(CA, '', html)
    for a in ('data-new-gr-', 'data-gr-', 'data-grammarly-', 'data-gpts?-'):
        html = _sub(r'\s+' + a + r'[a-z0-9-]+(="[^"]*")?', '', html)
    # Remove EVERY claude skeleton reset <style> (they can duplicate across publish cycles,
    # and come in variants: ":root{color-scheme:light}…" or ":root{color-scheme:light;box-sizing:…}…").
    # A <style> tag itself is real markup (mask keeps its opening tag), so this only hits real blocks,
    # never the editor's LU_SKELETON string inside <script>.
    html = _sub(r'<style>:root\{color-scheme:light[;}][\s\S]*?</style>', '', html)
    html = _sub(r'<style>\s*artifact-[\s\S]*?</style>', '', html)
    html = _sub(r'<style>\s*</style>', '', html)
    html = _sub(r'(<body\b[^>]*?)\s+class=""', r'\1', html)
    return html

# Level Up Fest only: make sure every synced page carries the Google Analytics tag (GA4 G-VVGYYT7X8G).
# The tag only loads on levelupfest.com / levelupclub.ca, never inside the claude.ai editor. Added 2026-12-24.
GA_TAG = ("<script data-lu-ga>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
          "if(/(^|\\.)levelupfest\\.com$|(^|\\.)levelupclub\\.ca$/.test(location.hostname)){gtag('js',new Date());gtag('config','G-VVGYYT7X8G');"
          "var s=document.createElement('script');s.async=true;s.src='https://www.googletagmanager.com/gtag/js?id=G-VVGYYT7X8G';"
          "document.head.appendChild(s);}</script>")

def ensure_ga(html: str) -> str:
    if 'G-VVGYYT7X8G' in html or 'levelupfest' not in html.lower():
        return html
    i = mask(html).lower().find('</head>')
    return html if i < 0 else html[:i] + GA_TAG + '\n' + html[i:]

def main():
    src, dst = sys.argv[1], sys.argv[2]
    raw = open(src, encoding='utf-8').read()
    out = ensure_ga(sanitize(unwrap(raw)))
    open(dst, 'w', encoding='utf-8').write(out)
    low = mask(out).lower()
    custom = len(CA.findall(mask(out)))
    # Site-agnostic structural sanity: one well-formed document, no extension cruft,
    # a title, and non-trivial size. (Do NOT hard-code brand strings — this runs on any site.)
    ok = (out.lstrip().lower().startswith('<!doctype html>')
          and low.count('<html') == 1
          and low.count('<body') == 1
          and custom == 0
          and len(out) >= 10000
          and '<title>' in low)
    print('clean:', dst, '| bytes:', len(out), '| <html>:', low.count('<html'),
          '| <body>:', low.count('<body'), '| custom-tags:', custom, '| ok:', ok)
    sys.exit(0 if ok else 2)

if __name__ == '__main__':
    main()
