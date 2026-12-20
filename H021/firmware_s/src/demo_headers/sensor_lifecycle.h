#ifndef THERMOSEAL_SENSOR_LIFECYCLE_H
#define THERMOSEAL_SENSOR_LIFECYCLE_H

#include "sensor_ab_store.h"
#include "gateway.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int (*acquire)(uint32_t challenge, uint32_t interval_us, ts_sample *samples, uint16_t count);
    void (*alarm)(int active);
} sensor_lifecycle_hw_t;

typedef struct {
    sensor_runtime_auth_t auth;
    ts_gateway gw;
    int initialized;
} sensor_lifecycle_t;

/* One-time Secure startup: loads active key, reserves and commits boot_id once,
 * and initializes ts_gateway. If startup fails, signing remains disabled. */
ts_gw_status sensor_lifecycle_init(sensor_lifecycle_t *lc,
                                   const sensor_flash_hal_t *hal,
                                   int allow_blank_genesis,
                                   int allow_public_fixture_key,
                                   const sensor_lifecycle_hw_t *hw,
                                   const ts_fit_config *fit,
                                   const ts_enrollment *enroll,
                                   ts_ns_range_ok_fn ns_check,
                                   sensor_store_err_t *out_store_err);

/* Repeated measurement capture under the already-committed boot_id.
 * Performs ZERO board Flash erases or writes. */
ts_gw_status sensor_lifecycle_capture(sensor_lifecycle_t *lc,
                                      uint32_t challenge,
                                      uint32_t interval_us,
                                      uint16_t count,
                                      uint8_t *ns_out,
                                      size_t ns_cap,
                                      size_t *ns_out_len);

void sensor_lifecycle_scrub(sensor_lifecycle_t *lc);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_SENSOR_LIFECYCLE_H */
