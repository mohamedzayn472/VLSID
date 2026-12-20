#ifndef _RA_TZ_SECURE
#error "Capture preparation is Secure-only"
#endif

#include "secure_capture_prepare.h"
#include "secure_event_reservation.h"
#include "hal_data.h"

thermoseal_journal_status_t thermoseal_capture_prepare(volatile thermoseal_metadata_v2_sram_t * region)
{
    thermoseal_metadata_v2_t snapshot;
    if ((0U != __get_IPSR()) || !thermoseal_metadata_v2_sram_read(region, &snapshot))
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }

    thermoseal_journal_status_t status = thermoseal_event_reserve_for_capture(&snapshot);
    if (THERMOSEAL_JOURNAL_OK != status)
    {
        return status;
    }

    return thermoseal_metadata_v2_sram_publish(region, &snapshot) ?
           THERMOSEAL_JOURNAL_OK : THERMOSEAL_JOURNAL_RECONCILE;
}
