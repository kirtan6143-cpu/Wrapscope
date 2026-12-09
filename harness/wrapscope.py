#!/usr/bin/env python3
"""WrapScope launcher: runs a list of test cases on the emulated Cortex-M3 and
judges every result with the independent oracle (harness/oracle.py).

usage:
  python3 harness/wrapscope.py --cases CASES.json [--elf firmware/build/wrapscope.elf]
                               [--tag NAME] [--case-timeout 10]

CASES.json is a JSON list. Each item is either
  {"routine": "up32_ok", "origin": 4294967040, "timeout": 500, "poll_step": 1, "max_ticks": 100000}
  {"routine": "read64_ok", "origin64": 4294967295, "inject": true}
(For negative tests only: {"routine_id": 153, "api": "timeout", ...} sends a raw id.)

Writes NEW files only (never overwrites):
  results/<tag>-<stamp>.jsonl      one line per case, spec section 8
  results/<tag>-<stamp>.meta.json  tool versions, firmware hash, git commit, summary
  results/<tag>-<stamp>.raw.jsonl  raw mailbox readings from GDB
Exit code: 0 = every case produced a verdict (no ERROR_*), 1 otherwise.
"""
import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from harness.oracle import expected_read64, expected_timeout, verdict  # noqa: E402

GDB = os.environ.get("GDB", "gdb-multiarch")
QEMU = os.environ.get("QEMU", "qemu-system-arm")   # P5: point at qemu/build/qemu-system-arm
NM = "arm-none-eabi-nm"
STATUS = {0: "FIRED", 1: "HANG", 2: "BAD_ROUTINE", 3: "READ_OK"}
TIMEOUT_KEYS = ("origin", "timeout", "poll_step", "max_ticks")


def load_routines():
    data = json.load(open(os.path.join(ROOT, "spec", "routines.json")))["routines"]
    return {r["name"]: r for r in data}, {r["id"]: r for r in data}


