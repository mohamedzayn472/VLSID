#ifndef SECURE_EVENT_RESERVATION_H
#define SECURE_EVENT_RESERVATION_H

#include "secure_journal_storage.h"
#include "secure_recovery_metadata_v2.h"

/* Normal Secure execution only. The caller validates the trusted lifecycle,
 * owns this private snapshot, and serializes the full operation with all
 * journal and Flash users. An unsuccessful call leaves the snapshot intact.
 */
thermoseal_journal_status_t thermoseal_event_reserve_for_capture(thermoseal_metadata_v2_t * snapshot);

#endif
