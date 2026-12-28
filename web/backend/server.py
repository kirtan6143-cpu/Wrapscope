#!/usr/bin/env python3
"""WrapScope website backend: a small localhost adapter to the existing launcher.

  python3 web/backend/server.py            # http://127.0.0.1:8765

It serves the built website (web/frontend/dist) and two API calls:

  GET  /api/health   which tools are present, ELF identity, whether a run is in progress
  POST /api/run      run one case (plus, if asked, the correct routine on the same
                     input) through the team's launcher on QEMU, and return the
                     fresh records written to results/web-live-*.jsonl

Safety: binds to 127.0.0.1 only; accepts only routines in the built table
and integer fields inside the oracle's own limits; builds the launcher command as a
fixed argument list (no shell); one run at a time; every run has a time limit; it
never deletes anything. Uses only the Python standard library.
"""
import hashlib, json, os, re, shutil, subprocess, sys, threading, time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIST = os.path.join(ROOT, "web", "frontend", "dist")
ELF = os.path.join(ROOT, "web", "build", "wrapscope.elf")      # made by web/scripts/build_firmware.sh
TABLE = os.path.join(ROOT, "web", "build", "routines.json")
LAUNCHER = os.path.join(ROOT, "web", "backend", "launch.py")    # harness/wrapscope.py with that table
RESULTS = os.path.join(ROOT, "results")
CASES_DIR = os.path.join(ROOT, "web", "runs")
HOST, PORT = "127.0.0.1", int(os.environ.get("WRAPSCOPE_WEB_PORT", "8765"))
MAX_POLLS = 5_000_000          # bound on firmware loop iterations for one case
RUN_TIMEOUT = 60               # seconds for the whole launcher call

if not (os.path.exists(ELF) and os.path.exists(TABLE)):
    sys.exit("The website's firmware is not built yet. Run: web/scripts/build_firmware.sh")
ROUTINES = {r["name"]: r for r in json.load(open(TABLE))["routines"]}
CORRECT = {(r["api"], r["width"], r["dir"]): n for n, r in ROUTINES.items()
           if r["correct"] and "twin" not in r and n.endswith("_ok")}
LOCK = threading.Lock()
LIVE_FILE = re.compile(r"^web-live-\d{8}-\d{6}(-\d+)?\.(jsonl|gdb\.txt|meta\.json|summary\.md)$")


def tool_version(cmd):
    exe = shutil.which(cmd)
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10).stdout
        return out.splitlines()[0] if out else exe
    except Exception:
        return exe


def elf_identity():
    if not os.path.exists(ELF):
        return None
    return {"path": "web/build/wrapscope.elf",
            "sha256": hashlib.sha256(open(ELF, "rb").read()).hexdigest(),
            "size": os.path.getsize(ELF)}


def as_int(v, name):
    if isinstance(v, bool):
        raise ValueError(f"{name} must be an integer")
    if isinstance(v, str) and re.fullmatch(r"\s*(0x[0-9a-fA-F]+|\d+)\s*", v):
        return int(v.strip(), 0)
    if isinstance(v, int):
        return v
    raise ValueError(f"{name} must be an integer")


def validate_case(body, routine):
    r = ROUTINES.get(routine)
    if r is None:
        raise ValueError("unknown routine")
    if r["api"] == "read64":
        o = as_int(body.get("origin64"), "origin64")
        if not 0 <= o < 1 << 64:
            raise ValueError("origin64 must satisfy 0 <= origin64 < 2^64")
        inj = body.get("inject")
        if not isinstance(inj, bool):
            raise ValueError("inject must be true or false")
        return {"routine": routine, "origin64": o, "inject": inj}
    P = 1 << r["width"]
    o = as_int(body.get("origin"), "origin")
    t = as_int(body.get("timeout"), "timeout")
    s = as_int(body.get("poll_step"), "poll_step")
    m = as_int(body.get("max_ticks"), "max_ticks")
    if not 0 <= o < P:
        raise ValueError(f"origin must satisfy 0 <= origin < 2^{r['width']}")
    if not 0 <= t < P:
        raise ValueError(f"timeout must satisfy 0 <= timeout < 2^{r['width']}")
    if not 1 <= s < P:
        raise ValueError(f"poll_step must satisfy 1 <= poll_step < 2^{r['width']}")
    if not 0 <= m < 1 << 31:
        raise ValueError("max_ticks must satisfy 0 <= max_ticks < 2^31")
    if m // s > MAX_POLLS:
        raise ValueError(f"max_ticks / poll_step is limited to {MAX_POLLS:,} polls in the web demo")
    return {"routine": routine, "origin": o, "timeout": t, "poll_step": s, "max_ticks": m}


