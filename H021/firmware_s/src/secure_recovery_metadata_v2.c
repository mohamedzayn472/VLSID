#include "secure_recovery_metadata_v2.h"
#include "secure_fault_log.h"
#include <stddef.h>

#define METADATA_MAGIC          (0x314D5254U)
#define METADATA_VERSION        (2U)
#define METADATA_BYTES          (64U)
#define METADATA_POLICY_VERSION (1U)
#define METADATA_COMMIT         (0x4154454DU)
#define BOOT_COLD               (1U)
#define LIFECYCLE_CLEARED       (1U)

_Static_assert(sizeof(thermoseal_metadata_v2_t) == METADATA_BYTES, "Metadata V2 size");
_Static_assert(offsetof(thermoseal_metadata_v2_t, retained_record_crc32) == 0x10U, "Retained CRC offset");
_Static_assert(offsetof(thermoseal_metadata_v2_t, event_id_low) == 0x20U, "Event ID low offset");
_Static_assert(offsetof(thermoseal_metadata_v2_t, event_id_high) == 0x24U, "Event ID high offset");
_Static_assert(offsetof(thermoseal_metadata_v2_t, reserved) == 0x28U, "Reserved offset");
_Static_assert(offsetof(thermoseal_metadata_v2_t, crc32) == 0x38U, "Metadata CRC offset");
_Static_assert(offsetof(thermoseal_metadata_v2_t, commit) == 0x3CU, "Commit offset");

static uint64_t event_id_of(const thermoseal_metadata_v2_t * snapshot)
{
    return ((uint64_t) snapshot->event_id_high << 32U) | (uint64_t) snapshot->event_id_low;
}

static uint32_t crc_of(const thermoseal_metadata_v2_t * snapshot)
{
    return thermoseal_log_crc32(snapshot, offsetof(thermoseal_metadata_v2_t, crc32));
}

bool thermoseal_metadata_v2_init(thermoseal_metadata_v2_t * snapshot)
{
    if (NULL == snapshot)
    {
        return false;
    }

    *snapshot = (thermoseal_metadata_v2_t) {
        .magic = METADATA_MAGIC,
        .version = METADATA_VERSION,
        .size = METADATA_BYTES,
        .state = THERMOSEAL_METADATA_V2_UNBOUND,
        .boot_classification = BOOT_COLD,
        .lifecycle_state = LIFECYCLE_CLEARED,
        .policy_version = METADATA_POLICY_VERSION,
        .commit = METADATA_COMMIT
    };
    snapshot->crc32 = crc_of(snapshot);
    return true;
}

thermoseal_metadata_v2_state_t thermoseal_metadata_v2_validate(const thermoseal_metadata_v2_t * snapshot)
{
    if ((NULL == snapshot) || (METADATA_COMMIT != snapshot->commit) ||
        (METADATA_MAGIC != snapshot->magic) || (METADATA_VERSION != snapshot->version) ||
        (METADATA_BYTES != snapshot->size) || (METADATA_POLICY_VERSION != snapshot->policy_version) ||
        (BOOT_COLD != snapshot->boot_classification) || (LIFECYCLE_CLEARED != snapshot->lifecycle_state) ||
        (crc_of(snapshot) != snapshot->crc32))
    {
        return THERMOSEAL_METADATA_V2_INVALID;
    }

    for (unsigned int i = 0U; i < 4U; ++i)
    {
        if (0U != snapshot->reserved[i])
        {
            return THERMOSEAL_METADATA_V2_INVALID;
        }
    }

    const uint64_t event_id = event_id_of(snapshot);
    switch (snapshot->state)
    {
        case THERMOSEAL_METADATA_V2_UNBOUND:
            if ((0U == event_id) && (0U == snapshot->retained_record_crc32))
            {
                return THERMOSEAL_METADATA_V2_UNBOUND;
            }
            break;
        case THERMOSEAL_METADATA_V2_EVENT_RESERVED:
            if ((0U != event_id) && (0U == snapshot->retained_record_crc32))
            {
                return THERMOSEAL_METADATA_V2_EVENT_RESERVED;
            }
            break;
        case THERMOSEAL_METADATA_V2_RECORD_BOUND:
            if (0U != event_id)
            {
                return THERMOSEAL_METADATA_V2_RECORD_BOUND;
            }
            break;
        default:
            break;
    }
    return THERMOSEAL_METADATA_V2_INVALID;
}

bool thermoseal_metadata_v2_reserve(thermoseal_metadata_v2_t * snapshot, uint64_t event_id)
{
    if ((0U == event_id) || (THERMOSEAL_METADATA_V2_UNBOUND != thermoseal_metadata_v2_validate(snapshot)))
    {
        return false;
    }

    snapshot->event_id_low = (uint32_t) event_id;
    snapshot->event_id_high = (uint32_t) (event_id >> 32U);
    snapshot->state = THERMOSEAL_METADATA_V2_EVENT_RESERVED;
    snapshot->crc32 = crc_of(snapshot);
    return true;
}

bool thermoseal_metadata_v2_bind(thermoseal_metadata_v2_t * snapshot, uint64_t event_id,
                                uint32_t retained_record_crc32)
{
    if ((THERMOSEAL_METADATA_V2_EVENT_RESERVED != thermoseal_metadata_v2_validate(snapshot)) ||
        (event_id != event_id_of(snapshot)))
    {
        return false;
    }

    snapshot->retained_record_crc32 = retained_record_crc32;
    snapshot->state = THERMOSEAL_METADATA_V2_RECORD_BOUND;
    snapshot->crc32 = crc_of(snapshot);
    return true;
}

bool thermoseal_metadata_v2_matches(const thermoseal_metadata_v2_t * snapshot, uint64_t event_id,
                                   uint32_t retained_record_crc32)
{
    return (THERMOSEAL_METADATA_V2_RECORD_BOUND == thermoseal_metadata_v2_validate(snapshot)) &&
           (event_id == event_id_of(snapshot)) && (retained_record_crc32 == snapshot->retained_record_crc32);
}
