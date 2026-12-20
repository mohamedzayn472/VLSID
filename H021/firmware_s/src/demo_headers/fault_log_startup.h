#ifndef FAULT_LOG_STARTUP_H
#define FAULT_LOG_STARTUP_H

#include <stdbool.h>
#include "secure_fault_log.h"

extern volatile uint32_t g_fault_log_startup_result;

/* Private Flash port. Caller validates the aligned physical address. */
bool thermoseal_data_flash_read_word(uint32_t address, uint32_t *word);

void thermoseal_fault_log_startup(void);
void thermoseal_fault_log_store(uint64_t event_id, const thermoseal_log_record_t *payload);

#endif
