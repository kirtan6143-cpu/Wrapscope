# Demo guide

The site has the same walkthrough built in: press **Guided tour** and choose 3 or 10 minutes.
The tour only points at things; you still press the buttons. Before the evaluation, start
`web/start.sh` and check that the header says LIVE.

## Three minutes

| Time | Page | Do | Say |
|---|---|---|---|
| 0:00 | Experiment | Point at the headline and the start value 0xFFFFFE0C | "The firmware was asked to wait 500 ticks. It said done after 0." |
| 0:30 | Experiment | Press −1, then Run on QEMU | "One tick earlier, the same code waits all 500. One tick decides it." |
| 1:00 | Experiment | Ask the evaluator to type any start value and press Run | "That ran on QEMU just now. The verdict comes from an oracle that never sees the firmware." |
| 1:30 | Campaign | Click a red heatmap cell, then a case | "3,586 cases. Red cells hold the failures, and every case opens in the Experiment." |
| 2:00 | WrapFix | Toggle Original / Repaired | "Eleven bits in the compiled binary. B1 failures go from 76 to 0." |
| 2:30 | ChronoCore | Write both delays, COMMIT 3, step 100 five times | "Our peripheral takes durations, not deadlines. 101,051 operations matched the model." |
| 2:50 | Limits | Point at the table | "Emulator, planted faults, one repair pattern. This is what we did not claim." |

## Ten minutes

Add: Inside the register (carry bit), Inspect ARM instructions, View execution log,
the tool comparison (CBMC finds the C faults when given our property: say so),
and the Evidence page (TinyUSB first fix still failed 23 cases; we reproduced this, we
did not discover it).
