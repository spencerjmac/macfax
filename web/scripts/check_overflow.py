#!/usr/bin/env python3
"""Sideways-scroll check. Rerun before any web deploy and after it on prod.

    web/scripts/check_overflow.py [BASE_URL] [--chrome PATH] [--extra /path ...]

Pages = the home page plus every link in the site menu (read from the rendered
mobile menu at 375px, so it follows Navigation.tsx and hidden routes). Each page
is loaded at 375 and 768 px wide. FAIL if documentElement.scrollWidth >
clientWidth (page scrolls sideways), if body.scrollWidth > clientWidth, or if the
page does not load (HTTP >= 400). Exit 0 = all pass, 1 = failures, 2 = could not run.

Needs the playwright python package (backend/.venv has it) and a Chrome:
--chrome PATH, or $CHROME, or /usr/bin/google-chrome, or playwright's own browser.
BASE_URL default http://127.0.0.1:3000 (next dev/start); use https://macfax.org for prod.
Local runs need the API up too (next proxies /api), or data sections render empty.
"""
import argparse
import os
import sys
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

WIDTHS = (375, 768)
UA = "Mozilla/5.0 (X11; Linux x86_64) macfax-overflow-check"

MEASURE = """() => {
  const de = document.documentElement;
  const cw = de.clientWidth;
  const off = [];
  document.querySelectorAll('body *').forEach(e => {
    const r = e.getBoundingClientRect();
    if (r.width > 0 && r.right > cw + 1) {
      off.push(e.tagName.toLowerCase() + '.' + String(e.className || '').split(/\\s+/).slice(0, 3).join('.')
        + ' right=' + Math.round(r.right) + ' "' + (e.textContent || '').trim().slice(0, 24) + '"');
    }
  });
  return {sw: de.scrollWidth, cw, bsw: document.body.scrollWidth, off: off.slice(0, 6)};
}"""


def menu_links(browser, base):
    ctx = browser.new_context(viewport={"width": 375, "height": 900}, user_agent=UA)
    pg = ctx.new_page()
    pg.goto(base + "/", wait_until="networkidle")
    pg.click('button[aria-label="Open menu"]')
    pg.wait_for_selector("#mobile-menu a[href]")
    hrefs = pg.eval_on_selector_all("#mobile-menu a[href]", "els => els.map(e => e.getAttribute('href'))")
    ctx.close()
    paths = ["/"]
    for h in hrefs:
        if h.startswith("/") and not h.startswith("//") and h not in paths:
            paths.append(h)
    return paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base", nargs="?", default="http://127.0.0.1:3000")
    ap.add_argument("--chrome", default=os.environ.get("CHROME"))
    ap.add_argument("--extra", nargs="*", default=[], help="more paths to check")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    if not urlparse(base).scheme:
        print("BASE_URL needs http:// or https://")
        return 2
    chrome = a.chrome or ("/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None)

    fails = 0
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(executable_path=chrome) if chrome else p.chromium.launch()
            paths = menu_links(browser, base) + [x for x in a.extra]
        except Exception as e:  # cannot load site / menu: not a pass
            print(f"ERROR: could not read the site menu from {base}: {str(e).splitlines()[0]}")
            return 2
        if len(paths) < 5:
            print(f"ERROR: only {len(paths)} pages found in the menu; expected more")
            return 2
        print(f"{base}: {len(paths)} pages x {WIDTHS} px")
        for w in WIDTHS:
            ctx = browser.new_context(viewport={"width": w, "height": 900}, user_agent=UA)
            for path in paths:
                pg = ctx.new_page()
                try:
                    resp = pg.goto(base + path, wait_until="networkidle", timeout=60000)
                    pg.wait_for_timeout(400)
                    status = resp.status if resp else 0
                    m = pg.evaluate(MEASURE)
                except Exception as e:
                    print(f"FAIL {w:>4} {path}: {str(e).splitlines()[0]}")
                    fails += 1
                    pg.close()
                    continue
                bad = status >= 400 or m["sw"] > m["cw"] or m["bsw"] > m["cw"]
                if bad:
                    fails += 1
                    print(f"FAIL {w:>4} {path}: HTTP {status} scrollWidth {m['sw']} body {m['bsw']} > clientWidth {m['cw']}")
                    for o in m["off"]:
                        print("       wide:", o)
                else:
                    print(f"ok   {w:>4} {path}  scrollWidth {m['sw']} <= {m['cw']}")
                pg.close()
            ctx.close()
        browser.close()
    print("FAIL: %d page/width combos" % fails if fails else "PASS: no page scrolls sideways")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
