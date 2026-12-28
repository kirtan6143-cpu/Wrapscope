"""Random-start comparison for the WrapScope paper.

1. Python models of the 14 routines (exact uint32 semantics of firmware/routines/*.c, *.S).
2. Cross-check: every model must reproduce the firmware's observed result on all
   3,586 logged campaign cases (results/evidence-p4-unpatched-*.jsonl).
3. For each origin-dependent bug, count exactly how many counter starts expose it
   for the reference case (T = 500 ticks, poll step 1, budget F + 3) and turn that
   into the expected number of random-start tests needed to see one failure.
"""
import json, sys, random

M32 = 0xFFFFFFFF

def up32_ok(s, n, T):          return ((n - s) & M32) >= T
def up32_b1_deadline(s, n, T): return n >= ((s + T) & M32)
def up32_b2_equality(s, n, T): return n == ((s + T) & M32)
def s32(x):
    x &= M32
    return x - (1 << 32) if x & 0x80000000 else x
def up32_b3_signed(s, n, T):   return s32(n - s) >= s32(T)
def up32_b8_offbyone(s, n, T): return ((n - s) & M32) > T
def up16_ok(s, n, T):          return ((n - s) & 0xFFFF) >= T
def up16_b4_nomask(s, n, T):   return ((n - s) & M32) >= T
def down24_ok(s, n, T):        return ((s - n) & 0xFFFFFF) >= T
def down24_b5_direction(s, n, T): return ((n - s) & 0xFFFFFF) >= T

TIMEOUT = {
    "up32_ok": (up32_ok, 32, "up"), "up32_ok_asm": (up32_ok, 32, "up"),
    "up32_b1_deadline": (up32_b1_deadline, 32, "up"),
    "up32_b2_equality": (up32_b2_equality, 32, "up"),
    "up32_b3_signed": (up32_b3_signed, 32, "up"),
    "up32_b8_offbyone": (up32_b8_offbyone, 32, "up"),
    "up16_ok": (up16_ok, 16, "up"), "up16_ok_asm": (up16_ok, 16, "up"),
    "up16_b4_nomask": (up16_b4_nomask, 16, "up"),
    "down24_ok": (down24_ok, 24, "down"), "down24_ok_asm": (down24_ok, 24, "down"),
    "down24_b5_direction": (down24_b5_direction, 24, "down"),
}

def run_timeout(fn, W, d, origin, T, step, mx):
    """Exact loop of spec section 2 (and firmware/ws_main.c)."""
    mask = (1 << W) - 1
    c = origin & mask; s = c; t = 0
    while True:
        if fn(s, c, T):
            return {"status": "FIRED", "fired_after": t}
        if t + step > mx:
            return {"status": "HANG", "fired_after": t}
        c = (c + step) & mask if d == "up" else (c - step) & mask
        t += step

def run_read64(name, origin64, inject):
    hi = origin64 >> 32
    t2 = (origin64 + 1) % (1 << 64) if inject else origin64   # one tick after the high load
    lo2, hi2 = t2 & M32, t2 >> 32
    if name == "read64_b6_torn":
        return {"value": (hi << 32) | lo2}
    # read64_ok: high, low, high again; retry if highs differ (no second injection)
    if hi2 != hi:
        return {"value": t2}
    return {"value": (hi << 32) | lo2}

def crosscheck(log):
    n = bad = 0
    for line in open(log):
        r = json.loads(line); c = r["case"]; n += 1
        if r["api"] == "timeout":
            fn, W, d = TIMEOUT[r["routine"]]
            sim = run_timeout(fn, W, d, c["origin"], c["timeout"], c["poll_step"], c["max_ticks"])
            obs = r["observed"]
            same = sim["status"] == obs["status"] and sim["fired_after"] == obs["fired_after"]
        else:
            sim = run_read64(r["routine"], c["origin64"], c["inject"])
            same = sim["value"] == r["observed"]["value"]
        bad += not same
    return n, bad

def fails(name, origin, T=500, step=1):
    fn, W, d = TIMEOUT[name]
    F = -(-T // step) * step; mx = F + 3 * step
    a = run_timeout(fn, W, d, origin, T, step, mx)
    return not (a["status"] == "FIRED" and a["fired_after"] == F)

if __name__ == "__main__":
    log = sys.argv[1]
    n, bad = crosscheck(log)
    out = {"crosscheck_cases": n, "crosscheck_mismatches": bad}
    # B4 (16-bit): exhaustive over all 65,536 starts
    b4 = sum(fails("up16_b4_nomask", o) for o in range(1 << 16))
    out["B4_failing_starts"] = b4; out["B4_space"] = 1 << 16
    # B1 (32-bit): exact count near the top and bottom of the range, plus 200,000 random starts
    P = 1 << 32
    near = list(range(P - 5000, P)) + list(range(0, 5000))
    b1_near = sum(fails("up32_b1_deadline", o) for o in near)
    rng = random.Random(7)
    sample = [rng.randrange(5000, P - 5000) for _ in range(200_000)]
    b1_mid = sum(fails("up32_b1_deadline", o) for o in sample)
    out.update(B1_failing_in_top_and_bottom_5000=b1_near, B1_failing_in_200k_random_middle=b1_mid,
               B1_space=P)
    # origin-independent bugs: failure at origin 0 for the reference case means "any start"
    for b in ["up32_b2_equality", "up32_b3_signed", "up32_b8_offbyone", "down24_b5_direction"]:
        out[b + "_fails_at_origin0_ref"] = fails(b, 0)
    # B6: torn only if the low word is 0xFFFFFFFF when the tick lands between the loads
    out["B6_failing_low_words"] = 1; out["B6_space"] = 1 << 32
    print(json.dumps(out, indent=1))
