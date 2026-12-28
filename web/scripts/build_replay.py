#!/usr/bin/env python3
"""Build the website's replay data from WrapScope's recorded evidence.

Reads only existing result files. Writes JSON into web/frontend/public/replay
and copies the original evidence files into web/frontend/public/evidence so
the Evidence drawer can open them. Nothing is computed here that is not in a
source file, except counts and groupings, which are recalculated from records.

Usage: python3 web/scripts/build_replay.py [--paper-evidence DIR]
"""
import argparse, glob, json, os, re, shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RES = os.path.join(ROOT, "results")
OUT = os.path.join(ROOT, "web", "frontend", "public", "replay")
EVD = os.path.join(ROOT, "web", "frontend", "public", "evidence")


def jl(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def latest(pattern):
    files = sorted(f for f in glob.glob(os.path.join(RES, pattern)) if ".raw." not in f)
    return files[-1] if files else None


def copy_evidence(path):
    if not path or not os.path.exists(path):
        return None
    os.makedirs(EVD, exist_ok=True)
    name = os.path.basename(path)
    shutil.copyfile(path, os.path.join(EVD, name))
    return name


def compact(rec):
    c, o, e = rec["case"], rec["observed"], rec["expected"]
    if rec["api"] == "read64":
        inp = {"origin64": str(c["origin64"]), "inject": c["inject"]}
    else:
        inp = {k: (str(v) if k == "origin" else v) for k, v in c.items()}
    return {"id": rec["case_id"], "rid": rec["routine_id"], "routine": rec["routine"],
            "api": rec["api"], "in": inp,
            "obs": {k: (str(v) if isinstance(v, int) and v > 2**53 else v) for k, v in o.items()},
            "exp": {k: (str(v) if isinstance(v, int) and v > 2**53 else v) for k, v in e.items()},
            "v": rec["verdict"]}


def run_block(stem, label, note):
    jsonl = stem + ".jsonl"
    meta_p = stem + ".meta.json"
    recs = jl(jsonl)
    meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {}
    counts = {}
    for r in recs:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    files = [copy_evidence(p) for p in (jsonl, meta_p, stem + ".summary.md", stem + ".gdb.txt")]
    return {"label": label, "note": note, "file": os.path.basename(jsonl),
            "files": [f for f in files if f],
            "cases": len(recs), "counts_recalculated": counts,
            "meta": {k: meta.get(k) for k in ("tag", "stamp", "elf_sha256", "git_commit", "cases", "seconds", "tools", "counts")},
            "records": [compact(r) for r in recs]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper-evidence", default=None,
                    help="unzipped WrapScope_paper_evidence_v2 folder (checkers, scripts, static)")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    routines = json.load(open(os.path.join(ROOT, "web", "build", "routines.json")))["routines"]
    json.dump(routines, open(os.path.join(OUT, "routines.json"), "w"))

    runs = {}
    s = latest("evidence-p4-unpatched-*.jsonl")
    runs["main"] = run_block(s[:-6], "Main campaign (P4 unpatched build)",
                             "Original firmware, all 14 routines.")
    s = latest("evidence-p4-patched-*.jsonl")
    runs["patched"] = run_block(s[:-6], "Same campaign on the WrapFix-patched build",
                                "Identical cases; only up32_b1_deadline was rewritten.")
    s = latest("realworld-*.jsonl")
    if s:
        runs["realworld"] = run_block(s[:-6], "Real-world routines (ported verbatim)",
                                      "TinyUSB, Arduino Renesas core and Marlin functions, plus the original 14.")
    s = latest("webcheck-*.jsonl")
    if s:
        runs["onetick"] = run_block(s[:-6], "One-tick boundary check",
                                    "B1 at 0xFFFFFE0B and 0xFFFFFE0C, and up32_ok at 0xFFFFFE0C, run on QEMU.")
    old = latest("evidence-campaign-*.meta.json")
    older = json.load(open(old)) if old else None
    copy_evidence(old)
    for k, r in runs.items():
        json.dump(r, open(os.path.join(OUT, "run_%s.json" % k), "w"))
    index = {k: {x: v for x, v in r.items() if x != "records"} for k, r in runs.items()}
    if older:
        index["older_campaign"] = {"label": "Earlier campaign run (8 Dec)", "file": os.path.basename(old),
                                   "meta": {k: older.get(k) for k in ("stamp", "cases", "seconds", "counts")}}

    rep = latest("evidence-p4-wrapscope-patched-*.report.json")
    wf = json.load(open(rep))
    for k in ("input", "output"):
        wf[k] = os.path.basename(wf[k])
    wf["file"] = copy_evidence(rep)
    wf["test_file"] = copy_evidence(latest("evidence-p4-test-*.txt"))
    wf["sabotage_file"] = copy_evidence(latest("evidence-p4-sabotage-*.txt"))
    t = open(os.path.join(RES, wf["test_file"])).read() if wf["test_file"] else ""
    m = re.search(r"RESULT: (\w+) \((\d+)/(\d+) checks\)", t)
    wf["acceptance"] = {"result": m.group(1), "passed": int(m.group(2)), "total": int(m.group(3))} if m else None
    json.dump(wf, open(os.path.join(OUT, "wrapfix.json"), "w"))

    dif = latest("evidence-p6-cc-diff-*.json")
    cc = {"diff": json.load(open(dif)), "diff_file": copy_evidence(dif)}
    cc["diff"]["qemu"] = os.path.basename(cc["diff"].get("qemu") or "")
    p6 = latest("evidence-p6-2*.txt")
    cc["p6_file"] = copy_evidence(p6)
    txt = open(p6).read()
    m = re.search(r"RESULT: (\w+) \((\d+)/(\d+) checks\)", txt)
    cc["acceptance"] = {"result": m.group(1), "passed": int(m.group(2)), "total": int(m.group(3))} if m else None
    cc["gate2"] = [l.strip() for l in txt.splitlines() if l.startswith("CC ")]
    json.dump(cc, open(os.path.join(OUT, "chronocore.json"), "w"))

    extra = {}
    if a.paper_evidence and os.path.isdir(a.paper_evidence):
        pe = a.paper_evidence
        ck = {}
        for f in sorted(glob.glob(os.path.join(pe, "checkers", "*.txt"))):
            name = os.path.basename(f)
            body = open(f).read()
            verdict = "FAILED" if "VERIFICATION FAILED" in body else ("SUCCESSFUL" if "VERIFICATION SUCCESSFUL" in body else None)
            ck[name] = verdict
            copy_evidence(f)
        extra["checkers"] = ck
        st = os.path.join(pe, "static", "summary.txt")
        if os.path.exists(st):
            extra["static_summary"] = open(st).read()
            copy_evidence(st)
            for f in glob.glob(os.path.join(pe, "static", "*.txt")):
                copy_evidence(f)
        for name in ("random_start.out.json", "oracle_bruteforce.out.json"):
            p = os.path.join(pe, "scripts", name)
            if os.path.exists(p):
                body = open(p).read()
                extra[name.split(".")[0]] = json.loads(body[:body.rindex("}") + 1])  # file ends with a "done" line
                copy_evidence(p)
        for name in ("random_start.py", "oracle_bruteforce.py"):
            copy_evidence(os.path.join(pe, "scripts", name))
    json.dump(extra, open(os.path.join(OUT, "comparisons.json"), "w"))

    # Disassembly of every routine in the ELF the website runs (objdump output, unedited).
    elf = os.path.join(ROOT, "web", "build", "wrapscope.elf")
    dis = {}
    objdump = shutil.which("arm-none-eabi-objdump")
    if objdump and os.path.exists(elf):
        import hashlib, subprocess
        text = subprocess.run([objdump, "-d", elf], capture_output=True, text=True).stdout
        names = {r["name"] for r in routines}
        cur = None
        for line in text.splitlines():
            m = re.match(r"^[0-9a-f]+ <(\w+)>:$", line)
            if m:
                cur = m.group(1) if m.group(1) in names else None
                if cur:
                    dis[cur] = []
            elif cur and line.strip():
                dis[cur].append(line.rstrip())
            elif cur and not line.strip():
                cur = None
        dis = {"elf_sha256": hashlib.sha256(open(elf, "rb").read()).hexdigest(),
               "tool": subprocess.run([objdump, "--version"], capture_output=True, text=True).stdout.splitlines()[0],
               "routines": dis}
    json.dump(dis, open(os.path.join(OUT, "disasm.json"), "w"))
    for f in ("timeout_c.c", "timeout_asm.S", "read64.S"):
        copy_evidence(os.path.join(ROOT, "firmware", "routines", f))
    copy_evidence(os.path.join(ROOT, "web", "firmware", "realworld.c"))
    copy_evidence(os.path.join(ROOT, "harness", "oracle.py"))
    copy_evidence(os.path.join(ROOT, "spec", "INTERFACE.md"))
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=1)
    print("replay data written to", OUT)
    for k, r in runs.items():
        print(" ", k, r["cases"], r["counts_recalculated"], r["meta"].get("seconds"))


if __name__ == "__main__":
    main()
