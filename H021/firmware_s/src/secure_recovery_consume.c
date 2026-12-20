#ifndef _RA_TZ_SECURE
#error "Controlled recovery consumption belongs in Secure firmware"
#endif

#include "secure_recovery_consume.h"
#include "hal_data.h"
#include <string.h>

static bool action_is_supported(uint32_t action_id)
{
    return (THERMOSEAL_ACTION_CLEAR_LATCH == action_id) ||
           (THERMOSEAL_ACTION_SAFE_RESTART == action_id);
}

static bool grant_matches_request(
    const thermoseal_recovery_auth_grant_t * grant,
    uint64_t event_id,
    uint32_t action_id,
    uint32_t retained_record_crc32,
    const thermoseal_journal_device_id_t * device_id)
{
    return (grant->event_id == event_id) &&
           (grant->action_id == action_id) &&
           (grant->retained_record_crc32 == retained_record_crc32) &&
           (0 == memcmp(grant->device_id, device_id->bytes, sizeof(grant->device_id)));
}

thermoseal_recovery_consume_status_t thermoseal_recovery_consume_and_execute(
    const thermoseal_recovery_context_t * context,
    uint64_t event_id,
    uint32_t retained_record_crc32,
    uint32_t action_id,
    const thermoseal_recovery_auth_grant_t * auth_grant,
    thermoseal_recovery_action_fn_t action_fn,
    void * action_ctx)
{
    if ((0U != __get_IPSR()) || (NULL == context) || (0U == event_id) ||
        !action_is_supported(action_id) || (NULL == action_fn))
    {
        return THERMOSEAL_CONSUME_DENY_INVALID_ARGUMENT;
    }

    if (THERMOSEAL_RECOVERY_READY_FOR_VERIFICATION != thermoseal_recovery_precheck(context))
    {
        return THERMOSEAL_CONSUME_DENY_PRECHECK;
    }

    if (!thermoseal_recovery_metadata_record_matches(retained_record_crc32) ||
        !thermoseal_journal_reserved_event_matches(event_id))
    {
        return THERMOSEAL_CONSUME_DENY_ASSOCIATION;
    }

    if (NULL == auth_grant)
    {
        return THERMOSEAL_CONSUME_DENY_AUTHORIZATION;
    }

    thermoseal_journal_device_id_t device_id;
    if (!thermoseal_journal_flash_device_id(&device_id))
    {
        return THERMOSEAL_CONSUME_DENY_STORAGE_UNAVAILABLE;
    }

    if (!grant_matches_request(auth_grant, event_id, action_id, retained_record_crc32, &device_id) ||
        !thermoseal_recovery_verify_action_auth(
            auth_grant, event_id, action_id, retained_record_crc32, &device_id))
    {
        return THERMOSEAL_CONSUME_DENY_AUTHORIZATION;
    }

    const thermoseal_journal_status_t consume_status =
        thermoseal_journal_consume_reserved(event_id, action_id);
    switch (consume_status)
    {
        case THERMOSEAL_JOURNAL_OK:
            /* Durable consumption succeeded before releasing the recovery action. */
            action_fn(event_id, action_id, action_ctx);
            return THERMOSEAL_CONSUME_EXECUTED;

        case THERMOSEAL_JOURNAL_CONFLICT:
            return THERMOSEAL_CONSUME_DENY_DUPLICATE_OR_STATE;

        case THERMOSEAL_JOURNAL_UNAVAILABLE:
            return THERMOSEAL_CONSUME_DENY_STORAGE_UNAVAILABLE;

        case THERMOSEAL_JOURNAL_RECONCILE:
        case THERMOSEAL_JOURNAL_IO_ERROR:
        case THERMOSEAL_JOURNAL_EXHAUSTED:
        case THERMOSEAL_JOURNAL_INVALID_ARGUMENT:
        default:
            return THERMOSEAL_CONSUME_RECONCILE_UNCERTAIN;
    }
}
