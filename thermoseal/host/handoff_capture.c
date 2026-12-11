/* Host-only Secure capture -> CMSE gateway -> UART framer handoff driver.
   Target builds must exclude this file. */
#include "../firmware/gateway.h"
#include "../firmware/hmac_sha256.h"
#include "../ra6e2_trustzone/non_secure/uart_frame.h"
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

static struct {
    uint8_t packet[TS_UART_PACKET_CAPACITY];
    _Alignas(size_t) size_t out_len;
} ns_ram;

static uint8_t g_key[32];
static uint32_t g_boot_value = 1;
static uint32_t g_challenge_value = 1;
static ts_sample g_samples[TS_MAX_SAMPLES];
static uint16_t g_sample_count = 0;
static int g_alarm_state = 0;

static int hex_val(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static int parse_key_hex(const char *hex, uint8_t out[32]) {
    if (!hex || strlen(hex) != 64u) return 0;
    for (size_t i = 0; i < 32u; ++i) {
        int hi = hex_val(hex[2u * i]);
        int lo = hex_val(hex[2u * i + 1u]);
        if (hi < 0 || lo < 0) return 0;
        out[i] = (uint8_t)((hi << 4) | lo);
    }
    return 1;
}

static int host_reserve_boot(uint32_t *committed_boot) {
    if (!committed_boot || g_boot_value == 0) return 0;
    *committed_boot = g_boot_value;
    return 1;
}

static int host_random_challenge(uint32_t *challenge) {
    if (!challenge) return 0;
    *challenge = g_challenge_value;
    return 1;
}

static int host_acquire(uint32_t challenge, uint32_t interval_us,
                        ts_sample *samples, uint16_t count) {
    (void)challenge;
    (void)interval_us;
    if (!samples || count != g_sample_count) return 0;
    for (uint16_t i = 0; i < count; ++i) {
        samples[i] = g_samples[i];
    }
    return 1;
}

static int host_tag(const uint8_t *payload, size_t length, uint8_t tag[TS_TAG_SIZE]) {
    ts_hmac_sha256(g_key, sizeof g_key, payload, length, tag);
    return 1;
}

static void host_alarm(int active) {
    g_alarm_state = active;
}

static int host_ns_check(const void *ptr, size_t len, int write_access) {
    (void)write_access;
    if (!ptr || len == 0) return 0;
    uintptr_t p = (uintptr_t)ptr;
    uintptr_t base = (uintptr_t)&ns_ram;
    uintptr_t limit = base + sizeof ns_ram;
    if (p < base || p > limit) return 0;
    return len <= (size_t)(limit - p);
}

static uint32_t get32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

int main(int argc, char **argv) {
#ifdef _WIN32
    if (_setmode(_fileno(stdout), _O_BINARY) == -1) return 1;
#endif
    int uart_framed = 0;
    int diag = 0;
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--uart-framed") == 0) uart_framed = 1;
        else if (strcmp(argv[i], "--diag") == 0) diag = 1;
        else {
            fprintf(stderr, "Usage: %s [--uart-framed] [--diag]\n", argv[0]);
            return 2;
        }
    }

    unsigned device = 0, boot = 0, challenge = 0, interval_us = 0, count = 0;
    int enrolled = 0;
    if (scanf("%u %u %u %u %u %d", &device, &boot, &challenge,
              &interval_us, &count, &enrolled) != 6) {
        fprintf(stderr, "Invalid header parameters\n");
        return 2;
    }
    if (device == 0 || boot == 0 || interval_us == 0 ||
        count < 4u || count > TS_MAX_SAMPLES || (enrolled != 0 && enrolled != 1)) {
        fprintf(stderr, "Out-of-range capture parameters\n");
        return 2;
    }

    char key_hex[65];
    if (scanf("%64s", key_hex) != 1 || !parse_key_hex(key_hex, g_key)) {
        ts_crypto_zeroize(key_hex, sizeof key_hex);
        fprintf(stderr, "Invalid 64-hex-char key\n");
        return 2;
    }
    ts_crypto_zeroize(key_hex, sizeof key_hex);

    ts_enrollment enr = {{0.0, 0.0, 0.0}, {0.0, 0.0, 0.0}, 0.0, 0.0, 0.0};
    if (enrolled) {
        if (scanf("%lf %lf %lf %lf %lf %lf %lf %lf %lf",
                  &enr.center[0], &enr.center[1], &enr.center[2],
                  &enr.spread[0], &enr.spread[1], &enr.spread[2],
                  &enr.distance_limit, &enr.allowance, &enr.alarm_limit) != 9) {
            ts_crypto_zeroize(g_key, sizeof g_key);
            fprintf(stderr, "Invalid enrollment record\n");
            return 2;
        }
    }

    for (unsigned i = 0; i < count; ++i) {
        unsigned d = 0, a = 0;
        if (scanf("%u %u", &d, &a) != 2 || d > 4095u || a > 4095u) {
            ts_crypto_zeroize(g_key, sizeof g_key);
            fprintf(stderr, "Invalid sample pair at index %u\n", i);
            return 2;
        }
        g_samples[i] = (ts_sample){(uint16_t)d, (uint16_t)a};
    }

    g_boot_value = (uint32_t)boot;
    g_challenge_value = (uint32_t)challenge;
    g_sample_count = (uint16_t)count;

    const ts_fit_config fit = {10000.0, 3.3, 12.0, 12.0};
    ts_platform io = {
        host_reserve_boot,
        host_random_challenge,
        host_acquire,
        host_tag,
        host_alarm
    };
    ts_gateway gw;
    if (ts_gw_init(&gw, (uint32_t)device, &io, &fit,
                   enrolled ? &enr : NULL, host_ns_check) != TS_GW_OK) {
        ts_crypto_zeroize(g_key, sizeof g_key);
        fprintf(stderr, "ts_gw_init failed\n");
        return 3;
    }
    if (ts_gw_run_probe(&gw, (uint32_t)interval_us, (uint16_t)count) != TS_GW_OK) {
        ts_crypto_zeroize(g_key, sizeof g_key);
        ts_crypto_zeroize(&gw, sizeof gw);
        fprintf(stderr, "ts_gw_run_probe failed\n");
        return 3;
    }

    uint8_t *ns_frame = ns_ram.packet + TS_UART_PREFIX_SIZE;
    if (ts_gw_copy_frame(&gw, ns_frame, TS_MAX_FRAME, &ns_ram.out_len) != TS_GW_OK) {
        ts_crypto_zeroize(g_key, sizeof g_key);
        ts_crypto_zeroize(&gw, sizeof gw);
        fprintf(stderr, "ts_gw_copy_frame failed\n");
        return 3;
    }
    ts_crypto_zeroize(g_key, sizeof g_key);
    ts_crypto_zeroize(&gw, sizeof gw);

    if (diag) {
        fprintf(stderr,
                "flags=0x%02x baseline_mohm=%u gain_mohm_per_mw=%u tau_ms=%u alarm=%d frame_len=%zu\n",
                (unsigned)ns_frame[5], get32(ns_frame + 28),
                get32(ns_frame + 32), get32(ns_frame + 36),
                g_alarm_state, ns_ram.out_len);
    }

    if (uart_framed) {
        size_t transfer = ts_uart_prefix_frame(ns_ram.packet, TS_UART_PACKET_CAPACITY, ns_ram.out_len);
        if (transfer == 0) {
            fprintf(stderr, "ts_uart_prefix_frame failed\n");
            return 4;
        }
        return fwrite(ns_ram.packet, 1, transfer, stdout) == transfer &&
                       fflush(stdout) == 0 ? 0 : 5;
    }
    return fwrite(ns_frame, 1, ns_ram.out_len, stdout) == ns_ram.out_len &&
                   fflush(stdout) == 0 ? 0 : 5;
}
