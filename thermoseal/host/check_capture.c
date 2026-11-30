/* Contract checks only. The dummy provider generates no authentication evidence. */
#include "../firmware/capture.h"
#include <assert.h>
#include <string.h>

static int fail, alarm_state;
static int boot(uint32_t *b) { *b = 7; return fail != 1; }
static int random_id(uint32_t *c) { *c = 9; return fail != 2; }
static int acquire(uint32_t c, uint32_t dt, ts_sample *s, uint16_t n) {
    assert(c == 9 && dt == 500000);
    for (unsigned i = 0; i < n; ++i) s[i] = (ts_sample){3000, 1500};
    return fail != 3;
}
static int test_tag(const uint8_t *payload, size_t n, uint8_t *tag) {
    assert(payload[8] == 1 && payload[12] == 7 && n == TS_HEADER_SIZE + 16);
    memset(tag, 0xab, TS_TAG_SIZE);
    return fail != 4;
}
static void alarm_out(int active) { alarm_state = active; }

int main(void) {
    ts_platform io = {boot, random_id, acquire, test_tag, alarm_out};
    ts_capture state;
    ts_fit_config cfg = {10000, 3.3, 10, 15};
    uint8_t data[TS_MAX_FRAME];
    fail = 1;
    assert(!ts_start(&state, 1, &io) && !state.ready && alarm_state);
    fail = 0;
    assert(ts_start(&state, 1, &io) && state.ready);
    for (fail = 2; fail <= 4; ++fail) {
        assert(!ts_probe(&state, 500000, 4, &cfg, NULL, data, sizeof data));
        assert(state.next_sequence == 0 && alarm_state);
    }
    fail = 0;
    assert(!ts_probe(&state, 500000, 4, &cfg, NULL, data, 8));
    assert(ts_probe(&state, 500000, 4, &cfg, NULL, data, sizeof data) == TS_HEADER_SIZE + 16 + TS_TAG_SIZE);
    assert(state.next_sequence == 1 && alarm_state && data[16] == 0);
    assert((data[5] & TS_SYNTHETIC) == 0 && (data[5] & TS_POOR_FIT));
    state.next_sequence = UINT32_MAX;
    assert(!ts_probe(&state, 500000, 4, &cfg, NULL, data, sizeof data));
    return 0;
}
