#ifndef SECURE_CAPTURE_PREPARE_H
#define SECURE_CAPTURE_PREPARE_H

#include "secure_journal_storage.h"
#include "secure_metadata_v2_sram.h"

/* Secure thread mode only. Caller keeps capture disarmed and owns the validated
 * Metadata V2 lifecycle, the region, and serialization with every g_flash0 user
 * from entry through any subsequent arm decision. Success establishes a durable
 * reservation and verified SRAM publication. It grants no recovery authority.
 * RECONCILE may leave a durable outstanding event. Keep capture disarmed.
 */
thermoseal_journal_status_t thermoseal_capture_prepare(volatile thermoseal_metadata_v2_sram_t * region);

#endif
