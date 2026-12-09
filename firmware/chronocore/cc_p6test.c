/* P6 scenario firmware: exercises every ChronoCore rule from the guest side.
 * Interrupts stay disabled in the NVIC here (the IRQ path is gate 2, cc_app.c);
 * each test reads STATUS / DONE records directly with LDRs.
 *
 * Output: one "Tnn <name>: PASS|FAIL" line per scenario (+ details on failure),
 * then "P6TEST: PASS|FAIL". Parsed by harness/tests/p6_test.py.
 */
#include <stdint.h>
#include "../semihost.h"
#include "cc_driver.h"

static int all_ok = 1, t_ok;

static void begin(void) { t_ok = 1; }

static void eq32(const char *what, uint32_t got, uint32_t want)
{
    if (got != want) {
        sh_puts("    ");
        sh_puts(what);
        sh_puthex(": got ", got);
        sh_puthex("      want ", want);
        t_ok = 0;
    }
}

static void eq64(const char *what, uint64_t got, uint64_t want)
{
    if (got != want) {
        sh_puts("    ");
        sh_puts(what);
        sh_puthex64(": got ", got);
        sh_puthex64("      want ", want);
        t_ok = 0;
    }
}

static void end(const char *name)
{
    sh_puts(name);
    sh_puts(t_ok ? ": PASS\n" : ": FAIL\n");
    all_ok &= t_ok;
}

/* Return both channels to IDLE with nothing staged: let anything armed expire, then ACK. */
static void quiesce(void)
{
    for (int i = 0; i < 3 && CC_ST_ARMED(cc_read(CC_STATUS)); i++)
        cc_write(CC_STEP, 0xFFFFFFFFu);
    cc_write(CC_STEP, 1);
    cc_write(CC_ACK, 3);
    /* clear staged bits by committing whatever is staged (duration 0 -> DONE), then ACK */
    uint32_t staged = CC_ST_STAGED(cc_read(CC_STATUS));
    if (staged) {
        if (staged & 1) cc_write(CC_DELAY0, 0);
        if (staged & 2) cc_write(CC_DELAY1, 0);
        cc_commit(staged);
        cc_write(CC_ACK, 3);
    }
}

static uint32_t status(void) { return cc_read(CC_STATUS); }

