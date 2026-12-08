#ifndef THERMOSEAL_GATEWAY_H
#define THERMOSEAL_GATEWAY_H

#include "capture.h"

/* Board-independent Secure-side owner and Non-secure Callable (NSC) boundary.
   On ARMv8-M Secure builds (__ARM_FEATURE_CMSE == 3), passing ns_check == NULL
   selects the hardware cmse_check_address_range() guard. On host builds, a
   non-NULL ns_check callback must be supplied to model Non-secure RAM bounds. */
typedef int (*ts_ns_range_ok_fn)(const void *ptr, size_t len, int write_access);

typedef enum {
    TS_GW_OK = 0,
    TS_GW_ERR_STATE = 1,
    TS_GW_ERR_BUSY = 2,
    TS_GW_ERR_BAD_PTR = 3,
    TS_GW_ERR_CAPACITY = 4,
    TS_GW_ERR_NO_FRAME = 5,
    TS_GW_ERR_CAPTURE = 6
} ts_gw_status;

typedef struct {
    ts_capture capture;
    ts_fit_config config;
    ts_enrollment enrollment;
    int has_enrollment;
    int busy;
    uint8_t last_frame[TS_MAX_FRAME];
    size_t last_len;
    ts_ns_range_ok_fn ns_check;
} ts_gateway;

ts_gw_status ts_gw_init(ts_gateway *gw, uint32_t device, const ts_platform *io,
                        const ts_fit_config *config, const ts_enrollment *enrollment,
                        ts_ns_range_ok_fn ns_check);

ts_gw_status ts_gw_run_probe(ts_gateway *gw, uint32_t interval_us, uint16_t count);

ts_gw_status ts_gw_run_probe_challenge(ts_gateway *gw, uint32_t challenge,
                                       uint32_t interval_us, uint16_t count);

ts_gw_status ts_gw_copy_frame(ts_gateway *gw, uint8_t *ns_out, size_t capacity,
                              size_t *ns_out_len);

size_t ts_gw_pending_length(const ts_gateway *gw);

#endif
