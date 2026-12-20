#ifndef SECURE_JOURNAL_STORAGE_H
#define SECURE_JOURNAL_STORAGE_H

#include <stdbool.h>
#include <stdint.h>

#define THERMOSEAL_JOURNAL_IMAGE_SIZE (128U)

typedef struct
{
    uint8_t bytes[THERMOSEAL_JOURNAL_IMAGE_SIZE];
} thermoseal_journal_image_t;

typedef enum
{
    THERMOSEAL_JOURNAL_OK = 0,
    THERMOSEAL_JOURNAL_UNAVAILABLE,
    THERMOSEAL_JOURNAL_IO_ERROR,
    THERMOSEAL_JOURNAL_CONFLICT,
    THERMOSEAL_JOURNAL_INVALID_ARGUMENT,
    THERMOSEAL_JOURNAL_EVENT_OUTSTANDING,
    THERMOSEAL_JOURNAL_EXHAUSTED,
    THERMOSEAL_JOURNAL_RECONCILE
} thermoseal_journal_status_t;

/* Normal Secure execution only. Serialize with every user of g_flash0.
 * Journal V2 uses little-endian fields and the full local MCU identifier. A successful read
 * establishes storage consistency. Authorization belongs to the caller.
 * No committed copy, ambiguous history, or incompatible data is unavailable.
 */
thermoseal_journal_status_t thermoseal_journal_read_latest(thermoseal_journal_image_t * image);

/* Assemble the generation-1, event-ID-zero candidate in Secure RAM.
 * This formatter neither inspects nor mutates Data Flash. A separately
 * authorized one-time commissioning procedure owns the first commit.
 */
thermoseal_journal_status_t thermoseal_journal_make_genesis(thermoseal_journal_image_t * image);

/* The Secure caller owns the candidate and keeps it stable during the call.
 * Replace the older or uncommitted copy. Recheck the expected generation
 * inside the transaction and verify the new committed image before returning.
 * An I/O error can leave a durable commit. Re-read before retrying.
 */
thermoseal_journal_status_t thermoseal_journal_replace(
    uint64_t expected_generation,
    const thermoseal_journal_image_t * candidate);

/* Serialize the full read/commit/reread operation. The output remains zero
 * until a newly selected reserved image has been read back exactly.
 */
thermoseal_journal_status_t thermoseal_journal_reserve_next(uint64_t * event_id);


/* Read-only Secure thread-mode check. Serialize with every user of g_flash0.
 * Success identifies the currently reserved event. It grants no authority.
 */
bool thermoseal_journal_reserved_event_matches(uint64_t event_id);

/* Serialize the full read/commit/reread transition from RESERVED to CONSUMED
 * for the specified event and action before any recovery action executes.
 */
thermoseal_journal_status_t thermoseal_journal_consume_reserved(uint64_t event_id, uint32_t action_id);
#endif
