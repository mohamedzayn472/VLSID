#include "secure_fault_log.h"
#include "hal_data.h"
#include "thermoseal_diag_policy.h"
#include <string.h>

/* =========================================================
 * ThermoSeal Role F
 * F08.10C - Persistent record format and CRC32 validation
 * F08.10D.1 - Non-destructive Secure Flash slot inspection
 *
 * Target: Renesas BGK-RA6E2
 * MCU: R7FA6E2BB3CFM
 *
 * Controlled synthetic Flash programming. No erase operations.
 * ========================================================= */


/* =========================================================
 * CRC32 and record validation diagnostics.
 * ========================================================= */

volatile uint32_t g_log_selftest_pass = THERMOSEAL_DIAG_NOT_RUN;
#if THERMOSEAL_VALIDATION_DIAGNOSTICS
volatile uint32_t g_log_selftest_mask = 0U;
volatile uint32_t g_log_selftest_crc = 0U;
volatile uint32_t g_log_selftest_record_crc = 0U;
volatile uint32_t g_log_record_size = 0U;
#endif


/* =========================================================
 * Secure Flash scan diagnostics.
 * ========================================================= */

volatile uint32_t g_log_scan_pass = 0U;

volatile uint32_t g_log_scan_open_result = 0xFFFFFFFFU;
volatile uint32_t g_log_scan_api_result = 0xFFFFFFFFU;
volatile uint32_t g_log_scan_close_result = 0xFFFFFFFFU;
volatile uint32_t g_log_scan_raw_result = 0xFFFFFFFFU;

volatile uint32_t g_log_scan_checked = 0U;
volatile uint32_t g_log_scan_blank = 0U;
volatile uint32_t g_log_scan_occupied = 0U;

volatile uint32_t g_log_scan_first_blank = 0U;
volatile uint32_t g_log_scan_error_address = 0U;


/* =========================================================
 * CRC-32/ISO-HDLC implementation.
 *
 * Polynomial:           0x04C11DB7
 * Reflected polynomial: 0xEDB88320
 * Initial value:        0xFFFFFFFF
 * Final XOR:            0xFFFFFFFF
 *
 * Reference vector:
 * "123456789" -> 0xCBF43926
 * ========================================================= */

uint32_t thermoseal_log_crc32(
    const void *data,
    size_t length)
{
    const uint8_t *bytes = (const uint8_t *) data;

    uint32_t crc = 0xFFFFFFFFU;

    for (size_t i = 0U; i < length; i++)
    {
        crc ^= bytes[i];

        for (uint32_t bit = 0U; bit < 8U; bit++)
        {
            if (0U != (crc & 1U))
            {
                crc = (crc >> 1U) ^ 0xEDB88320U;
            }
            else
            {
                crc >>= 1U;
            }
        }
    }

    return crc ^ 0xFFFFFFFFU;
}


/* =========================================================
 * Persistent record validation.
 *
 * Validate a record already copied into readable RAM.
 *
 * Do not pass raw pointers to blank or partially programmed
 * Data Flash into this function.
 * ========================================================= */

uint32_t thermoseal_log_record_valid(
    const thermoseal_log_record_t *record)
{
    if (NULL == record)
    {
        return 0U;
    }

    if ((THERMOSEAL_LOG_MAGIC != record->magic) ||
        (THERMOSEAL_LOG_VERSION != record->version) ||
        (0U == record->sequence) ||
        (THERMOSEAL_LOG_COMMIT != record->commit) ||
        (THERMOSEAL_FAULT_MAGIC != record->fault_magic) ||
        (1U != record->safe_state) ||
        ((0U != record->reserved) &&
         (THERMOSEAL_LOG_SYNTHETIC != record->reserved)))
    {
        return 0U;
    }

    uint32_t calculated_crc =
        thermoseal_log_crc32(
            record,
            offsetof(thermoseal_log_record_t, crc32));

    return (calculated_crc == record->crc32) ? 1U : 0U;
}


