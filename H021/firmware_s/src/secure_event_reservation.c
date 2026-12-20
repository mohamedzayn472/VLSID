#ifndef _RA_TZ_SECURE
#error "Event reservation belongs in the Secure build only"
#endif

#include "secure_event_reservation.h"

thermoseal_journal_status_t thermoseal_event_reserve_for_capture(thermoseal_metadata_v2_t * snapshot)
{
    if (THERMOSEAL_METADATA_V2_UNBOUND != thermoseal_metadata_v2_validate(snapshot))
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }

    uint64_t event_id;
    thermoseal_journal_status_t status = thermoseal_journal_reserve_next(&event_id);
    if (THERMOSEAL_JOURNAL_OK != status)
    {
        return status;
    }

    return thermoseal_metadata_v2_reserve(snapshot, event_id) ? THERMOSEAL_JOURNAL_OK : THERMOSEAL_JOURNAL_RECONCILE;
}