def run_cases(cases):
    os.makedirs(CASES_DIR, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    cpath = os.path.join(CASES_DIR, f"cases-{stamp}-{os.getpid()}-{threading.get_ident()}.json")
    json.dump(cases, open(cpath, "w"))
    before = set(os.listdir(RESULTS)) if os.path.isdir(RESULTS) else set()
    t0 = time.time()
    p = subprocess.run([sys.executable, LAUNCHER, "--cases", cpath, "--elf", ELF,
                        "--tag", "web-live", "--case-timeout", "20"],
                       cwd=ROOT, capture_output=True, text=True, timeout=RUN_TIMEOUT)
    wall = time.time() - t0
    new = sorted(f for f in set(os.listdir(RESULTS)) - before if f.startswith("web-live-") and f.endswith(".jsonl")
                 and ".raw." not in f)
    if p.returncode != 0 or not new:
        return {"ok": False, "error": "launcher failed", "stdout": p.stdout[-2000:], "stderr": p.stderr[-2000:]}
    stem = new[-1][:-6]
    recs = [json.loads(l) for l in open(os.path.join(RESULTS, new[-1])) if l.strip()]
    meta_p = os.path.join(RESULTS, stem + ".meta.json")
    meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {}
    gdb_p = os.path.join(RESULTS, stem + ".gdb.txt")
    gdb_tail = open(gdb_p).read().splitlines()[-30:] if os.path.exists(gdb_p) else []
    for r in recs:                                    # keep 64-bit values exact in JSON for the browser
        c = r["case"]
        for k in ("origin", "origin64"):
            if k in c:
                c[k] = str(c[k])
        for side in ("observed", "expected"):
            for k, v in list(r[side].items()):
                if isinstance(v, int) and v > 2**53:
                    r[side][k] = str(v)
                elif isinstance(v, list):
                    r[side][k] = [str(x) for x in v]
    return {"ok": True, "records": recs, "files": [f for f in os.listdir(RESULTS) if f.startswith(stem)],
            "stem": stem, "launcher_stdout": p.stdout.strip().splitlines()[-3:],
            "meta": {k: meta.get(k) for k in ("stamp", "seconds", "elf_sha256", "git_commit", "tools", "error")},
            "wall_seconds": round(wall, 2), "gdb_tail": gdb_tail}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=DIST, **k)

    def log_message(self, fmt, *args):
        sys.stderr.write("[web] " + fmt % args + "\n")

    def send_json(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        origin = self.headers.get("Origin", "")
        if re.fullmatch(r"http://(127\.0\.0\.1|localhost):5173", origin):   # vite dev server only
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        origin = self.headers.get("Origin", "")
        if re.fullmatch(r"http://(127\.0\.0\.1|localhost):5173", origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/health":
            q = tool_version(os.environ.get("QEMU", "qemu-system-arm"))
            g = tool_version(os.environ.get("GDB", "gdb-multiarch"))
            e = elf_identity()
            return self.send_json(200, {"backend": True, "qemu": q, "gdb": g, "elf": e,
                                        "ready": bool(q and g and e), "busy": LOCK.locked()})
        m = re.fullmatch(r"/api/live-log/([\w.\-]+)", self.path)
        if m:
            name = m.group(1)
            if not LIVE_FILE.match(name) or not os.path.exists(os.path.join(RESULTS, name)):
                return self.send_json(404, {"error": "not a live log of this backend"})
            data = open(os.path.join(RESULTS, name), "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if not os.path.isdir(DIST):
            return self.send_json(500, {"error": "website not built: run npm run build in web/frontend"})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/run":
            return self.send_json(404, {"error": "unknown endpoint"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n > 10_000:
                raise ValueError("request too large")
            body = json.loads(self.rfile.read(n) or b"{}")
            routine = body.get("routine")
            cases = [validate_case(body, routine)]
            if body.get("compare"):
                r = ROUTINES[routine]
                ok = CORRECT.get((r["api"], r["width"], r["dir"]))
                if ok and ok != routine:
                    cases.append(dict(cases[0], routine=ok))
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            return self.send_json(400, {"ok": False, "error": str(e)})
        if not LOCK.acquire(blocking=False):
            return self.send_json(409, {"ok": False, "error": "another run is in progress"})
        try:
            if not elf_identity():
                return self.send_json(503, {"ok": False, "error": "web/build/wrapscope.elf missing: run web/scripts/build_firmware.sh"})
            out = run_cases(cases)
            return self.send_json(200 if out["ok"] else 502, out)
        except subprocess.TimeoutExpired:
            return self.send_json(504, {"ok": False, "error": f"run exceeded {RUN_TIMEOUT} s"})
        finally:
            LOCK.release()


if __name__ == "__main__":
    print(f"WrapScope web: http://{HOST}:{PORT}  (serving {os.path.relpath(DIST, ROOT)}, Ctrl+C to stop)")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
