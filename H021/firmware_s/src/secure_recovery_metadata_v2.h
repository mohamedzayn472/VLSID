#ifndef SECURE_RECOVERY_METADATA_V2_H
#define SECURE_RECOVERY_METADATA_V2_H

#include <stdbool.h>
#include <stdint.h>

#define THERMOSEAL_METADATA_V2_COMMIT (0x4154454DU)

typedef enum
{
    THERMOSEAL_METADATA_V2_INVALID = 0,
    THERMOSEAL_METADATA_V2_UNBOUND = 1,
    THERMOSEAL_METADATA_V2_RECORD_BOUND = 2,
    THERMOSEAL_METADATA_V2_EVENT_RESERVED = 3
} thermoseal_metadata_v2_state_t;

typedef struct
{
    uint32_t magic;
    uint32_t version;
    uint32_t size;
    uint32_t state;
    uint32_t retained_record_crc32;
    uint32_t boot_classification;
    uint32_t lifecycle_state;
    uint32_t policy_version;
    uint32_t event_id_low;
    uint32_t event_id_high;
    uint32_t reserved[4];
    uint32_t crc32;
    uint32_t commit;
} thermoseal_metadata_v2_t;

/* Pure operations on private RAM snapshots. The caller owns the
 * retained-SRAM publication protocol and checks trusted boot/lifecycle state.
 * CRC32 and a matching event ID establish association only.
 */
bool thermoseal_metadata_v2_init(thermoseal_metadata_v2_t * snapshot);
thermoseal_metadata_v2_state_t thermoseal_metadata_v2_validate(const thermoseal_metadata_v2_t * snapshot);

/* The caller must already have committed and verified this event ID in the
 * Secure journal, with no other outstanding event, before staging the ID.
 */
bool thermoseal_metadata_v2_reserve(thermoseal_metadata_v2_t * snapshot, uint64_t event_id);

/* The caller passes the validated CRC from the committed retained V1 record. */
bool thermoseal_metadata_v2_bind(thermoseal_metadata_v2_t * snapshot, uint64_t event_id,
                                uint32_t retained_record_crc32);
bool thermoseal_metadata_v2_matches(const thermoseal_metadata_v2_t * snapshot, uint64_t event_id,
                                   uint32_t retained_record_crc32);

#endif
