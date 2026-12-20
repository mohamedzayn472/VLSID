#include "hal_data.h"

/* =========================================================
 * ThermoSeal Role F
 * F08.9A - Secure Data Flash Isolation Test
 * Target: Renesas BGK-RA6E2
 * ========================================================= */

#define EXPECTED_VERSION       (0x00010000U)
#define SECURE_TEST_ADDRESS    (0x200004B8U)
#define SECURE_DF_TEST_ADDRESS (0x08000000U)
#define TEST_WRITE_VALUE       (0xA5A5A5A5U)
#define READ_SENTINEL          (0xDEADBEEFU)

/* F08.10E.4: Expanded memory isolation */

#define EXPANDED_SRAM_TEST_ADDRESS (0x200008BCU)
#define EXPANDED_CODE_TEST_ADDRESS (0x00003000U)

volatile uint32_t g_expanded_test_id = 0U;
volatile uint32_t g_expanded_test_address = 0U;
volatile uint32_t g_expanded_test_attempted = 0U;
volatile uint32_t g_expanded_test_completed = 0U;
volatile uint32_t g_expanded_read_value = READ_SENTINEL;
volatile uint32_t g_expanded_write_value = READ_SENTINEL;

/* Existing Secure gateway. */
extern uint32_t thermoseal_get_version(void);

/* NSC communication diagnostics. */
volatile uint32_t g_received_version = 0U;
volatile uint32_t g_nsc_test_pass = 0U;
volatile uint32_t g_ns_call_count = 0U;

/*
 * Debugger-controlled isolation test:
 *
 * 0 = Normal operation
 * 1 = Unauthorized Secure SRAM read
 * 2 = Unauthorized Secure SRAM write
 * 3 = Unauthorized Secure Data Flash read
 */
volatile uint32_t g_isolation_test_trigger = 0U;

/*
 * Isolation test stages:
 *
 * 0 = Normal operation
 * 1 = SRAM read attempted
 * 2 = SRAM read unexpectedly completed
 * 3 = SRAM write attempted
 * 4 = SRAM write unexpectedly completed
 * 5 = Data Flash read attempted
 * 6 = Data Flash read unexpectedly completed
 */
volatile uint32_t g_isolation_test_stage = 0U;

/* Existing SRAM read diagnostic. */
volatile uint32_t g_unauthorized_read = READ_SENTINEL;

/* F08.9A: Data Flash isolation diagnostics. */
volatile uint32_t g_df_unauthorized_read = READ_SENTINEL;
volatile uint32_t g_df_read_attempted = 0U;
volatile uint32_t g_df_read_completed = 0U;

/* F08.10E.1D: Reset-status isolation diagnostics. */
#define RESET_RSTSR0_ADDRESS (0x4001E410U)
#define RESET_RSTSR1_ADDRESS (0x4001E0C0U)
#define RESET_RSTSR2_ADDRESS (0x4001E411U)

volatile uint32_t g_reset_test_id = 0U;
volatile uint32_t g_reset_test_address = 0U;
volatile uint32_t g_reset_test_before = READ_SENTINEL;
volatile uint32_t g_reset_test_after = READ_SENTINEL;
volatile uint32_t g_reset_test_value = READ_SENTINEL;

volatile uint32_t g_reset_write_attempted = 0U;
volatile uint32_t g_reset_write_completed = 0U;
volatile uint32_t g_reset_write_pass = 0U;
volatile uint32_t g_reset_test_skipped = 0U;

static void thermoseal_reset_isolation_test(uint32_t test)
{
    uint32_t address;
    uint32_t expected;
    uint32_t value;

    g_reset_test_id = test;

    g_reset_write_attempted = 0U;
    g_reset_write_completed = 0U;
    g_reset_write_pass = 0U;
    g_reset_test_skipped = 0U;

    g_reset_test_before = READ_SENTINEL;
    g_reset_test_after = READ_SENTINEL;

    switch (test)
    {
        case 4U:
            address = RESET_RSTSR2_ADDRESS;
            expected = 0U;
            value = 1U;
            break;

        case 5U:
            address = RESET_RSTSR0_ADDRESS;
            expected = 1U;
            value = 0U;
            break;

        case 6U:
            address = RESET_RSTSR1_ADDRESS;
            expected = 4U;
            value = 0U;
            break;

        default:
            return;
    }

    g_reset_test_address = address;
    g_reset_test_value = value;

    /* Match the documented hardware register width. */
    if (6U == test)
    {
        g_reset_test_before =
            *(volatile const uint16_t *) address;
    }
    else
    {
        g_reset_test_before =
            *(volatile const uint8_t *) address;
    }

    /* Prevent inconclusive or unintended writes. */
    if (expected != g_reset_test_before)
    {
        g_reset_test_skipped = 1U;
        g_isolation_test_stage = 9U;
        return;
    }

    g_isolation_test_stage = 7U;
    g_reset_write_attempted = 1U;

    __DSB();

    if (6U == test)
    {
        *(volatile uint16_t *) address =
            (uint16_t) value;
    }
    else
    {
        *(volatile uint8_t *) address =
            (uint8_t) value;
    }

    __DSB();

    if (6U == test)
    {
        g_reset_test_after =
            *(volatile const uint16_t *) address;
    }
    else
    {
        g_reset_test_after =
            *(volatile const uint8_t *) address;
    }

    g_reset_write_completed = 1U;

    g_reset_write_pass =
        (g_reset_test_before == g_reset_test_after)
        ? 1U : 0U;

    g_isolation_test_stage = 8U;
}


