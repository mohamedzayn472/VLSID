#ifndef _RA_TZ_SECURE
#error "Recovery authorization provider belongs in Secure firmware"
#endif

#include "secure_recovery_auth_provider.h"
#include <string.h>

/* Distinct domain and key slot from both commissioning and Issue #8 measurement auth. */
#define RECOVERY_DOMAIN_STR "TS-ROLEF-RECOVERY-V1"
#define RECOVERY_DOMAIN_LEN (20U)
#define RECOVERY_MSG_LEN    (RECOVERY_DOMAIN_LEN + 4U + JOURNAL_DEVICE_ID_BYTES + 8U + 4U + 4U + 8U)

static void store_le32_rec(uint8_t * p, uint32_t v)
{
    p[0] = (uint8_t) v;
    p[1] = (uint8_t) (v >> 8U);
    p[2] = (uint8_t) (v >> 16U);
    p[3] = (uint8_t) (v >> 24U);
}

static void store_le64_rec(uint8_t * p, uint64_t v)
{
    store_le32_rec(p, (uint32_t) v);
    store_le32_rec(p + 4U, (uint32_t) (v >> 32U));
}

static void build_recovery_msg(
    uint8_t out_msg[RECOVERY_MSG_LEN],
    uint32_t version,
    const uint8_t device_id[JOURNAL_DEVICE_ID_BYTES],
    uint64_t event_id,
    uint32_t action_id,
    uint32_t retained_record_crc32,
    uint64_t grant_nonce)
{
    size_t off = 0U;
    memcpy(out_msg + off, RECOVERY_DOMAIN_STR, RECOVERY_DOMAIN_LEN);
    off += RECOVERY_DOMAIN_LEN;
    store_le32_rec(out_msg + off, version);
    off += 4U;
    memcpy(out_msg + off, device_id, JOURNAL_DEVICE_ID_BYTES);
    off += JOURNAL_DEVICE_ID_BYTES;
    store_le64_rec(out_msg + off, event_id);
    off += 8U;
    store_le32_rec(out_msg + off, action_id);
    off += 4U;
    store_le32_rec(out_msg + off, retained_record_crc32);
    off += 4U;
    store_le64_rec(out_msg + off, grant_nonce);
}

bool thermoseal_recovery_verify_action_auth(
    const thermoseal_recovery_auth_grant_t * grant,
    uint64_t expected_event_id,
    uint32_t expected_action_id,
    uint32_t expected_record_crc32,
    const thermoseal_journal_device_id_t * expected_device_id)
{
    if ((NULL == grant) || (NULL == expected_device_id) ||
        (THERMOSEAL_RECOVERY_GRANT_VERSION != grant->version) ||
        (0U != grant->reserved) ||
        (0U == expected_event_id) || (0U == grant->grant_nonce) ||
        ((THERMOSEAL_ACTION_CLEAR_LATCH != expected_action_id) &&
         (THERMOSEAL_ACTION_SAFE_RESTART != expected_action_id)))
    {
        return false;
    }

    if ((grant->event_id != expected_event_id) ||
        (grant->action_id != expected_action_id) ||
        (grant->retained_record_crc32 != expected_record_crc32) ||
        !thermoseal_ct_equal(grant->device_id, expected_device_id->bytes, JOURNAL_DEVICE_ID_BYTES))
    {
        return false;
    }

    uint8_t key[THERMOSEAL_SHA256_BYTES];
    if (!thermoseal_key_get_rec(key))
    {
        memset(key, 0, sizeof(key));
        return false;
    }

    uint8_t msg[RECOVERY_MSG_LEN];
    uint8_t expected_mac[THERMOSEAL_SHA256_BYTES];
    build_recovery_msg(
        msg,
        grant->version,
        expected_device_id->bytes,
        expected_event_id,
        expected_action_id,
        expected_record_crc32,
        grant->grant_nonce);
    thermoseal_hmac_sha256(key, sizeof(key), msg, sizeof(msg), expected_mac);
    const bool ok = thermoseal_ct_equal(expected_mac, grant->auth_tag, THERMOSEAL_SHA256_BYTES);

    memset(key, 0, sizeof(key));
    memset(msg, 0, sizeof(msg));
    memset(expected_mac, 0, sizeof(expected_mac));
    return ok;
}