/* =========================================================
 * F08.10C - Record format and CRC32 self-test.
 *
 * All test operations use SRAM.
 *
 * Previously hardware verified:
 * - All six tests passed.
 * - Test mask: 0x3F.
 * - Record size: 64 bytes.
 * ========================================================= */

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
void thermoseal_log_selftest(void)
{
    static const uint8_t crc_test_vector[] =
    {
        '1', '2', '3', '4', '5',
        '6', '7', '8', '9'
    };

    g_log_selftest_pass = THERMOSEAL_DIAG_NOT_RUN;
    g_log_selftest_mask = 0U;

    g_log_record_size =
        sizeof(thermoseal_log_record_t);


    /* -----------------------------------------------------
     * Test 1: Standard CRC32 reference vector.
     * ----------------------------------------------------- */

    g_log_selftest_crc =
        thermoseal_log_crc32(
            crc_test_vector,
            sizeof(crc_test_vector));

    if (0xCBF43926U == g_log_selftest_crc)
    {
        g_log_selftest_mask |= (1U << 0);
    }


    /* -----------------------------------------------------
     * Synthetic self-test record based on a previously
     * hardware-observed Data Flash security violation.
     *
     * This is a test fixture, not a newly captured fault.
     * ----------------------------------------------------- */

    thermoseal_log_record_t record =
    {
        .magic          = THERMOSEAL_LOG_MAGIC,
        .version        = THERMOSEAL_LOG_VERSION,
        .sequence       = 1U,

        .fault_magic    = THERMOSEAL_FAULT_MAGIC,
        .exception      = 3U,
        .classification = 1U,
        .sfsr           = 0x48U,
        .sfar           = 0x08000000U,
        .hfsr           = 0x40000000U,
        .cfsr           = 0U,
        .icsr           = 0x803U,
        .safe_state     = 1U,

        .reset_status   = 0x00000401U,
        .reserved       = 0U,

        .crc32          = 0U,
        .commit         = THERMOSEAL_LOG_COMMIT
    };

    record.crc32 =
        thermoseal_log_crc32(
            &record,
            offsetof(thermoseal_log_record_t, crc32));

    g_log_selftest_record_crc = record.crc32;


    /* -----------------------------------------------------
     * Test 2: Independently calculated record CRC.
     * ----------------------------------------------------- */

    if (0xD22090B7U == record.crc32)
    {
        g_log_selftest_mask |= (1U << 1);
    }


    /* -----------------------------------------------------
     * Test 3: Accept a valid record.
     * ----------------------------------------------------- */

    if (1U == thermoseal_log_record_valid(&record))
    {
        g_log_selftest_mask |= (1U << 2);
    }


    /* -----------------------------------------------------
     * Test 4: Reject corrupted fault data.
     * ----------------------------------------------------- */

    record.sfar ^= 1U;

    if (0U == thermoseal_log_record_valid(&record))
    {
        g_log_selftest_mask |= (1U << 3);
    }

    record.sfar ^= 1U;


    /* -----------------------------------------------------
     * Test 5: Reject an uncommitted record.
     * ----------------------------------------------------- */

    record.commit = 0xFFFFFFFFU;

    if (0U == thermoseal_log_record_valid(&record))
    {
        g_log_selftest_mask |= (1U << 4);
    }

    record.commit = THERMOSEAL_LOG_COMMIT;


    /* -----------------------------------------------------
     * Test 6: Reject an unsupported record format.
     * ----------------------------------------------------- */

    record.version = 2U;

    record.crc32 =
        thermoseal_log_crc32(
            &record,
            offsetof(thermoseal_log_record_t, crc32));

    if (0U == thermoseal_log_record_valid(&record))
    {
        g_log_selftest_mask |= (1U << 5);
    }


    /* -----------------------------------------------------
     * Final self-test verdict.
     * ----------------------------------------------------- */

    if ((0x3FU == g_log_selftest_mask) &&
        (64U == g_log_record_size))
    {
        g_log_selftest_pass = THERMOSEAL_DIAG_PASS;
    }
    else
    {
        g_log_selftest_pass = THERMOSEAL_DIAG_FAIL;
    }
}
#endif


