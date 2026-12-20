#ifndef _RA_TZ_SECURE
#error "Recovery metadata belongs in Secure firmware"
#endif

#include "secure_recovery.h"
#include "secure_capture_prepare.h"
#include "hal_data.h"

#define RECOVERY_BOOT_COLD           (1U)
#define RECOVERY_BOOT_WARM           (2U)
#define RECOVERY_LIFECYCLE_CLEARED   (1U)
#define RECOVERY_LIFECYCLE_PRESERVED (2U)

__attribute__((used, section(".thermoseal_recovery_metadata"), aligned(8)))
static volatile thermoseal_metadata_v2_sram_t g_thermoseal_recovery_metadata_reservation;

volatile uint32_t g_recovery_metadata_lifecycle_result;
volatile uint32_t g_recovery_metadata_bind_result;

static bool g_metadata_lifecycle_attempted;
static bool g_metadata_cold_ready;
static bool g_metadata_warm_ready;
static volatile uint32_t g_capture_armed;
_Static_assert(__atomic_always_lock_free(sizeof(g_capture_armed), 0), "Capture latch requires lock-free word access");

extern volatile uint32_t g_boot_classification;
extern volatile uint32_t g_retained_lifecycle_state;

uint32_t thermoseal_recovery_metadata_cold_init(void)
{
    if (g_metadata_lifecycle_attempted ||
        (RECOVERY_BOOT_COLD != g_boot_classification) ||
        (RECOVERY_LIFECYCLE_CLEARED != g_retained_lifecycle_state))
    {
        return 0U;
    }

    g_metadata_lifecycle_attempted = true;
    thermoseal_metadata_v2_t snapshot;
    g_metadata_cold_ready = thermoseal_metadata_v2_init(&snapshot) &&
        thermoseal_metadata_v2_sram_publish(&g_thermoseal_recovery_metadata_reservation, &snapshot);
    g_recovery_metadata_lifecycle_result = g_metadata_cold_ready ? 1U : 0U;
    return g_recovery_metadata_lifecycle_result;
}

uint32_t thermoseal_recovery_metadata_warm_validate(void)
{
    if (g_metadata_lifecycle_attempted ||
        (RECOVERY_BOOT_WARM != g_boot_classification) ||
        (RECOVERY_LIFECYCLE_PRESERVED != g_retained_lifecycle_state))
    {
        return 0U;
    }

    g_metadata_lifecycle_attempted = true;
    thermoseal_metadata_v2_t snapshot;
    g_metadata_warm_ready =
        thermoseal_metadata_v2_sram_read(&g_thermoseal_recovery_metadata_reservation, &snapshot);
    g_recovery_metadata_lifecycle_result = g_metadata_warm_ready ? 1U : 0U;
    return g_recovery_metadata_lifecycle_result;
}

uint64_t thermoseal_recovery_bound_event_id(uint32_t retained_record_crc32)
{
    if ((0U != __get_IPSR()) || !g_metadata_warm_ready)
    {
        return 0U;
    }

    thermoseal_metadata_v2_t snapshot;
    if (!thermoseal_metadata_v2_sram_read(&g_thermoseal_recovery_metadata_reservation, &snapshot) ||
        (THERMOSEAL_METADATA_V2_RECORD_BOUND != snapshot.state) ||
        (retained_record_crc32 != snapshot.retained_record_crc32))
    {
        return 0U;
    }

    const uint64_t event_id = ((uint64_t) snapshot.event_id_high << 32U) | snapshot.event_id_low;
    return thermoseal_journal_reserved_event_matches(event_id) ? event_id : 0U;
}

bool thermoseal_recovery_metadata_record_matches(uint32_t retained_record_crc32)
{
    return 0U != thermoseal_recovery_bound_event_id(retained_record_crc32);
}


thermoseal_journal_status_t thermoseal_recovery_arm_capture(void)
{
    if (!g_metadata_cold_ready)
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }

    thermoseal_journal_status_t status =
        thermoseal_capture_prepare(&g_thermoseal_recovery_metadata_reservation);
    if (THERMOSEAL_JOURNAL_OK == status)
    {
        __atomic_store_n(&g_capture_armed, 1U, __ATOMIC_RELEASE);
    }
    return status;
}

bool thermoseal_recovery_take_capture(uint64_t * event_id)
{
    if (1U != __atomic_exchange_n(&g_capture_armed, 0U, __ATOMIC_ACQUIRE))
    {
        return false;
    }

    thermoseal_metadata_v2_t snapshot;
    if (!thermoseal_metadata_v2_sram_read(&g_thermoseal_recovery_metadata_reservation, &snapshot) ||
        (THERMOSEAL_METADATA_V2_EVENT_RESERVED != snapshot.state))
    {
        return false;
    }

    *event_id = ((uint64_t) snapshot.event_id_high << 32U) | snapshot.event_id_low;
    return true;
}

uint32_t thermoseal_recovery_metadata_bind_record(uint64_t event_id, uint32_t retained_record_crc32)
{
    thermoseal_metadata_v2_t snapshot;
    const bool bound =
        thermoseal_metadata_v2_sram_read(&g_thermoseal_recovery_metadata_reservation, &snapshot) &&
        thermoseal_metadata_v2_bind(&snapshot, event_id, retained_record_crc32) &&
        thermoseal_metadata_v2_sram_publish(&g_thermoseal_recovery_metadata_reservation, &snapshot);
    g_recovery_metadata_bind_result = bound ? 1U : 0U;
    return g_recovery_metadata_bind_result;
}

/*
 * =========================================================
 * F08.10E.7C.3A - Recovery prerequisite evaluation
 *
 * Pure evaluation.
 * No authorization.
 * No recovery dispatch.
 * =========================================================
 */

thermoseal_recovery_status_t
thermoseal_recovery_precheck(
    const thermoseal_recovery_context_t *context)
{
    if (NULL == context)
    {
        return THERMOSEAL_RECOVERY_DENY_NULL;
    }

    if (1U != context->boot_valid)
    {
        return THERMOSEAL_RECOVERY_DENY_BOOT;
    }

    if (1U != context->lifecycle_valid)
    {
        return THERMOSEAL_RECOVERY_DENY_LIFECYCLE;
    }

    if (1U != context->record_valid)
    {
        return THERMOSEAL_RECOVERY_DENY_RECORD;
    }

    if (1U != context->association_valid)
    {
        return THERMOSEAL_RECOVERY_DENY_ASSOCIATION;
    }

    if (1U != context->policy_approved)
    {
        return THERMOSEAL_RECOVERY_DENY_POLICY;
    }

    if (1U != context->fault_eligible)
    {
        return THERMOSEAL_RECOVERY_DENY_FAULT;
    }

    if (1U != context->safety_verified)
    {
        return THERMOSEAL_RECOVERY_DENY_SAFETY;
    }

    if (1U != context->freshness_ready)
    {
        return THERMOSEAL_RECOVERY_DENY_FRESHNESS;
    }

    if (1U != context->auth_provider_ready)
    {
        return THERMOSEAL_RECOVERY_DENY_AUTH_PROVIDER;
    }

    if (1U != context->durable_store_ready)
    {
        return THERMOSEAL_RECOVERY_DENY_STORAGE;
    }

    return THERMOSEAL_RECOVERY_READY_FOR_VERIFICATION;
}
