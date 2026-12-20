#ifndef SECURE_FAULT_LOG_H
#define SECURE_FAULT_LOG_H

#include <stdint.h>
#include <stddef.h>

#define THERMOSEAL_LOG_MAGIC       (0x544C4F47U)
#define THERMOSEAL_LOG_VERSION     (1U)
#define THERMOSEAL_LOG_COMMIT      (0x434F4D54U)
#define THERMOSEAL_FAULT_MAGIC     (0x54484D46U)

#define THERMOSEAL_LOG_SLOT_SIZE   (64U)
#define THERMOSEAL_LOG_START       (0x08000080U)
#define THERMOSEAL_LOG_END         (0x08000F00U)
#define THERMOSEAL_LOG_SLOT_COUNT  (58U)

/* Persistent record format, version 1. */
typedef struct
{
    uint32_t magic;
    uint32_t version;
    uint32_t sequence;

    /* Existing 36-byte fault record. */
    uint32_t fault_magic;
    uint32_t exception;
    uint32_t classification;
    uint32_t sfsr;
    uint32_t sfar;
    uint32_t hfsr;
    uint32_t cfsr;
    uint32_t icsr;
    uint32_t safe_state;

    /* Additional persistent metadata. */
    uint32_t reset_status;
    uint32_t reserved;

    /* Integrity and commit information. */
    uint32_t crc32;
    uint32_t commit;

} thermoseal_log_record_t;

/* Enforce the persistent binary layout at compile time. */
_Static_assert(sizeof(thermoseal_log_record_t) == 64U,
               "Invalid fault log record size");

_Static_assert(offsetof(thermoseal_log_record_t, crc32) == 56U,
               "Invalid CRC offset");

_Static_assert(offsetof(thermoseal_log_record_t, commit) == 60U,
               "Invalid commit offset");

_Static_assert(
    (THERMOSEAL_LOG_END - THERMOSEAL_LOG_START) ==
    (THERMOSEAL_LOG_SLOT_COUNT * THERMOSEAL_LOG_SLOT_SIZE),
    "Invalid log storage geometry");

/* CRC-32/ISO-HDLC. */
uint32_t thermoseal_log_crc32(
    const void *data,
    size_t length);

/* Returns 1 for a structurally valid committed record. */
uint32_t thermoseal_log_record_valid(
    const thermoseal_log_record_t *record);

/* Temporary firmware self-test. */
void thermoseal_log_selftest(void);
/* Non-destructive inspection of persistent log slots. */
void thermoseal_log_scan(void);

/* Explicit synthetic-record metadata marker. */
#define THERMOSEAL_LOG_SYNTHETIC (0x53594E54U)

/* Debugger authorization for one controlled test. */
#define THERMOSEAL_LOG_WRITE_ARM (0xA55A10D2U)

void thermoseal_log_write_test(void);
#endif

