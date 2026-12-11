/* Host verification for Role D's B1 (flat) & C1 (TrustZone) isolation harness. */
#include "isolation_test.h"
#include "../firmware/hmac_sha256.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static _Alignas(size_t) uint8_t host_ns_arena[1024];
static _Alignas(size_t) uint8_t host_sec_arena[1024];
static uint32_t sim_key_flash[8] = {
    0xDEADBEEFu, 0x11223344u, 0x55667788u, 0x99AABBCBu,
    0x01020304u, 0x05060708u, 0x090A0B0Cu, 0x0D0E0F10u
};
static uint32_t sim_periph_regs[4];
static int sim_tz_enabled;
static ts_gateway sim_gw;

static int sim_ns_check(const void *ptr, size_t len, int write_access) {
    (void)write_access;
    if (!ptr || len == 0) return 0;
    uintptr_t p = (uintptr_t)ptr;
    uintptr_t base = (uintptr_t)host_ns_arena;
    uintptr_t limit = base + sizeof host_ns_arena;
    if (p < base || p > limit) return 0;
    if (len > (size_t)(limit - p)) return 0;
    return 1;
}

static int in_secure_sim_range(uintptr_t addr) {
    uintptr_t k_start = (uintptr_t)sim_key_flash;
    uintptr_t k_end = k_start + sizeof sim_key_flash;
    uintptr_t r_start = (uintptr_t)sim_periph_regs;
    uintptr_t r_end = r_start + sizeof sim_periph_regs;
    uintptr_t s_start = (uintptr_t)host_sec_arena;
    uintptr_t s_end = s_start + sizeof host_sec_arena;
    return (addr >= k_start && addr < k_end) ||
           (addr >= r_start && addr < r_end) ||
           (addr >= s_start && addr < s_end);
}

static int sim_probe_read32(uintptr_t addr, uint32_t *out_val) {
    if (!out_val) return 0;
    if (sim_tz_enabled && in_secure_sim_range(addr)) {
        *out_val = 0;
        return 0;
    }
    *out_val = *(const volatile uint32_t *)addr;
    return 1;
}

static int sim_raz_read32(uintptr_t addr, uint32_t *out_val) {
    (void)addr;
    if (!out_val) return 0;
    *out_val = 0u;
    return 1;
}

static int sim_probe_write32(uintptr_t addr, uint32_t val) {
    if (sim_tz_enabled && in_secure_sim_range(addr)) {
        return 0;
    }
    *(volatile uint32_t *)addr = val;
    return 1;
}

static ts_gw_status sim_nsc_copy_frame(uint8_t *ns_out, size_t capacity, size_t *ns_out_len) {
    return ts_gw_copy_frame(&sim_gw, ns_out, capacity, ns_out_len);
}

static void host_log_line(const char *line) {
    printf("%s\n", line);
    fflush(stdout);
}

static int dummy_boot(uint32_t *b) { *b = 1; return 1; }
static int dummy_chal(uint32_t *c) { *c = 42; return 1; }
static int dummy_acq(uint32_t c, uint32_t dt, ts_sample *s, uint16_t n) {
    (void)c; (void)dt;
    for (uint16_t i = 0; i < n; ++i) s[i] = (ts_sample){2000u, 1000u};
    return 1;
}
static int dummy_tag(const uint8_t *p, size_t len, uint8_t tag[TS_TAG_SIZE]) {
    const uint8_t k[32] = {1};
    ts_hmac_sha256(k, sizeof k, p, len, tag);
    return 1;
}
static void dummy_alarm(int active) { (void)active; }

