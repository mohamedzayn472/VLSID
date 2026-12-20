#ifndef _RA_TZ_SECURE
#error "Metadata V2 retained SRAM access is Secure-only"
#endif

#include "secure_metadata_v2_sram.h"
#include "hal_data.h"
#include <stddef.h>
#include <string.h>

_Static_assert(sizeof(thermoseal_metadata_v2_sram_t) == 64U, "Metadata V2 SRAM size changed");
_Static_assert(offsetof(thermoseal_metadata_v2_sram_t, commit) == 0x3CU, "Metadata V2 SRAM commit offset changed");
_Static_assert(offsetof(thermoseal_metadata_v2_t, commit) == offsetof(thermoseal_metadata_v2_sram_t, commit),
               "Snapshot and SRAM slot disagree");

static uint32_t snapshot_word(const thermoseal_metadata_v2_t * snapshot, unsigned int index)
{
    uint32_t word;
    memcpy(&word, (const uint8_t *) snapshot + index * sizeof(word), sizeof(word));
    return word;
}

static bool committed(const volatile thermoseal_metadata_v2_sram_t * region)
{
    return THERMOSEAL_METADATA_V2_COMMIT == region->commit;
}

bool thermoseal_metadata_v2_sram_read(const volatile thermoseal_metadata_v2_sram_t * region,
                                     thermoseal_metadata_v2_t * snapshot)
{
    if (NULL == snapshot)
    {
        return false;
    }

    if ((NULL != region) && committed(region))
    {
        __DSB();
        for (unsigned int i = 0U; i < THERMOSEAL_METADATA_V2_BODY_WORDS; ++i)
        {
            uint32_t word = region->body[i];
            memcpy((uint8_t *) snapshot + i * sizeof(word), &word, sizeof(word));
        }
        __DSB();
        snapshot->commit = region->commit;
        if (THERMOSEAL_METADATA_V2_INVALID != thermoseal_metadata_v2_validate(snapshot))
        {
            return true;
        }
    }

    memset(snapshot, 0, sizeof(*snapshot));
    return false;
}

static bool exact_readback(const volatile thermoseal_metadata_v2_sram_t * region,
                           const thermoseal_metadata_v2_t * snapshot)
{
    if (!committed(region))
    {
        return false;
    }
    __DSB();
    for (unsigned int i = 0U; i < THERMOSEAL_METADATA_V2_BODY_WORDS; ++i)
    {
        if (region->body[i] != snapshot_word(snapshot, i))
        {
            return false;
        }
    }
    __DSB();
    return committed(region);
}

bool thermoseal_metadata_v2_sram_publish(volatile thermoseal_metadata_v2_sram_t * region,
                                        const thermoseal_metadata_v2_t * snapshot)
{
    if ((NULL == region) || (THERMOSEAL_METADATA_V2_INVALID == thermoseal_metadata_v2_validate(snapshot)))
    {
        return false;
    }

    region->commit = 0U;
    __DSB();
    for (unsigned int i = 0U; i < THERMOSEAL_METADATA_V2_BODY_WORDS; ++i)
    {
        region->body[i] = snapshot_word(snapshot, i);
    }
    __DSB();
    region->commit = THERMOSEAL_METADATA_V2_COMMIT;
    __DSB();

    if (exact_readback(region, snapshot))
    {
        return true;
    }

    /* The region remains unreadable to the V2 path after uncertain publication. */
    region->commit = 0U;
    __DSB();
    return false;
}