/* =========================================================
 * F08.10D.1 - Non-destructive Secure Flash slot inspection.
 *
 * Data Flash layout:
 *
 * Block 0:
 * 0x08000000 - 0x0800003F
 * Existing hardware test pattern.
 *
 * Block 1:
 * 0x08000040 - 0x0800007F
 * Reserved.
 *
 * Blocks 2-63:
 * 0x08000080 - 0x08000EFF
 * Persistent fault log storage.
 *
 * Total log slots: 58.
 * Individual slot size: 64 bytes.
 *
 * No direct reading of blank Flash.
 * No programming.
 * No erase operations.
 * ========================================================= */

void thermoseal_log_scan(void)
{
    fsp_err_t err;


    /* -----------------------------------------------------
     * 1. Reset all inspection diagnostics.
     * ----------------------------------------------------- */

    g_log_scan_pass = 0U;

    g_log_scan_open_result = 0xFFFFFFFFU;
    g_log_scan_api_result = 0xFFFFFFFFU;
    g_log_scan_close_result = 0xFFFFFFFFU;
    g_log_scan_raw_result = 0xFFFFFFFFU;

    g_log_scan_checked = 0U;
    g_log_scan_blank = 0U;
    g_log_scan_occupied = 0U;

    g_log_scan_first_blank = 0U;
    g_log_scan_error_address = 0U;


    /* -----------------------------------------------------
     * 2. Require successful record-format self-tests.
     * ----------------------------------------------------- */

    if (!THERMOSEAL_DIAG_GATE_OK(g_log_selftest_pass))
    {
        return;
    }


    /* -----------------------------------------------------
     * 3. Initialize the existing Secure Flash HP driver.
     * ----------------------------------------------------- */

    err = R_FLASH_HP_Open(
        &g_flash0_ctrl,
        &g_flash0_cfg);

    g_log_scan_open_result = (uint32_t) err;

    if (FSP_SUCCESS != err)
    {
        return;
    }


    /* -----------------------------------------------------
     * 4. Inspect all reserved persistent log slots.
     * ----------------------------------------------------- */

    for (uint32_t slot = 0U;
         slot < THERMOSEAL_LOG_SLOT_COUNT;
         slot++)
    {
        uint32_t address =
            THERMOSEAL_LOG_START +
            (slot * THERMOSEAL_LOG_SLOT_SIZE);

        flash_result_t blank_result =
            FLASH_RESULT_BGO_ACTIVE;


        /* Verify address boundaries before Flash access. */

        if ((address < THERMOSEAL_LOG_START) ||
            (address >
             (THERMOSEAL_LOG_END -
              THERMOSEAL_LOG_SLOT_SIZE)))
        {
            g_log_scan_error_address = address;
            break;
        }


        /* Inspect the complete 64-byte slot. */

        err = R_FLASH_HP_BlankCheck(
            &g_flash0_ctrl,
            address,
            THERMOSEAL_LOG_SLOT_SIZE,
            &blank_result);

        g_log_scan_api_result = (uint32_t) err;
        g_log_scan_raw_result = (uint32_t) blank_result;


        /* Stop inspection if the Flash API reports failure. */

        if (FSP_SUCCESS != err)
        {
            g_log_scan_error_address = address;
            break;
        }


        /* Classify the slot without reading its contents. */

        if (FLASH_RESULT_BLANK == blank_result)
        {
            g_log_scan_blank++;

            /* Remember the first completely blank slot. */

            if (0U == g_log_scan_first_blank)
            {
                g_log_scan_first_blank = address;
            }
        }
        else if (FLASH_RESULT_NOT_BLANK == blank_result)
        {
            /*
             * Occupied does not necessarily mean valid.
             *
             * Preserve existing data. Validation will
             * be implemented in a later stage.
             */

            g_log_scan_occupied++;
        }
        else
        {
            /* Unexpected blank-check result. */

            g_log_scan_error_address = address;
            break;
        }

        g_log_scan_checked++;
    }


    /* -----------------------------------------------------
     * 5. Release the Secure Flash driver.
     * ----------------------------------------------------- */

    err = R_FLASH_HP_Close(&g_flash0_ctrl);

    g_log_scan_close_result = (uint32_t) err;


    /* -----------------------------------------------------
     * 6. Final scan verification.
     *
     * Every reserved slot must be classified.
     * No unexpected API failures are permitted.
     * ----------------------------------------------------- */

    if ((FSP_SUCCESS == err) &&
        (0U == g_log_scan_error_address) &&
        (THERMOSEAL_LOG_SLOT_COUNT ==
         g_log_scan_checked) &&
        (g_log_scan_checked ==
         (g_log_scan_blank + g_log_scan_occupied)))
    {
        g_log_scan_pass = 1U;
    }
}


