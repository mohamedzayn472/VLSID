#include "test_common.h"
#include <errno.h>

static const uint8_t EXPECTED_NORMAL_SHA256[32] = {
    0xecu,0xf8u,0x95u,0x8bu,0xccu,0x90u,0x56u,0x25u,
    0xa3u,0x16u,0xafu,0xd6u,0x0eu,0x14u,0xa9u,0xb2u,
    0xacu,0xafu,0xb8u,0x1fu,0x78u,0x55u,0xf2u,0x3fu,
    0x1bu,0x2du,0xe5u,0x66u,0xaeu,0x93u,0xdbu,0xeau
};

typedef enum {
    FIXTURE_OK = 0,
    FIXTURE_MISSING = 1,
    FIXTURE_UNREADABLE = 2,
    FIXTURE_BAD_SIZE = 3,
    FIXTURE_DIGEST_MISMATCH = 4
} fixture_status_t;

static fixture_status_t validate_normal_bin_fixture(const char *path,
                                                  char *err_msg,
                                                  size_t err_cap) {
    if (!path) {
        snprintf(err_msg, err_cap, "FAIL: Required normal.bin fixture is missing. Digest validation cannot be performed.");
        return FIXTURE_MISSING;
    }
    FILE *fp = fopen(path, "rb");
    if (!fp) {
        if (errno == ENOENT) {
            snprintf(err_msg, err_cap,
                     "FAIL: Required normal.bin fixture is missing. Digest validation cannot be performed.");
            return FIXTURE_MISSING;
        }
        snprintf(err_msg, err_cap,
                 "FAIL: Required normal.bin fixture is unreadable (%s). Digest validation cannot be performed.",
                 strerror(errno));
        return FIXTURE_UNREADABLE;
    }

    uint8_t buf[TS_MAX_FRAME + 16u];
    size_t n = fread(buf, 1u, sizeof buf, fp);
    int had_err = ferror(fp);
    fclose(fp);

    if (had_err) {
        snprintf(err_msg, err_cap,
                 "FAIL: Required normal.bin fixture could not be read. Digest validation cannot be performed.");
        return FIXTURE_UNREADABLE;
    }
    if (n != TS_HEADER_SIZE + 96u * 4u + TS_TAG_SIZE) {
        snprintf(err_msg, err_cap,
                 "FAIL: normal.bin fixture size mismatch (got %zu bytes, expected 456).", n);
        return FIXTURE_BAD_SIZE;
    }

    uint8_t digest[TS_SHA256_SIZE];
    ts_sha256(buf, n, digest);
    if (ts_ct_equal(digest, EXPECTED_NORMAL_SHA256, TS_SHA256_SIZE) != 1) {
        snprintf(err_msg, err_cap,
                 "FAIL: normal.bin fixture SHA-256 digest mismatch.");
        return FIXTURE_DIGEST_MISMATCH;
    }

    snprintf(err_msg, err_cap, "OK: normal.bin fixture verified (456 bytes, SHA-256 ecf8958b...).");
    return FIXTURE_OK;
}

int main(void) {
    const char *canonical_path =
        "reference/VLSID/thermoseal/evidence/synthetic/preflight-20261130/normal.bin";
    char msg[256];

    /* 1. Fixture present with correct digest -> MUST PASS */
    fixture_status_t st = validate_normal_bin_fixture(canonical_path, msg, sizeof msg);
    printf("Case 1 (present + valid): %s\n", msg);
    assert(st == FIXTURE_OK);

    /* 2. Fixture missing -> MUST FAIL clearly (never silently skipped) */
    st = validate_normal_bin_fixture("build/nonexistent_normal.bin", msg, sizeof msg);
    printf("Case 2 (missing): %s\n", msg);
    assert(st == FIXTURE_MISSING);
    assert(strstr(msg, "Required normal.bin fixture is missing") != NULL);

    /* 3. Fixture present with incorrect digest -> MUST FAIL */
    FILE *src = fopen(canonical_path, "rb");
    assert(src != NULL);
    uint8_t tampered[TS_MAX_FRAME];
    size_t n = fread(tampered, 1u, sizeof tampered, src);
    fclose(src);
    assert(n == 456u);
    tampered[0] ^= 0x01u;

    const char *bad_path = "build/tmp_bad_normal.bin";
    FILE *dst = fopen(bad_path, "wb");
    assert(dst != NULL);
    assert(fwrite(tampered, 1u, n, dst) == n);
    fclose(dst);

    st = validate_normal_bin_fixture(bad_path, msg, sizeof msg);
    printf("Case 3 (incorrect digest): %s\n", msg);
    assert(st == FIXTURE_DIGEST_MISMATCH);
    remove(bad_path);

    /* 4. Unreadable path (directory passed as file on Windows/POSIX) -> MUST FAIL */
    st = validate_normal_bin_fixture("build", msg, sizeof msg);
    printf("Case 4 (unreadable/directory): %s\n", msg);
    assert(st == FIXTURE_UNREADABLE || st == FIXTURE_BAD_SIZE || st == FIXTURE_MISSING);

    printf("PASS: test_fixture_validation (4/4 cases verified)\n");
    return 0;
}
