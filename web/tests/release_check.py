"""Run from anywhere with Python Playwright. CHROME may point to a local Chromium binary."""
import json, os, threading, functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
root = Path(__file__).resolve().parents[1] / "frontend" / "dist"
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args): pass
server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d/" % server.server_port
def records(key):
    return json.loads((root / "replay" / ("run_" + key + ".json")).read_text())["records"]
a, b = records("main"), records("patched")
case = next(x["id"] for x,y in zip(a,b) if x["v"]=="FAIL_EARLY" and y["v"]=="PASS" and x["routine"]=="up32_b1_deadline")
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROME"), args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
    t = browser.new_page(viewport={"width":1440,"height":900})
    errors=[]
    t.on("pageerror", lambda e: errors.append(str(e)))
    t.set_default_timeout(9000)
    t.goto(url)
    badge=t.locator(".vbadge")
    expect(badge).to_have_text("FAIL_EARLY")
    assert "B7 in the paper" not in t.locator("#routine").inner_text()
    print("Default replay and routine labels OK")
    for selector in ["Experiment","WrapFix","ChronoCore"]:
        if selector!="Experiment": t.locator("nav").get_by_text(selector,exact=True).click()
        t.wait_for_timeout(1200)
        print(selector,"canvases",t.locator("canvas").count())
        if os.getenv("SHOTS"): t.screenshot(path=os.path.join(os.environ["SHOTS"],selector+".png"))
    t.locator("nav").get_by_text("Experiment").click()
    t.get_by_text("2D · signal path", exact=True).click()
    t.locator('[aria-label="Start value minus one tick"]').click()
    expect(badge).to_have_text("PASS")
    t.select_option("#routine","read64_b6_torn")
    expect(t.locator("main")).to_contain_text("high then low")
    t.select_option("#routine","down24_ok")
    expect(t.locator("main")).to_contain_text("start − now")
    t.select_option("#routine","up32_ok")
    expect(t.locator("main")).to_contain_text("now − start")
    print("One-tick transition, B6, up/down subtraction OK")
    for label,kind,verdict in [("After WrapFix","patched","PASS"),("Main campaign","unpatched","FAIL_EARLY")]:
        t.click("nav >> text=Campaign")
        t.get_by_text(label,exact=True).first.click()
        t.wait_for_selector("text=All cases")
        t.fill("[aria-label='Search cases']",str(case))
        t.click(f"tr.click:has(td:text-is('{case}')):has(td:text-is('{verdict}'))")
        expect(badge).to_have_text(verdict)
        expect(t.locator('[aria-label="Timing comparison"]')).to_contain_text("p4-"+kind+"-")
        print(label,case,verdict,"OK")
    # Inject a controlled network failure only inside this test browser.
    t.route("**/api/health",lambda route:route.fulfill(json={"backend":True,"ready":True}))
    t.route("**/api/run",lambda route:route.fulfill(status=503,json={"ok":False,"error":"intentional test failure"}))
    t.reload()
    expect(badge).to_have_text("FAIL_EARLY")
    expect(t.locator("header [role=status]")).to_contain_text("LIVE")
    t.click(".run")
    expect(t.locator("#perr")).to_contain_text("intentional test failure")
    expect(badge).to_have_count(0)
    t.locator('button:text-is("Reset")').first.click()
    expect(badge).to_have_text("FAIL_EARLY")
    print("Simulated failure clears old verdict and reset restores replay")
    assert not errors, errors
    browser.close()
server.shutdown()