int main(void)
{
    uint64_t S;

    /* T01 reset state */
    begin();
    eq32("STATUS at reset", status(), 0);
    eq32("ID", cc_read_id(), 0x31524843u);
    end("T01 reset state, ID");

    /* T02 DELAY writes stage channels; STATUS[5:4] shows them */
    begin();
    cc_write(CC_DELAY0, 7);
    eq32("staged after DELAY0", CC_ST_STAGED(status()), 1);
    cc_write(CC_DELAY1, 9);
    eq32("staged after DELAY1", CC_ST_STAGED(status()), 3);
    eq32("nothing armed yet", CC_ST_ARMED(status()), 0);
    quiesce();
    eq32("quiesced", status() & 0xFF, 0);
    end("T02 DELAYn marks channel staged");

    /* T03 bad mask: 0 and 4 rejected with code 1, nothing changes */
    begin();
    cc_write(CC_DELAY0, 5);
    eq32("COMMIT 0", (uint32_t)cc_commit(0), CC_BAD_MASK);
    eq32("COMMIT 4", (uint32_t)cc_commit(4), CC_BAD_MASK);
    eq32("COMMIT 0x103", (uint32_t)cc_commit(0x103), CC_BAD_MASK);
    eq32("still staged, nothing armed", status() & 0xFF, 0x10);
    quiesce();
    end("T03 bad mask -> code 1, no change");

    /* T04 missing duration: only ch0 staged, COMMIT 3 -> code 3; ch0 NOT started */
    begin();
    cc_seed(1000);
    cc_write(CC_DELAY0, 5);
    eq32("COMMIT 3 with ch1 unstaged", (uint32_t)cc_commit(3), CC_MISSING);
    eq32("armed mask", CC_ST_ARMED(status()), 0);
    eq32("ch0 still staged", CC_ST_STAGED(status()), 1);
    eq32("STATUS[9:8]", CC_ST_RESULT(status()), CC_MISSING);
    quiesce();
    end("T04 missing duration -> code 3, all-or-none");

    /* T05 the P6 pass test: ch0 still DONE (not acked) -> two-channel COMMIT
     *     rejected with code 2 and the free channel does not start */
    begin();
    cc_seed(0);
    cc_write(CC_DELAY0, 10);
    eq32("arm ch0", (uint32_t)cc_commit(1), CC_OK);
    cc_write(CC_STEP, 10);
    eq32("ch0 DONE", CC_ST_DONE(status()), 1);
    cc_write(CC_DELAY0, 5);
    cc_write(CC_DELAY1, 5);
    eq32("COMMIT 3 while ch0 DONE", (uint32_t)cc_commit(3), CC_BUSY);
    eq32("free ch1 did not start", CC_ST_ARMED(status()), 0);
    eq32("both still staged", CC_ST_STAGED(status()), 3);
    eq64("ch0 record untouched", cc_done_tick(0), 10);
    eq32("COMMIT 2 alone is accepted", (uint32_t)cc_commit(2), CC_OK);
    eq32("ch1 armed now", CC_ST_ARMED(status()), 2);
    quiesce();
    end("T05 busy channel -> code 2, free channel not started");

    /* T06 check order: busy is reported before missing */
    begin();
    cc_seed(0);
    cc_write(CC_DELAY0, 100);
    cc_commit(1);                                  /* ch0 ARMED, ch1 not staged */
    eq32("COMMIT 3: busy wins over missing", (uint32_t)cc_commit(3), CC_BUSY);
    cc_write(CC_ACK, 1);                           /* ACK does not cancel an ARMED channel */
    eq32("ACK ignored for ARMED", CC_ST_ARMED(status()), 1);
    quiesce();
    end("T06 result order (busy before missing); ACK ignores ARMED");

    /* T07 equal durations expire on the same step, both from one sample */
    begin();
    S = 0x00000000FFFFFF00ull;
    cc_seed(S);
    eq32("arm 100/100", (uint32_t)cc_arm_pair(100, 100), CC_OK);
    cc_write(CC_STEP, 99);
    eq32("none done at +99", CC_ST_DONE(status()), 0);
    cc_write(CC_STEP, 1);
    eq32("both done at +100", CC_ST_DONE(status()), 3);
    eq64("ch0 record", cc_done_tick(0), S + 100);
    eq64("ch1 record", cc_done_tick(1), S + 100);
    quiesce();
    end("T07 equal durations expire on the same step");

    /* T08 unequal durations, crossed inside ONE big step: exact ticks, exact difference */
    begin();
    S = 0x00000003FFFFFFF0ull;
    cc_seed(S);
    eq32("arm 100/250", (uint32_t)cc_arm_pair(100, 250), CC_OK);
    cc_write(CC_STEP, 1000);
    eq32("both done", CC_ST_DONE(status()), 3);
    eq64("ch0 record = S+100", cc_done_tick(0), S + 100);
    eq64("ch1 record = S+250", cc_done_tick(1), S + 250);
    eq64("difference", cc_done_tick(1) - cc_done_tick(0), 150);
    quiesce();
    end("T08 unequal durations expire exactly their difference apart");

    /* T09 duration 0 -> DONE immediately with expiry tick S */
    begin();
    S = 0x0000000012345678ull;
    cc_seed(S);
    cc_write(CC_DELAY0, 0);
    eq32("COMMIT", (uint32_t)cc_commit(1), CC_OK);
    eq32("done at once", status() & 0xF, 0x4);
    eq64("record = S", cc_done_tick(0), S);
    quiesce();
    end("T09 duration 0 -> DONE at S");

    /* T10 duration 1 */
    begin();
    S = 0x00000000FFFFFFFFull;
    cc_seed(S);
    cc_write(CC_DELAY1, 1);
    eq32("COMMIT", (uint32_t)cc_commit(2), CC_OK);
    eq32("armed", CC_ST_ARMED(status()), 2);
    cc_write(CC_STEP, 1);
    eq32("done", CC_ST_DONE(status()), 2);
    eq64("record = S+1 (carry into high word)", cc_done_tick(1), 0x0000000100000000ull);
    quiesce();
    end("T10 duration 1");

    /* T11 durations 0x80000000 and 0xFFFFFFFF */
    begin();
    S = 0x00000005FFFFFFF0ull;
    cc_seed(S);
    eq32("arm", (uint32_t)cc_arm_pair(0x80000000u, 0xFFFFFFFFu), CC_OK);
    cc_write(CC_STEP, 0x7FFFFFFFu);
    eq32("none at 2^31-1", CC_ST_DONE(status()), 0);
    cc_write(CC_STEP, 1);
    eq32("ch0 at 2^31", CC_ST_DONE(status()), 1);
    cc_write(CC_STEP, 0x7FFFFFFEu);
    eq32("ch1 not yet at 2^32-2", CC_ST_DONE(status()), 1);
    cc_write(CC_STEP, 1);
    eq32("ch1 at 2^32-1", CC_ST_DONE(status()), 3);
    eq64("ch0 record", cc_done_tick(0), S + 0x80000000ull);
    eq64("ch1 record", cc_done_tick(1), S + 0xFFFFFFFFull);
    quiesce();
    end("T11 durations 0x80000000 and 0xFFFFFFFF");

    /* T12 full 64-bit wrap of the deadline */
    begin();
    S = 0xFFFFFFFFFFFFFF00ull;
    cc_seed(S);
    eq32("arm 500/256", (uint32_t)cc_arm_pair(500, 256), CC_OK);
    cc_write(CC_STEP, 255);
    eq32("none at +255", CC_ST_DONE(status()), 0);
    cc_write(CC_STEP, 1);
    eq32("ch1 at exactly 2^64", CC_ST_DONE(status()), 2);
    eq64("ch1 record = 0", cc_done_tick(1), 0);
    cc_write(CC_STEP, 244);
    eq32("ch0 at +500", CC_ST_DONE(status()), 3);
    eq64("ch0 record = 0x00000000_000000F4", cc_done_tick(0), 0xF4);
    quiesce();
    end("T12 full 64-bit wrap");

    /* T13 DONE records stay stable until ACK, even while the counter rolls over */
    begin();
    S = 0x00000000FFFFFF00ull;
    cc_seed(S);
    cc_arm_pair(500, 600);
    cc_write(CC_STEP, 600);
    for (int i = 0; i < 3; i++) cc_write(CC_STEP, 0xFFFFFFFFu);   /* low word wraps 3 times */
    eq64("ch0 record held", cc_done_tick(0), S + 500);
    eq64("ch1 record held", cc_done_tick(1), S + 600);
    eq32("still DONE", CC_ST_DONE(status()), 3);
    cc_write(CC_ACK, 1);                                          /* ACK channel 0 only */
    eq32("only ch1 DONE after ACK 1", CC_ST_DONE(status()), 2);
    eq64("ch1 record still held", cc_done_tick(1), S + 600);
    cc_write(CC_ACK, 2);
    eq32("STATUS clean", status() & 0xFF, 0);
    end("T13 DONE record stable until ACK (W1C per channel)");

    /* T14 the IRQ line follows DONE0 | DONE1 (NVIC pending bit, IRQ disabled) */
    begin();
    NVIC_ICER0 = 1u << CC_IRQ;
    NVIC_ICPR0 = 1u << CC_IRQ;
    eq32("not pending at start", (NVIC_ISPR0 >> CC_IRQ) & 1u, 0);
    cc_seed(0);
    cc_write(CC_DELAY0, 3);
    cc_commit(1);
    cc_write(CC_STEP, 2);
    eq32("not pending while ARMED", (NVIC_ISPR0 >> CC_IRQ) & 1u, 0);
    cc_write(CC_STEP, 1);
    eq32("pending when DONE", (NVIC_ISPR0 >> CC_IRQ) & 1u, 1);
    cc_write(CC_ACK, 1);
    NVIC_ICPR0 = 1u << CC_IRQ;
    eq32("not re-pended after ACK", (NVIC_ISPR0 >> CC_IRQ) & 1u, 0);
    end("T14 IRQ level = DONE0 | DONE1");

    /* T15 one counter sample: a pair armed with equal durations has identical deadlines
     *     even when the arm sequence happens right at a high-word carry */
    begin();
    S = 0x00000007FFFFFFFFull;
    cc_seed(S);
    cc_arm_pair(1, 1);
    cc_write(CC_STEP, 1);
    eq64("ch0", cc_done_tick(0), 0x0000000800000000ull);
    eq64("ch1", cc_done_tick(1), 0x0000000800000000ull);
    quiesce();
    end("T15 shared start sample across the 33-bit carry");

    /* T16 expiry happens on a tick: LOAD (test-only jump) exactly onto the deadline is
     *     not a tick, so the channel stays ARMED (rule clarified after harness/cc_diff.py
     *     found the C model and the Python model disagreeing here) */
    begin();
    cc_seed(1000);
    cc_write(CC_DELAY0, 50);
    cc_commit(1);                        /* deadline 1050 */
    cc_seed(1050);                       /* jump onto the deadline */
    cc_write(CC_STEP, 0);
    eq32("STEP 0 does not expire", CC_ST_DONE(status()), 0);
    cc_write(CC_STEP, 5);
    eq32("ticks moving away do not expire", CC_ST_ARMED(status()), 1);
    cc_seed(1049);
    cc_write(CC_STEP, 1);                /* a tick reaches 1050 */
    eq32("a tick onto the deadline expires", CC_ST_DONE(status()), 1);
    eq64("record", cc_done_tick(0), 1050);
    quiesce();
    end("T16 expiry only on a tick (LOAD is not a tick)");

    sh_puts(all_ok ? "P6TEST: PASS\n" : "P6TEST: FAIL\n");
    sh_exit();
    return 0;
}
