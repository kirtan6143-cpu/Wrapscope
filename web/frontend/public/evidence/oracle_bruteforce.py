"""Cross-check harness/oracle.py against a tick-by-tick simulation of the spec loop
(spec/INTERFACE.md section 2) running a correct modular-elapsed routine."""
import random, sys, json
sys.path.insert(0, sys.argv[1])          # path to harness/
import oracle
rng = random.Random(20261220)
N = 20000; mism = 0; kinds = {}
for i in range(N):
    W = rng.choice([16, 24, 32]); P = 1 << W
    d = rng.choice(["up", "down"])
    origin = rng.choice([0, 1, P-1, P-2, P//2, rng.randrange(P)]) if rng.random()<0.5 else rng.randrange(P)
    step = rng.choice([1, 2, 3, 7, rng.randrange(1, 64)])
    T = rng.choice([0, 1, rng.randrange(0, 3000), rng.randrange(0, 50*step+1)])
    if rng.random() < 0.05:            # near-period timeouts, with a step big enough to keep the loop short
        T = rng.randrange(P - P//64, P); step = max(step, T // 3000 + rng.randrange(1, 4))
    mx = rng.choice([rng.randrange(0, 4000*step), T + rng.randrange(-5, 6)*step])
    if step >= P: step = P - 1
    mx = max(0, min(mx, (1 << 31) - 1))
    case = dict(width_bits=W, direction=d, origin=origin, timeout=T, poll_step=step, max_ticks=mx)
    exp = oracle.expected_timeout(case)
    # brute force: exact loop from spec 2
    F = -(-T // step) * step
    if F >= P:
        sim = {"status": "OUT_OF_CONTRACT", "fired_after": None}
    else:
        counter = origin; start = counter; t = 0
        while True:
            el = (counter - start) % P if d == "up" else (start - counter) % P
            if el >= T: sim = {"status": "FIRED", "fired_after": t}; break
            if t + step > mx: sim = {"status": "HANG", "fired_after": None}; break
            counter = (counter + step) % P if d == "up" else (counter - step) % P
            t += step
    kinds[exp["status"]] = kinds.get(exp["status"], 0) + 1
    if sim != exp: mism += 1
print(json.dumps({"cases": N, "mismatches": mism, "by_expected_status": kinds, "seed": 20261220}))
