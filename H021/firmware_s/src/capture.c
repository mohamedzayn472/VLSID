#include "capture.h"
#include <string.h>

static void ts_zeroize(void *ptr, size_t len) {
    volatile uint8_t *p = (volatile uint8_t *)ptr;
    while (len--) {
        *p++ = 0;
    }
}

int ts_start(ts_capture *state, uint32_t device, const ts_platform *io) {
    if (!state) return 0;
    ts_zeroize(state, sizeof *state);
    if (!io || !io->reserve_boot || !io->acquire ||
        !io->tag || !io->alarm) return 0;
    io->alarm(1);
    if (!io->reserve_boot(&state->boot)) return 0;
    state->io = *io;
    state->device = device;
    state->ready = 1;
    return 1;
}

static size_t ts_probe_with_challenge_internal(ts_capture *state, uint32_t challenge,
                                               uint32_t interval_us, uint16_t count,
                                               const ts_fit_config *config,
                                               const ts_enrollment *enrollment,
                                               uint8_t *secure_frame, size_t capacity) {
    if (!state || !state->ready) return 0;
    if (!secure_frame || !config || count < 4 || count > TS_MAX_SAMPLES || !interval_us ||
        challenge == 0u ||
        capacity < TS_HEADER_SIZE + TS_SAMPLE_SIZE * count + TS_TAG_SIZE ||
        state->next_sequence == UINT32_MAX) {
        state->io.alarm(1);
        return 0;
    }
    ts_window w = {.device=state->device, .boot=state->boot,
                   .sequence=state->next_sequence, .challenge=challenge,
                   .count=count, .interval_us=interval_us};
    if (!state->io.acquire(w.challenge, interval_us, w.samples, count)) {
        ts_zeroize(&w, sizeof w);
        state->io.alarm(1);
        return 0;
    }
    ts_health proposed = state->health;
    ts_analyze(&w, config, enrollment, &proposed);
    uint8_t flags = w.flags;
    size_t size = ts_encode(&w, secure_frame, capacity - TS_TAG_SIZE);
    ts_zeroize(&w, sizeof w);
    if (!size || !state->io.tag(secure_frame, size, secure_frame + size)) {
        ts_zeroize(secure_frame, TS_HEADER_SIZE + TS_SAMPLE_SIZE * count + TS_TAG_SIZE);
        ts_zeroize(&proposed, sizeof proposed);
        state->io.alarm(1);
        return 0;
    }
    state->health = proposed;
    ts_zeroize(&proposed, sizeof proposed);
    state->next_sequence++;
    state->io.alarm((flags & (TS_POOR_FIT | TS_DRIFT | TS_DROPOUT |
                              TS_ID_MISMATCH | TS_UNENROLLED)) != 0);
    return size + TS_TAG_SIZE;
}

size_t ts_probe(ts_capture *state, uint32_t interval_us, uint16_t count,
                const ts_fit_config *config, const ts_enrollment *enrollment,
                uint8_t *secure_frame, size_t capacity) {
    if (!state || !state->ready) return 0;
    uint32_t challenge = 0u;
    if (!state->io.random_challenge || !state->io.random_challenge(&challenge) || challenge == 0u) {
        state->io.alarm(1);
        return 0;
    }
    return ts_probe_with_challenge_internal(state, challenge, interval_us, count,
                                            config, enrollment, secure_frame, capacity);
}

size_t ts_probe_challenge(ts_capture *state, uint32_t challenge,
                          uint32_t interval_us, uint16_t count,
                          const ts_fit_config *config, const ts_enrollment *enrollment,
                          uint8_t *secure_frame, size_t capacity) {
    return ts_probe_with_challenge_internal(state, challenge, interval_us, count,
                                            config, enrollment, secure_frame, capacity);
}