/* =========================================================
 * F08.10D.2 - Controlled synthetic persistent record writer.
 *
 * Debug-only test.
 * Writes exclusively to the first reserved log slot.
 * No automatic writes after reset.
 * No erase operations.
 * ========================================================= */

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
volatile uint32_t g_log_write_arm = 0U;
volatile uint32_t g_log_write_pass = 0U;
volatile uint32_t g_log_write_stage = 0U;

volatile uint32_t g_log_write_address = 0U;
volatile uint32_t g_log_write_attempted = 0U;

volatile uint32_t g_log_write_open_result = 0xFFFFFFFFU;
volatile uint32_t g_log_write_api_result = 0xFFFFFFFFU;
volatile uint32_t g_log_write_close_result = 0xFFFFFFFFU;

volatile uint32_t g_log_write_payload_crc = 0U;
volatile uint32_t g_log_write_readback_crc = 0U;
volatile uint32_t g_log_write_commit_value = 0U;
volatile uint32_t g_log_write_error_address = 0U;


/* Verify each programming unit before reading it. */
static uint32_t thermoseal_log_read_words(
    uint32_t address,
    thermoseal_log_record_t *record,
    uint32_t length)
{
    for (uint32_t offset = 0U;
         offset < length;
         offset += 4U)
    {
        flash_result_t result = FLASH_RESULT_BGO_ACTIVE;

        fsp_err_t err = R_FLASH_HP_BlankCheck(
            &g_flash0_ctrl,
            address + offset,
            4U,
            &result);

        g_log_write_api_result = (uint32_t) err;

        if ((FSP_SUCCESS != err) ||
            (FLASH_RESULT_NOT_BLANK != result))
        {
            g_log_write_error_address = address + offset;
            return 0U;
        }

        __DSB();

        uint32_t word =
            *(volatile const uint32_t *)(address + offset);

        memcpy(
            ((uint8_t *) record) + offset,
            &word,
            sizeof(word));
    }

    return 1U;
}


