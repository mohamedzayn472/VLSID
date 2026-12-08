#ifndef THERMOSEAL_TEST_COMMON_H
#define THERMOSEAL_TEST_COMMON_H

#include "auth_engine.h"
#include "mock_platform.h"
#include "../firmware/hmac_sha256.h"
#include "../firmware/window.h"
#include "../firmware/capture.h"
#include "../firmware/gateway.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    ts_mock_crypto_ctx_t       crypto_ctx;
    ts_mock_random_ctx_t       random_ctx;
    ts_mock_timer_ctx_t        timer_ctx;
    ts_mock_storage_ctx_t      storage_ctx;
    ts_mock_key_provider_ctx_t kp_ctx;
    ts_auth_platform_t         platform;
} ts_test_env_t;

static const uint8_t TEST_SENSOR_1_KEY[TS_KEY_SIZE_BYTES] = {
    0xA1u, 0xB2u, 0xC3u, 0xD4u, 0xE5u, 0xF6u, 0x07u, 0x18u,
    0x29u, 0x3Au, 0x4Bu, 0x5Cu, 0x6Du, 0x7Eu, 0x8Fu, 0x90u,
    0x11u, 0x22u, 0x33u, 0x44u, 0x55u, 0x66u, 0x77u, 0x88u,
    0x99u, 0xAAu, 0xBBu, 0xCCu, 0xDDu, 0xEEu, 0xFFu, 0x01u
};

static const uint8_t TEST_SENSOR_2_KEY[TS_KEY_SIZE_BYTES] = {
    0x10u, 0x21u, 0x32u, 0x43u, 0x54u, 0x65u, 0x76u, 0x87u,
    0x98u, 0xA9u, 0xBAu, 0xCBu, 0xDCu, 0xEDu, 0xFEu, 0x0Fu,
    0x20u, 0x31u, 0x42u, 0x53u, 0x64u, 0x75u, 0x86u, 0x97u,
    0xA8u, 0xB9u, 0xCAu, 0xDBu, 0xECu, 0xFDu, 0x0Eu, 0x1Fu
};

static inline void test_env_init(ts_test_env_t *env) {
    memset(env, 0, sizeof *env);
    ts_mock_crypto_init(&env->platform.crypto, &env->crypto_ctx);
    ts_mock_random_init(&env->platform.random, &env->random_ctx, 0x8200ULL);
    ts_mock_timer_init(&env->platform.timer, &env->timer_ctx, 1000ULL);
    ts_mock_storage_init(&env->platform.storage, &env->storage_ctx);
    ts_mock_key_provider_init(&env->platform.key_provider, &env->kp_ctx);

    assert(env->platform.key_provider.set_key(
               env->platform.key_provider.ctx, 1u, TEST_SENSOR_1_KEY, 1u) == 0);
    assert(env->platform.key_provider.set_key(
               env->platform.key_provider.ctx, 2u, TEST_SENSOR_2_KEY, 1u) == 0);
}

static inline void test_fill_thermal_samples(ts_window *w, uint16_t count, double gain) {
    const double resistor = 10000.0;
    const double vref = 3.3;
    const double baseline = 10000.0;
    const double dt = 0.5;
    const double tau = 4.0;
    double heat = 0.0;
    uint16_t drive = 1200u;

    w->count = count;
    w->interval_us = 500000u;
    for (uint16_t i = 0u; i < count; ++i) {
        if ((i % 8u) == 0u) {
            static const uint16_t pattern[4] = {1200u, 1950u, 2900u, 3500u};
            drive = pattern[(i / 8u) % 4u];
        }
        double r_ntc = baseline - gain * heat;
        double volts = (vref * (double)drive / 4095.0) * r_ntc / (resistor + r_ntc);
        uint16_t adc = (uint16_t)(volts / vref * 4095.0 + 0.5);
        w->samples[i].drive = drive;
        w->samples[i].adc = adc;
        double power_mw = 1000.0 * volts * volts / r_ntc;
        heat += -expm1(-dt / tau) * (power_mw - heat);
    }
}

static inline size_t test_build_valid_response(ts_test_env_t *env,
                                               uint32_t device_id,
                                               uint32_t boot_id,
                                               uint32_t sequence,
                                               uint32_t challenge_id,
                                               const uint8_t *key,
                                               uint8_t *out_frame,
                                               size_t out_cap) {
    ts_window w;
    memset(&w, 0, sizeof w);
    w.device = device_id;
    w.boot = boot_id;
    w.sequence = sequence;
    w.challenge = challenge_id;
    w.flags = 0u;
    test_fill_thermal_samples(&w, 32u, 400.0);

    ts_fit_config fit = {10000.0, 3.3, 12.0, 12.0};
    ts_enrollment enr = {{10000.0, 400.0, 4.0}, {20.0, 70.0, 1.0}, 4.0, 0.5, 3.0};
    ts_health health = {0};
    size_t out_len = 0u;

    ts_auth_err_t err = ts_auth_sensor_build_response(
        &w, &fit, &enr, &health, key, &env->platform.crypto, out_frame, out_cap, &out_len);
    assert(err == TS_AUTH_OK);
    return out_len;
}

#endif /* THERMOSEAL_TEST_COMMON_H */