def symbols(elf, wanted):
    out = subprocess.run([NM, elf], check=True, capture_output=True, text=True).stdout
    table = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3:
            table[parts[2]] = int(parts[0], 16)
    missing = [w for w in wanted if w not in table]
    if missing:
        raise SystemExit("missing symbols in %s: %s" % (elf, ", ".join(missing)))
    return {w: table[w] for w in wanted}, table


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_port(port, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return True
        except OSError:
            time.sleep(0.1)
    return False


def build_requests(cases, by_name, by_id, symtab):
    """Turn user cases into (oracle_case, api, routine_info, mailbox_request)."""
    plans = []
    for c in cases:
        if "routine" in c:
            info = by_name[c["routine"]]
            rid, api, name = info["id"], info["api"], info["name"]
        else:                                    # raw id: negative tests only
            rid, api, name = c["routine_id"], c["api"], "raw_%d" % c["routine_id"]
            info = by_id.get(rid, {"width": c.get("width", 32), "dir": c.get("dir", "up")})
        req = {"routine_id": rid, "origin": 0, "timeout": 0, "poll_step": 0, "max_ticks": 0,
               "origin64_lo": 0, "origin64_hi": 0, "inject": 0, "inject_addr": None}
        if api == "timeout":
            ocase = {"width_bits": info["width"], "direction": info["dir"],
                     **{k: c[k] for k in TIMEOUT_KEYS}}
            req.update({k: c[k] for k in TIMEOUT_KEYS})
        else:
            ocase = {"origin64": c["origin64"], "inject": bool(c["inject"])}
            req.update({"origin64_lo": c["origin64"] & 0xFFFFFFFF,
                        "origin64_hi": c["origin64"] >> 32, "inject": int(bool(c["inject"]))})
            label = name + "_inject"
            if c["inject"]:
                if label not in symtab:
                    raise SystemExit("routine %s has no %s label" % (name, label))
                req["inject_addr"] = symtab[label]
        plans.append((ocase, api, rid, name, req))
    return plans


def judge(api, ocase, raw):
    """Use ONLY the oracle to decide expected result and verdict."""
    status = STATUS.get(raw["status"], "UNKNOWN")
    if not raw.get("ack_ok", False):
        return {"status": "NO_ACK"}, None, "ERROR_NO_ACK"
    if status == "BAD_ROUTINE":
        return {"status": "BAD_ROUTINE"}, None, "ERROR_BAD_ROUTINE"
    if api == "timeout":
        if status not in ("FIRED", "HANG"):
            return {"status": status}, None, "ERROR_BAD_STATUS"
        observed = {"status": status, "fired_after": raw["fired_after"]}
        return observed, expected_timeout(ocase), verdict("timeout", ocase, observed)
    if status != "READ_OK":
        return {"status": status}, None, "ERROR_BAD_STATUS"
    observed = {"value": raw["value"]}
    return observed, expected_read64(ocase), verdict("read64", ocase, observed)


def tool_version(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()[0]
    except Exception as e:                       # noqa: BLE001
        return "unavailable: %s" % e


def unique_path(path):
    """Never overwrite: if the name exists, add -2, -3, ..."""
    base, ext = os.path.splitext(path)
    n, candidate = 2, path
    while os.path.exists(candidate):
        candidate = "%s-%d%s" % (base, n, ext)
        n += 1
    return candidate


def run(cases, elf, tag, case_timeout, ready_timeout=20.0, quiet=False):
    by_name, by_id = load_routines()
    core = ["ws_mb", "ws_ready", "ws_case_done", "ws_time_lo", "ws_time_hi"]
    sym, symtab = symbols(elf, core)
    plans = build_requests(cases, by_name, by_id, symtab)

    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = unique_path(os.path.join(ROOT, "results", "%s-%s.jsonl" % (tag, stamp)))
    stem = base[:-len(".jsonl")]
    raw_path, meta_path, job_path = stem + ".raw.jsonl", stem + ".meta.json", stem + ".job.json"

    port = free_port()
    job = {"port": port, "symbols": sym, "requests": [p[4] for p in plans]}
    json.dump(job, open(job_path, "w"))
    open(raw_path, "w").close()

    qemu = subprocess.Popen([QEMU, "-M", "mps2-an385", "-nographic", "-semihosting",
                             "-kernel", elf, "-gdb", "tcp:127.0.0.1:%d" % port, "-S"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    error = None
    if not wait_port(port):
        error = "QEMU GDB port never opened"
    gdbp = None
    t0 = time.time()
    if not error:
        env = dict(os.environ, WS_JOB=job_path, WS_RAW=raw_path)
        gdbp = subprocess.Popen([GDB, "-q", "-batch", "-nx", elf, "-x",
                                 os.path.join(ROOT, "harness", "gdb_driver.py")],
                                env=env, stdout=open(stem + ".gdb.txt", "w"), stderr=subprocess.STDOUT)
        # Progress watchdog: every case must finish within case_timeout seconds.
        seen, last_progress = 0, time.time()
        while gdbp.poll() is None:
            time.sleep(0.2)
            n = sum(1 for _ in open(raw_path))
            if n != seen:
                seen, last_progress = n, time.time()
            limit = ready_timeout if seen == 0 else case_timeout
            if time.time() - last_progress > limit:
                error = ("firmware did not become ready within %.0f s" % limit if seen == 0
                         else "no answer for case %d within %.0f s" % (seen - 1, limit))
                gdbp.terminate()
                break
    for p in (gdbp, qemu):
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
    elapsed = time.time() - t0

    raws = [json.loads(line) for line in open(raw_path) if line.strip()]
    ready = raws[0] if raws else {}
    if raws and not ready.get("ready"):
        error = error or "mailbox check failed: %s" % ready
    per_case = {r["index"]: r for r in raws[1:] if "index" in r}

    lines, counts = [], {}
    for i, (ocase, api, rid, name, req) in enumerate(plans):
        rec = {"case_id": i, "routine_id": rid, "routine": name, "api": api, "case": ocase}
        if i in per_case and "error" not in per_case[i]:
            obs, exp, v = judge(api, ocase, per_case[i])
            if per_case[i].get("injected") is False and api == "read64" and ocase["inject"]:
                v = "ERROR_NOT_INJECTED"
        else:
            obs, exp, v = {"status": "NO_ANSWER"}, None, "ERROR_NO_ANSWER"
        rec.update({"observed": obs, "expected": exp, "verdict": v})
        lines.append(rec)
        counts[v] = counts.get(v, 0) + 1

    with open(base, "w") as f:
        for rec in lines:
            f.write(json.dumps(rec) + "\n")
    git = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                         capture_output=True, text=True).stdout.strip()
    meta = {"tag": tag, "stamp": stamp, "elf": os.path.relpath(elf, ROOT),
            "elf_sha256": hashlib.sha256(open(elf, "rb").read()).hexdigest(),
            "git_commit": git or "unknown", "cases": len(plans), "seconds": round(elapsed, 2),
            "error": error, "counts": counts,
            "tools": {"qemu": tool_version([QEMU, "--version"]),
                      "gdb": tool_version([GDB, "--version"]),
                      "gcc": tool_version(["arm-none-eabi-gcc", "--version"]),
                      "python": sys.version.split()[0]}}
    json.dump(meta, open(meta_path, "w"), indent=2)
    if not quiet:
        print("cases: %d   time: %.1f s   log: %s" % (len(plans), elapsed, os.path.relpath(base, ROOT)))
        print("verdicts: %s" % json.dumps(counts, sort_keys=True))
        if error:
            print("ERROR: %s" % error)
    return base, lines, meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--elf", default=os.path.join(ROOT, "firmware", "build", "wrapscope.elf"))
    ap.add_argument("--tag", default="run")
    ap.add_argument("--case-timeout", type=float, default=10.0)
    a = ap.parse_args()
    if shutil.which(GDB) is None:
        raise SystemExit("GDB not found: %s (set GDB=arm-none-eabi-gdb on macOS)" % GDB)
    _, lines, meta = run(json.load(open(a.cases)), a.elf, a.tag, a.case_timeout)
    sys.exit(1 if meta["error"] or any(r["verdict"].startswith("ERROR") for r in lines) else 0)


if __name__ == "__main__":
    main()