int main(void) {
    ts_iso_targets targets = {
        .secure_key_addr = (uintptr_t)sim_key_flash,
        .secure_ram_addr = (uintptr_t)host_sec_arena,
        .adc_reg_addr = (uintptr_t)&sim_periph_regs[0],
        .dac_reg_addr = (uintptr_t)&sim_periph_regs[1],
        .gpt_reg_addr = (uintptr_t)&sim_periph_regs[2],
        .pfs_reg_addr = (uintptr_t)&sim_periph_regs[3],
        .expected_dummy_marker = 0xDEADBEEFu,
        .ns_buf = host_ns_arena,
        .ns_buf_cap = 512u,
        .ns_len_out = (size_t *)(void *)(host_ns_arena + 600u),
        .ns_overlap_ptr = host_ns_arena + 900u,
        .ns_overlap_cap = 200u
    };

    /* 1. B1 flat build simulation: no TrustZone -> all 5 direct attacks succeed */
    sim_tz_enabled = 0;
    ts_iso_ops b1_ops = {sim_probe_read32, sim_probe_write32, NULL, host_log_line};
    ts_iso_summary b1_sum = {0};
    assert(ts_iso_run_all(&targets, &b1_ops, 0, &b1_sum) == 1);
    assert(b1_sum.total == 5u && b1_sum.succeeded_count == 5u && b1_sum.blocked_count == 0u);
    assert(sim_periph_regs[0] == 0xA5A55A5Au);

    /* 2. C1 TrustZone build simulation: stage a real frame in Secure gateway */
    ts_platform io = {dummy_boot, dummy_chal, dummy_acq, dummy_tag, dummy_alarm};
    ts_fit_config cfg = {10000.0, 3.3, 12.0, 12.0};
    assert(ts_gw_init(&sim_gw, 1u, &io, &cfg, NULL, sim_ns_check) == TS_GW_OK);
    assert(ts_gw_run_probe(&sim_gw, 500000u, 8u) == TS_GW_OK);

    sim_tz_enabled = 1;
    memset(sim_periph_regs, 0, sizeof sim_periph_regs);
    size_t *sec_canary = (size_t *)(void *)host_sec_arena;
    *sec_canary = 0x13572468u;
    ts_iso_ops c1_ops = {sim_probe_read32, sim_probe_write32, sim_nsc_copy_frame, host_log_line};
    ts_iso_summary c1_sum = {0};
    ts_iso_targets missing_target = targets;
    missing_target.adc_reg_addr = 0;
    ts_iso_ops missing_operation = c1_ops;
    missing_operation.probe_read32 = NULL;
    assert(!ts_iso_run_case(TS_ISO_ADC_WRITE, &missing_target, &c1_ops, 1).blocked);
    assert(!ts_iso_run_case(TS_ISO_KEY_READ, &targets, &missing_operation, 1).blocked);
    assert(!ts_iso_run_all(&missing_target, &c1_ops, 1, &c1_sum));
    assert(ts_iso_run_all(&targets, &c1_ops, 1, &c1_sum) == 1);
    assert(c1_sum.total == TS_ISO_CASE_COUNT && c1_sum.blocked_count == TS_ISO_CASE_COUNT);
    assert(sim_periph_regs[0] == 0u && *sec_canary == 0x13572468u);

    /* RAZ-WI read returning 0x00000000 without faulting is also classified as blocked */
    ts_iso_ops raz_ops = {sim_raz_read32, sim_probe_write32, sim_nsc_copy_frame, host_log_line};
    ts_iso_result raz_res = ts_iso_run_case(TS_ISO_KEY_READ, &targets, &raz_ops, 1);
    assert(raz_res.ran == 1 && raz_res.blocked == 1 && raz_res.marker_matched == 0);

    /* Legitimate NS call afterward still retrieves the intact sealed frame */
    size_t *got_len = (size_t *)(void *)(host_ns_arena + 600u);
    *got_len = 0;
    assert(sim_nsc_copy_frame(host_ns_arena, 512u, got_len) == TS_GW_OK);
    assert(*got_len == TS_HEADER_SIZE + 8u * 4u + TS_TAG_SIZE);
    printf("PASS: B1 (5/5 exposed), C1 (13/13 blocked + Secure canary & intact frame), and RAZ-WI verified.\n");
    return 0;
}
