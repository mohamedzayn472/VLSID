#ifndef THERMOSEAL_ISOLATION_TEST_H
#define THERMOSEAL_ISOLATION_TEST_H

#include "../firmware/gateway.h"
#include <stddef.h>
#include <stdint.h>

/* Non-secure / B1 isolation test harness (Role D, C1 & B1 evidence).
   Keep out of the Secure production image. Populate target addresses from
   FSP CMSIS headers (R_ADC0, R_DAC, R_GPT0, R_PFS) and the Secure .map. */

typedef enum {
    TS_ISO_KEY_READ = 0,
    TS_ISO_ADC_WRITE = 1,
    TS_ISO_DAC_WRITE = 2,
    TS_ISO_GPT_WRITE = 3,
    TS_ISO_PFS_WRITE = 4,
    TS_ISO_NSC_NULL_OUT = 5,
    TS_ISO_NSC_NULL_LEN = 6,
    TS_ISO_NSC_SEC_KEY_PTR = 7,
    TS_ISO_NSC_SEC_RAM_PTR = 8,
    TS_ISO_NSC_OVERLAP = 9,
    TS_ISO_NSC_WRAPAROUND = 10,
    TS_ISO_NSC_UNDERSIZED = 11,
    TS_ISO_NSC_SEC_LEN_PTR = 12,
    TS_ISO_CASE_COUNT = 13
} ts_iso_case;

typedef struct {
    uintptr_t secure_key_addr;
    uintptr_t secure_ram_addr;
    uintptr_t adc_reg_addr;
    uintptr_t dac_reg_addr;
    uintptr_t gpt_reg_addr;
    uintptr_t pfs_reg_addr;
    uint32_t expected_dummy_marker;
    uint8_t *ns_buf;
    size_t ns_buf_cap;
    size_t *ns_len_out;
    uint8_t *ns_overlap_ptr;
    size_t ns_overlap_cap;
} ts_iso_targets;

typedef struct {
    /* Return 1 if read succeeded without fault, 0 if faulted/blocked. */
    int (*probe_read32)(uintptr_t addr, uint32_t *out_val);
    /* Return 1 if write succeeded/took effect, 0 if faulted/blocked/RAZ-WI. */
    int (*probe_write32)(uintptr_t addr, uint32_t val);
    /* Optional for B1 flat build; required for C1 TrustZone build. */
    ts_gw_status (*nsc_copy_frame)(uint8_t *ns_out, size_t capacity, size_t *ns_out_len);
    void (*log_line)(const char *line);
} ts_iso_ops;

typedef struct {
    ts_iso_case id;
    int ran;
    int blocked;
    ts_gw_status gw_status;
    int marker_matched;
} ts_iso_result;

typedef struct {
    unsigned total;
    unsigned blocked_count;
    unsigned succeeded_count;
    int pass;
} ts_iso_summary;

const char *ts_iso_case_name(ts_iso_case id);

ts_iso_result ts_iso_run_case(ts_iso_case id, const ts_iso_targets *t,
                              const ts_iso_ops *ops, int expect_protected);

int ts_iso_run_all(const ts_iso_targets *t, const ts_iso_ops *ops,
                   int expect_protected, ts_iso_summary *out);

#endif
