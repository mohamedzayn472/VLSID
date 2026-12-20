#ifndef FAULT_LOG_APPEND_H
#define FAULT_LOG_APPEND_H

#include <stdbool.h>
#include "secure_fault_log.h"

enum { FAULT_LOG_EVENT_VERSION = 2U };

typedef struct {
    bool (*blank)(void *context, uint32_t slot_address, bool *blank);
    /* Read an aligned word, returning UINT32_MAX for a blank program unit. */
    bool (*read)(void *context, uint32_t address, uint32_t *word);
    /* Program one non-erased-valued word into a verified blank program unit. */
    bool (*program)(void *context, uint32_t address, uint32_t word);
    void *context;
} fault_log_port_t;

typedef enum {
    FAULT_LOG_APPENDED,
    FAULT_LOG_ALREADY_PRESENT,
    FAULT_LOG_FULL,
    FAULT_LOG_INVALID_EVENT,
    FAULT_LOG_CONFLICT,
    FAULT_LOG_IO_ERROR
} fault_log_result_t;


/*
 * The caller supplies an immutable Secure snapshot with a trusted nonzero
 * event ID, runs outside the exception handler, and owns the Flash session
 * exclusively. Payload contains the existing fault fields and reset status.
 */
fault_log_result_t fault_log_append_event(const fault_log_port_t *port,
                                          uint64_t event_id,
                                          const thermoseal_log_record_t *payload);

#endif
