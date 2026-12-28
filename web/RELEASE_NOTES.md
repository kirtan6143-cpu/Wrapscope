# Website release checks

This ZIP contains only the web directory. Use a fresh checkout of p4-p6-p7 for live operation. For a standalone replay, from the extracted directory run

    python3 -m http.server 8000 --bind 127.0.0.1 --directory web/frontend/dist

Open http://127.0.0.1:8000. The prebuilt site needs no npm installation.

## Changes

- Corrected B6 read order to high then low, down-counter elapsed subtraction to start minus now, and the off-by-one routine label to B8.
- Cleared the previous verdict when starting a live request and on error.
- Preserved the campaign source and case ID on selection. Repaired cases stay in replay so the original firmware cannot stand in for the patched binary.

## Checks on this revision

The production build passed. The explanation test covered 12,483 recorded entries. A Chromium replay run of the browser suite in 2D passed 20 checks, including 183 case selections, both tours, 25 evidence links, and horizontal overflow checks at five viewport sizes. These were browser viewport tests, not physical devices.

The additional tests/release_check.py checks the one-tick transition, routine explanations, original and repaired case selection, and a simulated backend failure. It also opens the three 3D pages. It needs Python Playwright with Chromium.

No new live ARM firmware execution was verified here. ChronoCore's interactive panel remains a browser model. The existing acceptance checklist documents earlier testing.
