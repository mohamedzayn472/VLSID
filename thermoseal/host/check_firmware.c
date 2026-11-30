/* Native checks for portable SHA-256, HMAC-SHA-256 (RFC 4231), CMSE gateway, and v1 digest. */
#include "../firmware/gateway.h"
#include "../firmware/hmac_sha256.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static _Alignas(size_t) uint8_t ns_arena[1024];
static _Alignas(size_t) uint8_t sec_arena[1024];
static const uint8_t FIXTURE_KEY[32] = {
    0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,
    16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
};

static int hex_nibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static void assert_hex_eq(const uint8_t *got, size_t len, const char *expected_hex) {
    assert(strlen(expected_hex) == len * 2u);
    for (size_t i = 0; i < len; ++i) {
        int hi = hex_nibble(expected_hex[2u * i]);
        int lo = hex_nibble(expected_hex[2u * i + 1u]);
        assert(hi >= 0 && lo >= 0);
        assert(got[i] == (uint8_t)((hi << 4) | lo));
    }
}

static void test_sha256_and_ct_equal(void) {
    uint8_t out[TS_SHA256_SIZE];
    ts_sha256(NULL, 0, out);
    assert_hex_eq(out, TS_SHA256_SIZE,
                  "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    ts_sha256((const uint8_t *)"abc", 3, out);
    assert_hex_eq(out, TS_SHA256_SIZE,
                  "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");

    uint8_t a[8] = {1, 2, 3, 4, 5, 6, 7, 8};
    uint8_t b[8] = {1, 2, 3, 4, 5, 6, 7, 8};
    assert(ts_ct_equal(a, b, sizeof a) == 1);
    b[0] ^= 1;
    assert(ts_ct_equal(a, b, sizeof a) == 0);
    b[0] ^= 1;
    b[7] ^= 0x80;
    assert(ts_ct_equal(a, b, sizeof a) == 0);
    assert(ts_ct_equal(NULL, b, sizeof a) == 0);
    assert(ts_ct_equal(a, NULL, sizeof a) == 0);
}

static void test_rfc4231(void) {
    uint8_t mac[TS_SHA256_SIZE];

    /* Case 1 */
    uint8_t k1[20];
    memset(k1, 0x0b, sizeof k1);
    ts_hmac_sha256(k1, sizeof k1, (const uint8_t *)"Hi There", 8, mac);
    assert_hex_eq(mac, 32, "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7");

    /* Case 2 */
    const uint8_t k2[] = "Jefe";
    const uint8_t d2[] = "what do ya want for nothing?";
    ts_hmac_sha256(k2, 4, d2, 28, mac);
    assert_hex_eq(mac, 32, "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843");

    /* Case 3 */
    uint8_t k3[20], d3[50];
    memset(k3, 0xaa, sizeof k3);
    memset(d3, 0xdd, sizeof d3);
    ts_hmac_sha256(k3, sizeof k3, d3, sizeof d3, mac);
    assert_hex_eq(mac, 32, "773ea91e36800e46854db8ebd09181a72959098b3ef8c122d9635514ced565fe");

    /* Case 4 */
    uint8_t k4[25], d4[50];
    for (size_t i = 0; i < sizeof k4; ++i) k4[i] = (uint8_t)(i + 1u);
    memset(d4, 0xcd, sizeof d4);
    ts_hmac_sha256(k4, sizeof k4, d4, sizeof d4, mac);
    assert_hex_eq(mac, 32, "82558a389a443c0ea4cc819899f2083a85f0faa3e578f8077a2e3ff46729665b");

    /* Case 5 (128-bit truncation prefix check) */
    uint8_t k5[20];
    memset(k5, 0x0c, sizeof k5);
    ts_hmac_sha256(k5, sizeof k5, (const uint8_t *)"Test With Truncation", 20, mac);
    assert_hex_eq(mac, 16, "a3b6167473100ee06e0c796c2955552b");

    /* Case 6 (> block size key) */
    uint8_t k6[131];
    memset(k6, 0xaa, sizeof k6);
    const char *d6 = "Test Using Larger Than Block-Size Key - Hash Key First";
    ts_hmac_sha256(k6, sizeof k6, (const uint8_t *)d6, strlen(d6), mac);
    assert_hex_eq(mac, 32, "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54");

    /* Case 7 (> block size key and data) */
    const char *d7 =
        "This is a test using a larger than block-size key and a larger than "
        "block-size data. The key needs to be hashed before being used by the HMAC algorithm.";
    ts_hmac_sha256(k6, sizeof k6, (const uint8_t *)d7, strlen(d7), mac);
    assert_hex_eq(mac, 32, "9b09ffa71b942fcb27635fbcd5b0e944bfdc63644f0713938a7f51535c3a35e2");
}

static int mock_fail_mode;
static uint32_t mock_nv_boot;
static int mock_alarm_state;
static ts_sample mock_samples[96];
static uint16_t mock_sample_count = 96;

static int mock_reserve_boot(uint32_t *boot) {
    if (mock_fail_mode == 1 || mock_nv_boot == UINT32_MAX) return 0;
    mock_nv_boot += 1u;
    *boot = mock_nv_boot;
    return 1;
}

static int mock_random_challenge(uint32_t *challenge) {
    if (mock_fail_mode == 2) return 0;
    *challenge = 0x12345678u;
    return 1;
}

static int mock_acquire(uint32_t challenge, uint32_t interval_us, ts_sample *samples, uint16_t count) {
    (void)challenge;
    (void)interval_us;
    if (mock_fail_mode == 3) return 0;
    assert(count <= mock_sample_count);
    for (uint16_t i = 0; i < count; ++i) {
        samples[i] = mock_samples[i];
    }
    return 1;
}

static int mock_tag(const uint8_t *payload, size_t length, uint8_t tag[TS_TAG_SIZE]) {
    if (mock_fail_mode == 4) return 0;
    ts_hmac_sha256(FIXTURE_KEY, sizeof FIXTURE_KEY, payload, length, tag);
    return 1;
}

static void mock_alarm(int active) {
    mock_alarm_state = active;
}

static int mock_ns_check(const void *ptr, size_t len, int write_access) {
    (void)write_access;
    if (!ptr || len == 0) return 0;
    uintptr_t p = (uintptr_t)ptr;
    uintptr_t base = (uintptr_t)ns_arena;
    uintptr_t limit = base + sizeof(ns_arena);
    if (p < base || p > limit) return 0;
    if (len > (size_t)(limit - p)) return 0;
    return 1;
}

static uint16_t get16(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static void test_gateway_and_reference(const char *normal_bin_path) {
    const ts_fit_config fit = {10000.0, 3.3, 12.0, 12.0};
    const ts_enrollment enr = {{10000.0, 400.0, 4.0}, {20.0, 70.0, 1.0}, 4.0, 0.5, 3.0};
    ts_platform io = {mock_reserve_boot, mock_random_challenge, mock_acquire, mock_tag, mock_alarm};

    if (normal_bin_path) {
        FILE *fp = fopen(normal_bin_path, "rb");
        assert(fp != NULL);
        uint8_t ref[TS_MAX_FRAME];
        size_t nread = fread(ref, 1, sizeof ref, fp);
        fclose(fp);
        assert(nread == TS_HEADER_SIZE + 96u * 4u + TS_TAG_SIZE);

        ts_window w = {
            .device = 1, .boot = 1, .sequence = 1, .challenge = 1,
            .interval_us = 500000, .flags = TS_SYNTHETIC, .count = 96
        };
        for (unsigned i = 0; i < 96; ++i) {
            w.samples[i].drive = get16(ref + TS_HEADER_SIZE + 4u * i);
            w.samples[i].adc = get16(ref + TS_HEADER_SIZE + 4u * i + 2u);
            mock_samples[i] = w.samples[i];
        }
        ts_health h = {0};
        ts_analyze(&w, &fit, &enr, &h);
        uint8_t built[TS_MAX_FRAME];
        size_t payload_len = ts_encode(&w, built, sizeof built - TS_TAG_SIZE);
        assert(payload_len == TS_HEADER_SIZE + 96u * 4u);
        ts_hmac_sha256(FIXTURE_KEY, sizeof FIXTURE_KEY, built, payload_len, built + payload_len);
        assert(memcmp(built, ref, nread) == 0);
        uint8_t digest[TS_SHA256_SIZE];
        ts_sha256(built, nread, digest);
        assert_hex_eq(digest, TS_SHA256_SIZE,
                      "ecf8958bcc905625a316afd60e14a9b2acafb81f7855f23f1b2de566ae93dbea");
    } else {
        for (unsigned i = 0; i < 96; ++i) {
            mock_samples[i] = (ts_sample){3000u, 1500u};
        }
    }

    ts_gateway gw;
    size_t *ns_len = (size_t *)(void *)(ns_arena + 600);
    uint8_t *ns_buf = ns_arena;

    /* Invalid init cases */
    assert(ts_gw_init(NULL, 1, &io, &fit, &enr, mock_ns_check) == TS_GW_ERR_STATE);
    assert(ts_gw_init(&gw, 1, &io, &fit, &enr, NULL) == TS_GW_ERR_STATE);
    assert(ts_gw_init(&gw, 1, NULL, &fit, &enr, mock_ns_check) == TS_GW_ERR_STATE);
    mock_nv_boot = 0;
    mock_fail_mode = 1;
    assert(ts_gw_init(&gw, 1, &io, &fit, &enr, mock_ns_check) == TS_GW_ERR_STATE);
    assert(mock_alarm_state == 1 && gw.capture.ready == 0);
    mock_fail_mode = 0;

    /* Valid init (boot = 1) */
    assert(ts_gw_init(&gw, 1, &io, &fit, &enr, mock_ns_check) == TS_GW_OK);
    assert(gw.capture.boot == 1 && gw.capture.next_sequence == 0);
    assert(ts_gw_pending_length(&gw) == 0);
    assert(ts_gw_copy_frame(&gw, ns_buf, 512, ns_len) == TS_GW_ERR_NO_FRAME);

    /* Busy guard */
    gw.busy = 1;
    assert(ts_gw_run_probe(&gw, 500000, 96) == TS_GW_ERR_BUSY);
    assert(ts_gw_copy_frame(&gw, ns_buf, 512, ns_len) == TS_GW_ERR_BUSY);
    gw.busy = 0;

    /* Failed acquire and failed tag release 0 bytes and keep sequence unchanged */
    mock_fail_mode = 3;
    assert(ts_gw_run_probe(&gw, 500000, 96) == TS_GW_ERR_CAPTURE);
    assert(mock_alarm_state == 1 && gw.capture.next_sequence == 0 && ts_gw_pending_length(&gw) == 0);
    assert(ts_gw_copy_frame(&gw, ns_buf, 512, ns_len) == TS_GW_ERR_NO_FRAME && *ns_len == 0);

    mock_fail_mode = 4;
    assert(ts_gw_run_probe(&gw, 500000, 96) == TS_GW_ERR_CAPTURE);
    assert(mock_alarm_state == 1 && gw.capture.next_sequence == 0 && ts_gw_pending_length(&gw) == 0);
    for (size_t i = 0; i < sizeof gw.last_frame; ++i) assert(gw.last_frame[i] == 0);
    mock_fail_mode = 0;

    /* Successful probe */
    assert(ts_gw_run_probe(&gw, 500000, 96) == TS_GW_OK);
    assert(gw.capture.next_sequence == 1);
    size_t expected_len = TS_HEADER_SIZE + 96u * 4u + TS_TAG_SIZE;
    assert(ts_gw_pending_length(&gw) == expected_len);

    /* Reject Secure/invalid/misaligned/overlapping/wraparound NS pointers */
    size_t sec_len = 999;
    size_t *misaligned_len = (size_t *)(void *)(ns_arena + 601);
    assert(ts_gw_copy_frame(&gw, ns_buf, 512, NULL) == TS_GW_ERR_BAD_PTR);
    assert(ts_gw_copy_frame(&gw, ns_buf, 512, misaligned_len) == TS_GW_ERR_BAD_PTR);
    assert(ts_gw_copy_frame(&gw, ns_buf, 512, &sec_len) == TS_GW_ERR_BAD_PTR && sec_len == 999);
    assert(ts_gw_copy_frame(&gw, sec_arena, 512, ns_len) == TS_GW_ERR_BAD_PTR && *ns_len == 0);
    assert(ts_gw_copy_frame(&gw, NULL, 512, ns_len) == TS_GW_ERR_BAD_PTR);
    assert(ts_gw_copy_frame(&gw, ns_arena + 900, 200, ns_len) == TS_GW_ERR_BAD_PTR);
    assert(ts_gw_copy_frame(&gw, ns_buf, SIZE_MAX, ns_len) == TS_GW_ERR_BAD_PTR);

    /* Undersized NS buffer preserves pending frame for retry */
    assert(ts_gw_copy_frame(&gw, ns_buf, 100, ns_len) == TS_GW_ERR_CAPACITY && *ns_len == 0);
    assert(ts_gw_pending_length(&gw) == expected_len);

    /* Valid copy succeeds, matches HMAC, and scrubs Secure staging buffer */
    assert(ts_gw_copy_frame(&gw, ns_buf, 512, ns_len) == TS_GW_OK);
    assert(*ns_len == expected_len);
    assert((ns_buf[5] & TS_SYNTHETIC) == 0);
    uint8_t check_mac[TS_SHA256_SIZE];
    ts_hmac_sha256(FIXTURE_KEY, sizeof FIXTURE_KEY, ns_buf, expected_len - TS_TAG_SIZE, check_mac);
    assert(ts_ct_equal(check_mac, ns_buf + expected_len - TS_TAG_SIZE, TS_TAG_SIZE) == 1);
    for (size_t i = 0; i < sizeof gw.last_frame; ++i) assert(gw.last_frame[i] == 0);
    assert(ts_gw_copy_frame(&gw, ns_buf, 512, ns_len) == TS_GW_ERR_NO_FRAME);

    /* Simulated reboot increments persistent boot counter and resets sequence; exhaustion fails closed */
    assert(ts_gw_init(&gw, 1, &io, &fit, &enr, mock_ns_check) == TS_GW_OK);
    assert(gw.capture.boot == 2 && gw.capture.next_sequence == 0);
    mock_nv_boot = UINT32_MAX;
    assert(ts_gw_init(&gw, 1, &io, &fit, &enr, mock_ns_check) == TS_GW_ERR_STATE);
    assert(mock_alarm_state == 1 && gw.capture.ready == 0);
}

int main(int argc, char **argv) {
    test_sha256_and_ct_equal();
    test_rfc4231();
    test_gateway_and_reference(argc >= 2 ? argv[1] : NULL);
    return 0;
}
