#ifndef SECURE_METADATA_V2_SRAM_H
#define SECURE_METADATA_V2_SRAM_H

#include "secure_recovery_metadata_v2.h"

#define THERMOSEAL_METADATA_V2_BODY_WORDS (15U)

typedef struct
{
    uint32_t body[THERMOSEAL_METADATA_V2_BODY_WORDS];
    uint32_t commit;
} thermoseal_metadata_v2_sram_t;

/* Accessors for the future Secure retained Metadata V2 slot. The caller
 * supplies a private snapshot separate from the region and serializes
 * publication with capture. A failed read clears the output snapshot.
 */
bool thermoseal_metadata_v2_sram_read(const volatile thermoseal_metadata_v2_sram_t * region,
                                     thermoseal_metadata_v2_t * snapshot);

/* Caller validates the lifecycle and transition, and keeps capture disarmed
 * until publication and readback have both completed successfully. */
bool thermoseal_metadata_v2_sram_publish(volatile thermoseal_metadata_v2_sram_t * region,
                                        const thermoseal_metadata_v2_t * snapshot);

#endif
