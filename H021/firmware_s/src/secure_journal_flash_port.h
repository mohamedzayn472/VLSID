#ifndef SECURE_JOURNAL_FLASH_PORT_H
#define SECURE_JOURNAL_FLASH_PORT_H

#include <stdbool.h>
#include <stdint.h>

#define JOURNAL_COPY_COUNT (2U)
#define JOURNAL_ERASE_SIZE (64U)
#define JOURNAL_UNIT_SIZE  (4U)
#define JOURNAL_DEVICE_ID_BYTES (16U)

typedef struct
{
    uint8_t bytes[JOURNAL_DEVICE_ID_BYTES];
} thermoseal_journal_device_id_t;

/* Private interface. Offsets are relative to the selected copy. A blank
 * program unit returns UINT32_MAX without a memory-mapped read.
 */
bool thermoseal_journal_flash_open(void);
bool thermoseal_journal_flash_device_id(thermoseal_journal_device_id_t * id);
bool thermoseal_journal_flash_close(void);
bool thermoseal_journal_flash_read(unsigned int copy, unsigned int offset, uint32_t * word);
bool thermoseal_journal_flash_erase(unsigned int copy, unsigned int offset);
bool thermoseal_journal_flash_program(unsigned int copy, unsigned int offset, uint32_t word);

#endif
