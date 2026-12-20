
#ifndef THERMOSEAL_SECURE_RECOVERY_H
#define THERMOSEAL_SECURE_RECOVERY_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "secure_journal_storage.h"

/*
 * ThermoSeal Role F
 * F08.10E.7C.3A - Recovery policy foundation.
 *
 * Internal Secure application interface.
 * No Non-Secure Callable gateway.
 * No recovery authorization or execution.
 */


/* =========================================================
 * RECOVERY PREREQUISITE STATUS
 * ========================================================= */

typedef enum
{
    THERMOSEAL_RECOVERY_DENY_NULL = 0,

    THERMOSEAL_RECOVERY_DENY_BOOT,
    THERMOSEAL_RECOVERY_DENY_LIFECYCLE,
    THERMOSEAL_RECOVERY_DENY_RECORD,
    THERMOSEAL_RECOVERY_DENY_ASSOCIATION,
    THERMOSEAL_RECOVERY_DENY_POLICY,
    THERMOSEAL_RECOVERY_DENY_FAULT,
    THERMOSEAL_RECOVERY_DENY_SAFETY,
    THERMOSEAL_RECOVERY_DENY_FRESHNESS,
    THERMOSEAL_RECOVERY_DENY_AUTH_PROVIDER,
    THERMOSEAL_RECOVERY_DENY_STORAGE,

    /*
     * Prerequisites satisfied.
     * NOT an authorization to execute recovery.
     */
    THERMOSEAL_RECOVERY_READY_FOR_VERIFICATION

} thermoseal_recovery_status_t;


/* =========================================================
 * INTERNAL SECURE RECOVERY CONTEXT
 * ========================================================= */

/*
 * Internal Secure-only prerequisite context.
 *
 * Missing or noncanonical values deny progression.
 * Non-Secure input must never populate these fields directly.
 */

typedef struct
{
    uint32_t boot_valid;
    uint32_t lifecycle_valid;
    uint32_t record_valid;
    uint32_t association_valid;
    uint32_t policy_approved;
    uint32_t fault_eligible;
    uint32_t safety_verified;
    uint32_t freshness_ready;
    uint32_t auth_provider_ready;
    uint32_t durable_store_ready;

} thermoseal_recovery_context_t;


/* =========================================================
 * RECOVERY PREREQUISITE EVALUATION
 * ========================================================= */

/*
 * Pure prerequisite evaluation.
 *
 * No state changes.
 * No authentication.
 * No persistent storage operations.
 * No hardware operations.
 * No recovery dispatch.
 */

thermoseal_recovery_status_t
thermoseal_recovery_precheck(
    const thermoseal_recovery_context_t *context);


/* =========================================================
 * TRUSTED STARTUP CONTEXT
 * ========================================================= */

/*
 * Collect trusted startup prerequisites.
 *
 * Secure thread-mode use after C runtime and lifecycle
 * initialization only.
 *
 * Does not directly read retained SRAM.
 * Unavailable prerequisites remain zero.
 */

void thermoseal_recovery_startup_context(
    thermoseal_recovery_context_t *context);


/* =========================================================
 * TRUSTED RETAINED RECORD VALIDATION
 * ========================================================= */

/*
 * Evaluate an initialized, stable, native V1 retained-record
 * snapshot in ordinary Secure RAM.
 *
 * Never pass a Non-Secure pointer or raw retained SRAM address.
 *
 * Structural validity does not establish freshness,
 * authentication, event association or recovery authorization.
 */

void thermoseal_recovery_record_context(
    thermoseal_recovery_context_t *context,
    const void *snapshot,
    size_t snapshot_size);


/* The existing retained startup policy selects cold initialization or
 * warm validation. Warm validation never changes retained bytes. */
uint32_t thermoseal_recovery_metadata_cold_init(void);
uint32_t thermoseal_recovery_metadata_warm_validate(void);

/* Thread-mode association check against warm metadata and the selected
 * journal reservation. The caller supplies the validated record CRC. */
bool thermoseal_recovery_metadata_record_matches(uint32_t retained_record_crc32);
uint64_t thermoseal_recovery_bound_event_id(uint32_t retained_record_crc32);

/* Secure thread mode after cold initialization. Serialize with other Flash
 * users. Only a verified journal reservation and SRAM publication arm capture. */
thermoseal_journal_status_t thermoseal_recovery_arm_capture(void);

/* Secure fault path only. A successful take returns the reserved event ID.
 * Bind after publishing the V1 record. Both operations are SRAM-only. */
bool thermoseal_recovery_take_capture(uint64_t * event_id);
uint32_t thermoseal_recovery_metadata_bind_record(uint64_t event_id, uint32_t retained_record_crc32);

/* =========================================================
 * RECOVERY METADATA DIAGNOSTICS
 * ========================================================= */

/* 1 = successful lifecycle operation, 0 = failure. */

extern volatile uint32_t g_recovery_metadata_lifecycle_result;

/* 1 = successful record association, 0 = failure. */

extern volatile uint32_t g_recovery_metadata_bind_result;


#endif
