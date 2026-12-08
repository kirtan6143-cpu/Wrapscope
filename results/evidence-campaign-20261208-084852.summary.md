# WrapScope campaign results

Source log: `results/evidence-campaign-20261208-084852.jsonl` (3586 cases)

| Routine | Bug | Correct? | Cases | PASS | FAIL_EARLY | FAIL_LATE | FAIL_HANG | FAIL_TORN | OUT_OF_CONTRACT | ERROR | Caught? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `up32_ok` | — | yes | 246 | 222 | 0 | 0 | 0 | 0 | 24 | 0 | n/a (0 false alarms) |
| `up32_b1_deadline` | B1 | no | 246 | 146 | 72 | 0 | 4 | 0 | 24 | 0 | yes |
| `up32_b2_equality` | B2 | no | 246 | 180 | 0 | 0 | 42 | 0 | 24 | 0 | yes |
| `up32_b3_signed` | B3 | no | 246 | 174 | 48 | 0 | 0 | 0 | 24 | 0 | yes |
| `up32_b8_offbyone` | B8 | no | 246 | 180 | 0 | 42 | 0 | 0 | 24 | 0 | yes |
| `up32_ok_asm` | — | yes | 246 | 222 | 0 | 0 | 0 | 0 | 24 | 0 | n/a (0 false alarms) |
| `up16_ok` | — | yes | 345 | 297 | 0 | 0 | 0 | 0 | 48 | 0 | n/a (0 false alarms) |
| `up16_b4_nomask` | B4 | no | 345 | 247 | 50 | 0 | 0 | 0 | 48 | 0 | yes |
| `up16_ok_asm` | — | yes | 345 | 297 | 0 | 0 | 0 | 0 | 48 | 0 | n/a (0 false alarms) |
| `down24_ok` | — | yes | 345 | 297 | 0 | 0 | 0 | 0 | 48 | 0 | n/a (0 false alarms) |
| `down24_b5_direction` | B5 | no | 345 | 69 | 228 | 0 | 0 | 0 | 48 | 0 | yes |
| `down24_ok_asm` | — | yes | 345 | 297 | 0 | 0 | 0 | 0 | 48 | 0 | n/a (0 false alarms) |
| `read64_ok` | — | yes | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 0 | n/a (0 false alarms) |
| `read64_b6_torn` | B6 | no | 20 | 16 | 0 | 0 | 0 | 4 | 0 | 0 | yes |
| **Total** | | | **3586** | **2664** | **398** | **42** | **46** | **4** | **432** | **0** | |

Totals reconcile: 3586 cases = 2664 PASS + 398 FAIL_EARLY + 42 FAIL_LATE + 46 FAIL_HANG + 4 FAIL_TORN + 432 OUT_OF_CONTRACT + 0 ERROR -> OK

## First failing case (witness) per routine

- `up32_b1_deadline`: case {"width_bits": 32, "direction": "up", "origin": 4294967295, "timeout": 1, "poll_step": 1, "max_ticks": 4} -> observed {"status": "FIRED", "fired_after": 0}, expected {"status": "FIRED", "fired_after": 1}, verdict **FAIL_EARLY**
- `up32_b2_equality`: case {"width_bits": 32, "direction": "up", "origin": 0, "timeout": 1, "poll_step": 3, "max_ticks": 12} -> observed {"status": "HANG", "fired_after": 12}, expected {"status": "FIRED", "fired_after": 3}, verdict **FAIL_HANG**
- `up32_b3_signed`: case {"width_bits": 32, "direction": "up", "origin": 0, "timeout": 2147483648, "poll_step": 2147484, "max_ticks": 2147483647} -> observed {"status": "FIRED", "fired_after": 0}, expected {"status": "HANG", "fired_after": null}, verdict **FAIL_EARLY**
- `up32_b8_offbyone`: case {"width_bits": 32, "direction": "up", "origin": 0, "timeout": 0, "poll_step": 1, "max_ticks": 3} -> observed {"status": "FIRED", "fired_after": 1}, expected {"status": "FIRED", "fired_after": 0}, verdict **FAIL_LATE**
- `up16_b4_nomask`: case {"width_bits": 16, "direction": "up", "origin": 65037, "timeout": 500, "poll_step": 1, "max_ticks": 503} -> observed {"status": "FIRED", "fired_after": 499}, expected {"status": "FIRED", "fired_after": 500}, verdict **FAIL_EARLY**
- `down24_b5_direction`: case {"width_bits": 24, "direction": "down", "origin": 0, "timeout": 500, "poll_step": 1, "max_ticks": 503} -> observed {"status": "FIRED", "fired_after": 1}, expected {"status": "FIRED", "fired_after": 500}, verdict **FAIL_EARLY**
- `read64_b6_torn`: case {"origin64": 4294967295, "inject": true} -> observed {"value": 0}, expected {"allowed": [4294967295, 4294967296]}, verdict **FAIL_TORN**
