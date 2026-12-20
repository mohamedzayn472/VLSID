#ifndef THERMOSEAL_SECURE_RECOVERY_CONSUME_H
#define THERMOSEAL_SECURE_RECOVERY_CONSUME_H

#include "secure_recovery.h"
#include "secure_journal_flash_port.h"
#include <stdbool.h>
#include <stdint.h>

/*
 * ThermoSeal Role F - 7E Controlled Durable Event Consumption
 *
 * Internal Secure-only execution gate.
 * Independent of Issue #8 / PR #14 measurement authentication.
 * A valid association alone never authorizes recovery execution.
 */

typedef enum
{
    THERMOSEAL_ACTION_NONE = 0U,
    THERMOSEAL_ACTION_CLEAR_LATCH = 1U,
    THERMOSEAL_ACTION_SAFE_RESTART = 2U
} thermoseal_recovery_action_t;

typedef enum
{
    THERMOSEAL_CONSUME_EXECUTED = 0,
    THERMOSEAL_CONSUME_DENY_INVALID_ARGUMENT,
    THERMOSEAL_CONSUME_DENY_PRECHECK,
    THERMOSEAL_CONSUME_DENY_ASSOCIATION,
    THERMOSEAL_CONSUME_DENY_AUTHORIZATION,
    THERMOSEAL_CONSUME_DENY_DUPLICATE_OR_STATE,
    THERMOSEAL_CONSUME_DENY_STORAGE_UNAVAILABLE,
    THERMOSEAL_CONSUME_RECONCILE_UNCERTAIN
} thermoseal_recovery_consume_status_t;

#define THERMOSEAL_RECOVERY_GRANT_VERSION (1U)

typedef struct
{
    uint32_t version;
    uint32_t action_id;
    uint64_t event_id;
    uint64_t grant_nonce;
    uint32_t retained_record_crc32;
    uint32_t reserved;
    uint8_t device_id[JOURNAL_DEVICE_ID_BYTES];
    uint8_t auth_tag[32];
} thermoseal_recovery_auth_grant_t;

_Static_assert(sizeof(thermoseal_recovery_auth_grant_t) == 80U, "Unexpected recovery grant size");

typedef void (*thermoseal_recovery_action_fn_t)(uint64_t event_id, uint32_t action_id, void * ctx);

/* External/production explicit action authorization verifier.
 * Target builds without a production provider fail closed (return false).
 */
bool thermoseal_recovery_verify_action_auth(
    const thermoseal_recovery_auth_grant_t * grant,
    uint64_t expected_event_id,
    uint32_t expected_action_id,
    uint32_t expected_record_crc32,
    const thermoseal_journal_device_id_t * expected_device_id);

/* Secure thread mode only. Verifies all prerequisites, warm association,
 * local-device explicit event+action authorization, and durably consumes the
 * reserved event BEFORE releasing action_fn.
 */
thermoseal_recovery_consume_status_t thermoseal_recovery_consume_and_execute(
    const thermoseal_recovery_context_t * context,
    uint64_t event_id,
    uint32_t retained_record_crc32,
    uint32_t action_id,
    const thermoseal_recovery_auth_grant_t * auth_grant,
    thermoseal_recovery_action_fn_t action_fn,
    void * action_ctx);

#endif
