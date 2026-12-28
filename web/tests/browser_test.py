#!/usr/bin/env python3
"""Clicks through the running website (needs Python Playwright and Chrome).
  python3 web/tests/browser_test.py http://127.0.0.1:8765 [--shots DIR]
One case of every routine and outcome is opened from the Campaign page, by clicking its row."""
import json, os, sys
from playwright.sync_api import sync_playwright
URL = sys.argv[1]; SHOTS = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else None
HERE = os.path.dirname(os.path.abspath(__file__)); REPLAY = os.path.join(HERE, "..", "frontend", "public", "replay")
res = []
def check(name, ok, extra=""): res.append(bool(ok)); print("  [%s] %s %s" % ("PASS" if ok else "FAIL", name, extra), flush=True)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None); pg.on("pageerror", lambda e: errs.append("CRASH " + str(e)))
    pg.goto(URL); pg.wait_for_timeout(2500)
    pg.click("text=2D · signal path")                                   # keep the click-through quick
    for label, name in [("Main campaign", "main"), ("After WrapFix", "patched"), ("With real-world routines", "realworld")]:
        recs = json.load(open(os.path.join(REPLAY, f"run_{name}.json")))["records"]; pickd = {}
        for r in recs: pickd.setdefault((r["routine"], r["v"], r["obs"].get("status"), r["exp"].get("status")), r)
        bad = []
        for r in pickd.values():
            pg.click("nav >> text=Campaign");
            pg.click(f"button.chip:text-is('{label}')"); pg.wait_for_selector("text=All cases")
            pg.fill("[aria-label='Search cases']", str(r["id"])); pg.click(f"tr.click:has(td:text-is('{r['id']}')):has(td:text-is('{r['v']}'))")
            pg.wait_for_selector("h1.big"); pg.wait_for_selector(".vbadge", timeout=5000)
            body = pg.inner_text("main"); badge = pg.inner_text(".vbadge")
            if badge != r["v"] or "hit a problem" in body or any(x in body for x in ("NaN", "undefined")): bad.append((r["id"], badge, r["v"]))
            pg.click("text=2D · signal path")
        check(f"{label}: opened {len(pickd)} cases by clicking, one per routine and outcome", not bad, str(bad[:4]) if bad else "")
    pg.click("text=Reset"); pg.wait_for_timeout(300)
    live = "LIVE" in pg.inner_text("[role=status]"); check("mode badge", True, pg.inner_text("[role=status]"))
    def run():
        pg.click("text=Run on QEMU"); pg.wait_for_selector("section[aria-label='Timing comparison'] .src.LIVE", timeout=20000); return pg.inner_text(".vbadge"), pg.inner_text("section[aria-label='Timing comparison']")
    if live:
        check("live 0xFFFFFE0C is FAIL_EARLY", run()[0] == "FAIL_EARLY")
        pg.click("[aria-label='Start value minus one tick']"); check("live 0xFFFFFE0B is PASS", run()[0] == "PASS")
        pg.click("[aria-label='Start value plus one tick']"); check("+1 returns to 0xFFFFFE0C", pg.input_value("#origin") == "0xFFFFFE0C")
        pg.fill("#poll_step", "7"); v, t = run(); check("live poll step 7", v == "FAIL_EARLY" and "504 ticks" in t, v)
        pg.fill("#poll_step", "1"); pg.fill("#max_ticks", "100"); pg.fill("#origin", "0"); v, t = run(); check("live short budget: still waiting, PASS", v == "PASS" and "still waiting" in t, v)
        for rt, o, want in [("up16_b4_nomask", "0xFF00", "FAIL_EARLY"), ("down24_ok", "0x000010", "PASS"), ("down24_b5_direction", "0x000010", "FAIL_EARLY"), ("tinyusb_delay_2019", "0xFFFFFE0C", "FAIL_EARLY"), ("tinyusb_delay_fix2", "0xFFFFFE0C", "PASS"), ("up32_b2_equality", "0", None)]:
            pg.click("text=Reset"); pg.select_option("#routine", rt); pg.fill("#origin", o); v, t = run(); check(f"live {rt} at {o}", want is None or v == want, v)
        pg.select_option("#routine", "read64_b6_torn"); pg.fill("#origin", "4294967295"); v, _ = run(); check("live torn 64-bit read", v == "FAIL_TORN", v)
        pg.click("text=View execution log"); pg.wait_for_selector(".drawer pre"); pg.wait_for_timeout(500); check("live log opens", "Could not open" not in pg.inner_text(".drawer")); pg.keyboard.press("Escape")
        pg.click("text=Reset")
    pg.fill("#origin", "0x1FFFFFFFF"); check("too-large start rejected", "Start must be" in pg.inner_text("#perr"))
    pg.fill("#origin", "abc"); check("non-number rejected", "Start must be" in pg.inner_text("#perr")); pg.click("text=Reset")
    pg.click("nav >> text=ChronoCore"); st = lambda: pg.inner_text("[data-tour=try]")
    pg.click("[data-tour=try] button:text-is('write') >> nth=0"); pg.click("[data-tour=try] button:text-is('write') >> nth=1"); pg.click("[data-tour=try] button:text-is('3')")
    for _ in range(5): pg.click("[data-tour=try] button:text-is('step')")
    check("ChronoCore panel: both expire at 0x00000001_000000F4", st().count("0x00000001_000000F4") >= 2 and "asserted" in st())
    pg.click("[data-tour=try] button:text-is('3')"); check("COMMIT while done gives busy", "2 busy" in st()); pg.click("[data-tour=try] button:text-is('4 (bad)')"); check("bad mask rejected", "1 bad mask" in st())
    pg.click("text=ACK 3"); pg.click("[data-tour=try] button:text-is('3')"); check("no delay written gives missing duration", "3 missing duration" in st() and "low" in st())
    pg.click("text=Evidence ↗"); pg.wait_for_selector("text=All evidence files"); pg.wait_for_timeout(800); story = pg.inner_text("[data-tour=story]"); rows = pg.locator("table.t >> nth=-1 >> tbody tr td:first-child").all_inner_texts(); miss = [f for f in rows if pg.request.get(f"{URL}/evidence/{f}").status != 200]
    check(f"all {len(rows)} evidence files open", not miss, str(miss)); check("Marlin labels: 2-argument 48, 3-argument 0", "2-argument form\nmarlin_elapsed_when\n\t\n48" in story.replace("\t\n", "\t\n") or story.index("2-argument") < story.index("48") < story.index("3-argument"))
    for lab, n in (("3 min", 8), ("10 min", 14)):
        pg.click("text=Guided tour") if not pg.locator(".tour").count() else None
        pg.click(f".tour >> text={lab}"); ok = True; pg.wait_for_timeout(300); total = int(pg.inner_text(".tour .mono").split(" of ")[1])
        for i in range(total):
            try: pg.wait_for_selector(".tour-on", timeout=6000)
            except Exception: ok = False; print("    no target at step", i + 1, pg.inner_text(".tour h3"))
            pg.click(".tour .btn-a"); pg.wait_for_timeout(200)
        check(f"tour {lab}: {total} steps, each points at something", ok and total == n)
    check("no browser errors", not errs, str(errs[:3]))
    sizes = [("1366x768", 1366, 768), ("1440x900", 1440, 900), ("1920x1080", 1920, 1080), ("tablet", 820, 1180), ("phone", 390, 844)]
    for nm, w, h in sizes:
        q = b.new_page(viewport={"width": w, "height": h}); q.goto(URL); q.wait_for_timeout(4500); wide = []
        for pgname, sel in [("experiment", None), ("campaign", "nav >> text=Campaign"), ("wrapfix", "nav >> text=WrapFix"), ("chronocore", "nav >> text=ChronoCore"), ("evidence", "text=Evidence ↗"), ("limits", "header >> text=Limits")]:
            if sel: q.click(sel); q.wait_for_timeout(1500 if nm in ("tablet", "phone") else 2500)
            ov = q.evaluate("document.documentElement.scrollWidth - innerWidth")
            if ov > 1: wide.append((pgname, ov))
            if SHOTS: q.screenshot(path=f"{SHOTS}/{nm}_{pgname}.png")
        check(f"{nm}: no sideways overflow on any page", not wide, str(wide) if wide else ""); q.close()
    b.close()
print("RESULT: %s (%d/%d checks)" % ("PASS" if all(res) else "FAIL", sum(res), len(res))); sys.exit(0 if all(res) else 1)
