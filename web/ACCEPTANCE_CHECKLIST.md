# Acceptance checklist

PASS = tested and worked · BLOCKED = could not be tested here · NOT TESTED = not done.
Tested 28 Dec 2026 on Ubuntu 24.04, QEMU 8.2.2 (stock, without ChronoCore), gdb-multiarch 15.1
and headless Chrome with software WebGL.

Correction: an earlier version of this file marked "case opens in the Experiment" as PASS
although it had not been clicked. It crashed for 244 main-campaign cases. That is fixed.

| Item | Status | How it was checked |
|---|---|---|
| Existing repo files unchanged; P3 acceptance test 35/35 | PASS | git status, harness/tests/p3_test.py |
| Wording for all 12,483 recorded entries: no crash, no false "fired" claim | PASS | tests/explain.test.mjs |
| 183 cases opened by clicking (every routine and outcome in three runs) | PASS | tests/browser_test.py |
| One-tick pair live: 0xFFFFFE0C FAIL_EARLY, 0xFFFFFE0B PASS | PASS | tests/browser_test.py |
| Live: poll step 7, short budget, 16-bit, 24-bit down, torn 64-bit read, TinyUSB | PASS | tests/browser_test.py |
| Invalid start values rejected with a message | PASS | tests/browser_test.py |
| ChronoCore panel: expiry across the wrap, busy, bad mask, missing duration, ACK | PASS | tests/browser_test.py |
| ChronoCore live on the patched QEMU | BLOCKED | needs tools/build_qemu.sh; recorded results are shown |
| Every listed evidence file opens | PASS | tests/browser_test.py |
| Guided tour, 3 and 10 minute paths | PASS | tests/browser_test.py |
| Broken QEMU: ERROR shown, no verdict | PASS | tests/failure_test.py |
| Backend stops mid-demo: DISCONNECTED; returns: LIVE | PASS | tests/failure_test.py |
| Replay with no backend; nothing loaded from the internet | PASS | tests/failure_test.py |
| 1366x768, 1440x900, 1920x1080, tablet, phone: no sideways overflow | PASS | tests/browser_test.py, simulated sizes |
| A real phone, tablet, projector, or a laptop's own graphics chip | NOT TESTED | |
| The team's demo laptop | NOT TESTED | |
| Full mock evaluation with a person | NOT TESTED | |
