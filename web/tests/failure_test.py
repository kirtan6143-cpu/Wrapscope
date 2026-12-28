#!/usr/bin/env python3
"""Checks that failures are shown as failures: a broken QEMU, a backend that stops, and no backend."""
import os, signal, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")); res = []
def check(n, ok, x=""): res.append(bool(ok)); print("  [%s] %s %s" % ("PASS" if ok else "FAIL", n, x), flush=True)
def server(port, **env):
    s = subprocess.Popen([sys.executable, "web/backend/server.py"], cwd=ROOT, env=dict(os.environ, WRAPSCOPE_WEB_PORT=str(port), **env), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try: urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2); break
        except Exception: time.sleep(.1)
    return s
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    mode = lambda g: g.inner_text("[role=status]")
    s = server(8771, QEMU="/bin/false"); g = b.new_page(); g.goto("http://127.0.0.1:8771"); g.wait_for_timeout(1500); g.click("text=2D · signal path"); g.fill("#origin", "0x12345678")
    g.click("text=Run on QEMU"); g.wait_for_selector("text=Run failed", timeout=70000); check("broken QEMU: error shown, no verdict", "ERROR" in mode(g) and not g.locator(".vbadge").count(), mode(g)); s.terminate(); s.wait()
    s = server(8772); g = b.new_page(); g.goto("http://127.0.0.1:8772"); g.wait_for_timeout(1500); g.click("text=2D · signal path"); a = mode(g); s.terminate(); s.wait(); g.fill("#origin", "0x12345678"); g.click("text=Run on QEMU"); g.wait_for_timeout(1500)
    check("backend stops mid-demo: LIVE becomes DISCONNECTED, no verdict", "LIVE" in a and "DISCONNECTED" in mode(g) and not g.locator(".vbadge").count(), a + " -> " + mode(g))
    g.click("text=Reset"); g.wait_for_timeout(300); check("recorded case still works, labelled RECORDED", g.locator("section[aria-label='Timing comparison'] .src.RECORDED").count() == 1)
    s = server(8772); g.wait_for_timeout(9000); check("backend returns: LIVE again", "LIVE" in mode(g), mode(g)); s.terminate(); s.wait()
    s = subprocess.Popen([sys.executable, "-m", "http.server", "8773", "--bind", "127.0.0.1"], cwd=os.path.join(ROOT, "web/frontend/dist"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    g = b.new_page(); ext = []; g.on("request", lambda r: ext.append(r.url) if not r.url.startswith(("http://127.0.0.1", "data:", "blob:")) else None); g.goto("http://127.0.0.1:8773"); g.wait_for_timeout(4000)
    check("no backend: REPLAY", "REPLAY" in mode(g)); check("nothing is loaded from the internet", not ext, str(ext[:3])); g.fill("#origin", "0x12345678"); g.click("text=Run on QEMU"); check("new input without backend: explained, no verdict", "No backend" in g.inner_text("#perr") and not g.locator(".vbadge").count()); s.terminate(); s.wait()
    b.close()
left = subprocess.run("ps -eo args | grep '[q]emu-system-arm.*web/build' | wc -l", shell=True, capture_output=True, text=True).stdout.strip(); check("no QEMU left running", left == "0", left)
print("RESULT: %s (%d/%d checks)" % ("PASS" if all(res) else "FAIL", sum(res), len(res))); sys.exit(0 if all(res) else 1)