void thermoseal_log_write_test(void)
{
    /* Explicit debugger authorization required. */
    if (THERMOSEAL_LOG_WRITE_ARM != g_log_write_arm)
    {
        return;
    }

    /* Consume authorization immediately. */
    g_log_write_arm = 0U;
    g_log_write_pass = 0U;
    g_log_write_stage = 1U;

    /* Require the original test conditions. */
    if ((1U != g_log_selftest_pass) ||
        (1U != g_log_scan_pass) ||
        (THERMOSEAL_LOG_SLOT_COUNT != g_log_scan_blank) ||
        (0U != g_log_scan_occupied) ||
        (THERMOSEAL_LOG_START != g_log_scan_first_blank))
    {
        return;
    }

    const uint32_t address = THERMOSEAL_LOG_START;

    g_log_write_address = address;

    /* Synthetic fixture: not newly captured fault evidence. */
    thermoseal_log_record_t record =
    {
        .magic          = THERMOSEAL_LOG_MAGIC,
        .version        = THERMOSEAL_LOG_VERSION,
        .sequence       = 1U,

        .fault_magic    = THERMOSEAL_FAULT_MAGIC,
        .exception      = 3U,
        .classification = 1U,
        .sfsr           = 0x48U,
        .sfar           = 0x08000000U,
        .hfsr           = 0x40000000U,
        .cfsr           = 0U,
        .icsr           = 0x803U,
        .safe_state     = 1U,

        .reset_status   = 0U,
        .reserved       = THERMOSEAL_LOG_SYNTHETIC,

        .crc32          = 0U,
        .commit         = THERMOSEAL_LOG_COMMIT
    };

    thermoseal_log_record_t readback = {0};

    record.crc32 = thermoseal_log_crc32(
        &record,
        offsetof(thermoseal_log_record_t, crc32));

    g_log_write_payload_crc = record.crc32;

    if (1U != thermoseal_log_record_valid(&record))
    {
        return;
    }

    g_log_write_stage = 2U;

    fsp_err_t err = R_FLASH_HP_Open(
        &g_flash0_ctrl,
        &g_flash0_cfg);

    g_log_write_open_result = (uint32_t) err;

    if (FSP_SUCCESS != err)
    {
        return;
    }

    uint32_t verified = 0U;

    do
    {
        /* Stage 3: Reconfirm the complete slot is blank. */
        g_log_write_stage = 3U;

        flash_result_t blank = FLASH_RESULT_BGO_ACTIVE;

        err = R_FLASH_HP_BlankCheck(
            &g_flash0_ctrl,
            address,
            THERMOSEAL_LOG_SLOT_SIZE,
            &blank);

        g_log_write_api_result = (uint32_t) err;

        if ((FSP_SUCCESS != err) ||
            (FLASH_RESULT_BLANK != blank))
        {
            g_log_write_error_address = address;
            break;
        }

        /* Stage 4: Program header, payload and CRC. */
        g_log_write_stage = 4U;
        g_log_write_attempted = 1U;

        err = R_FLASH_HP_Write(
            &g_flash0_ctrl,
            (uint32_t)(uintptr_t)&record,
            address,
            60U);

        g_log_write_api_result = (uint32_t) err;

        if (FSP_SUCCESS != err)
        {
            g_log_write_error_address = address;
            break;
        }

        /* Stage 5: Verify the first 60 bytes. */
        g_log_write_stage = 5U;

        if (1U != thermoseal_log_read_words(
            address, &readback, 60U))
        {
            break;
        }

        g_log_write_readback_crc = thermoseal_log_crc32(
            &readback,
            offsetof(thermoseal_log_record_t, crc32));

        if ((0 != memcmp(&record, &readback, 60U)) ||
            (readback.crc32 != g_log_write_readback_crc))
        {
            g_log_write_error_address = address;
            break;
        }

        /* Stage 6: Commit only after payload verification. */
        g_log_write_stage = 6U;

        blank = FLASH_RESULT_BGO_ACTIVE;

        err = R_FLASH_HP_BlankCheck(
            &g_flash0_ctrl,
            address + 60U,
            4U,
            &blank);

        g_log_write_api_result = (uint32_t) err;

        if ((FSP_SUCCESS != err) ||
            (FLASH_RESULT_BLANK != blank))
        {
            g_log_write_error_address = address + 60U;
            break;
        }

        err = R_FLASH_HP_Write(
            &g_flash0_ctrl,
            (uint32_t)(uintptr_t)&record.commit,
            address + 60U,
            4U);

        g_log_write_api_result = (uint32_t) err;

        if (FSP_SUCCESS != err)
        {
            g_log_write_error_address = address + 60U;
            break;
        }

        /* Stage 7: Verify the entire committed record. */
        g_log_write_stage = 7U;

        if (1U != thermoseal_log_read_words(
            address, &readback, 64U))
        {
            break;
        }

        g_log_write_commit_value = readback.commit;

        if ((0 != memcmp(&record, &readback, 64U)) ||
            (1U != thermoseal_log_record_valid(&readback)))
        {
            g_log_write_error_address = address;
            break;
        }

        verified = 1U;

    } while (0);

    /* Always close the driver after a successful open. */
    err = R_FLASH_HP_Close(&g_flash0_ctrl);

    g_log_write_close_result = (uint32_t) err;

    if ((1U == verified) && (FSP_SUCCESS == err))
    {
        g_log_write_stage = 8U;
        g_log_write_pass = 1U;
    }
}
#endif
