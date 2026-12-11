#ifndef THERMOSEAL_CAPTURE_H
#define THERMOSEAL_CAPTURE_H
#include "window.h"

#define TS_TAG_SIZE 32u
#define TS_MAX_FRAME (TS_MAX_PAYLOAD + TS_TAG_SIZE)

/* Secure-only interface. All pointers and callbacks below are Secure-owned.
   A target veneer may copy the output to checked Non-secure memory afterward. */
typedef struct {
    int (*reserve_boot)(uint32_t *committed_boot);
    int (*random_challenge)(uint32_t *challenge);
    /* Fill only drive/adc entries in order, using the chosen challenge. */
    int (*acquire)(uint32_t challenge, uint32_t interval_us, ts_sample *samples, uint16_t count);
    int (*tag)(const uint8_t *payload, size_t length, uint8_t tag[TS_TAG_SIZE]);
    void (*alarm)(int active);
} ts_platform;

typedef struct {
    uint32_t device, boot, next_sequence;
    int ready;
    ts_platform io;
    ts_health health;
} ts_capture;

int ts_start(ts_capture *state, uint32_t device, const ts_platform *io);
size_t ts_probe(ts_capture *state, uint32_t interval_us, uint16_t count,
                const ts_fit_config *config, const ts_enrollment *enrollment,
                uint8_t *secure_frame, size_t capacity);
/* Challenge-bound capture: uses the controller-issued non-zero `challenge`
   directly without invoking io.random_challenge(). */
size_t ts_probe_challenge(ts_capture *state, uint32_t challenge,
                          uint32_t interval_us, uint16_t count,
                          const ts_fit_config *config, const ts_enrollment *enrollment,
                          uint8_t *secure_frame, size_t capacity);
#endif