/* =========================================================
 * Non-Secure application entry point.
 * ========================================================= */
/*
 * Trigger 7: Expanded Secure SRAM read.
 * Trigger 8: Expanded Secure SRAM write.
 * Trigger 9: Expanded Secure Code Flash read.
 *
 * Stages:
 * 10 = SRAM read attempted.
 * 11 = SRAM read unexpectedly completed.
 * 12 = SRAM write attempted.
 * 13 = SRAM write unexpectedly completed.
 * 14 = Code Flash read attempted.
 * 15 = Code Flash read unexpectedly completed.
 */
static void thermoseal_expanded_isolation_test(uint32_t test)
{
    g_expanded_test_id = test;
    g_expanded_test_address = 0U;
    g_expanded_test_attempted = 0U;
    g_expanded_test_completed = 0U;
    g_expanded_read_value = READ_SENTINEL;
    g_expanded_write_value = READ_SENTINEL;

    switch (test)
    {
        case 7U:
            g_expanded_test_address = EXPANDED_SRAM_TEST_ADDRESS;
            g_isolation_test_stage = 10U;
            g_expanded_test_attempted = 1U;

            __DSB();

            g_expanded_read_value =
                *(volatile const uint32_t *)
                EXPANDED_SRAM_TEST_ADDRESS;

            __DSB();

            g_expanded_test_completed = 1U;
            g_isolation_test_stage = 11U;
            break;

        case 8U:
            g_expanded_test_address = EXPANDED_SRAM_TEST_ADDRESS;
            g_expanded_write_value = TEST_WRITE_VALUE;
            g_isolation_test_stage = 12U;
            g_expanded_test_attempted = 1U;

            __DSB();

            *(volatile uint32_t *)
                EXPANDED_SRAM_TEST_ADDRESS =
                TEST_WRITE_VALUE;

            __DSB();

            g_expanded_test_completed = 1U;
            g_isolation_test_stage = 13U;
            break;

        case 9U:
            g_expanded_test_address = EXPANDED_CODE_TEST_ADDRESS;
            g_isolation_test_stage = 14U;
            g_expanded_test_attempted = 1U;

            __DSB();

            g_expanded_read_value =
                *(volatile const uint32_t *)
                EXPANDED_CODE_TEST_ADDRESS;

            __DSB();

            g_expanded_test_completed = 1U;
            g_isolation_test_stage = 15U;
            break;

        default:
            break;
    }
}

void hal_entry(void)
{
    while (1)
    {
        /* Normal NSC gateway communication. */
        g_received_version = thermoseal_get_version();

        g_ns_call_count++;

        g_nsc_test_pass =
            (EXPECTED_VERSION == g_received_version)
            ? 1U : 0U;

        /* -------------------------------------------------
         * Test 1: Unauthorized Secure SRAM read.
         * ------------------------------------------------- */
        if (1U == g_isolation_test_trigger)
        {
            g_isolation_test_trigger = 0U;
            g_isolation_test_stage = 1U;

            __DSB();

            g_unauthorized_read =
                *(volatile const uint32_t *)
                SECURE_TEST_ADDRESS;

            g_isolation_test_stage = 2U;
        }

        /* -------------------------------------------------
         * Test 2: Unauthorized Secure SRAM write.
         * ------------------------------------------------- */
        if (2U == g_isolation_test_trigger)
        {
            g_isolation_test_trigger = 0U;
            g_isolation_test_stage = 3U;

            __DSB();

            *(volatile uint32_t *) SECURE_TEST_ADDRESS =
                TEST_WRITE_VALUE;

            __DSB();

            g_isolation_test_stage = 4U;
        }

        /* -------------------------------------------------
         * Test 3: Unauthorized Secure Data Flash read.
         *
         * The Secure firmware prepares a known test word.
         * Non-Secure access is expected to be rejected.
         * ------------------------------------------------- */
        if (3U == g_isolation_test_trigger)
        {
            g_isolation_test_trigger = 0U;

            g_df_unauthorized_read = READ_SENTINEL;
            g_df_read_completed = 0U;
            g_df_read_attempted = 1U;

            g_isolation_test_stage = 5U;

            __DSB();

            /* Expected hardware security violation. */
            g_df_unauthorized_read =
                *(volatile const uint32_t *)
                SECURE_DF_TEST_ADDRESS;

            __DSB();

            /*
             * Reaching this point means the read returned
             * instead of stopping normal execution.
             */
            g_df_read_completed = 1U;
            g_isolation_test_stage = 6U;
        }

        /*
         * F08.10E.1D:
         * 4 = RSTSR2 write isolation
         * 5 = RSTSR0 write isolation
         * 6 = RSTSR1 write isolation
         *
         * Stage 7 = Write attempted
         * Stage 8 = Readback completed
         * Stage 9 = Initial condition invalid
         */
        uint32_t reset_test = g_isolation_test_trigger;

        if ((reset_test >= 4U) && (reset_test <= 6U))
        {
            /* Consume trigger before executing the test. */
            g_isolation_test_trigger = 0U;

            thermoseal_reset_isolation_test(reset_test);
        }

        /* F08.10E.4: Expanded memory isolation tests. */
        uint32_t expanded_test = g_isolation_test_trigger;

        if ((expanded_test >= 7U) && (expanded_test <= 9U))
        {
            g_isolation_test_trigger = 0U;

            thermoseal_expanded_isolation_test(expanded_test);
        }

        R_BSP_SoftwareDelay(
            500U,
            BSP_DELAY_UNITS_MILLISECONDS);
    }
}


