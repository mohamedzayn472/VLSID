 #include "hal_data.h"
#include "secure_fault_log.h"

/* =========================================================
 * ThermoSeal Role F
 * F08.10C - Persistent Fault Record and CRC32 Self-Test
 * Target: Renesas BGK-RA6E2
 *
 * Preserves F08.7 Secure Data Flash functionality.
 * Writes only to a verified blank test block.
 * No Flash erase operations are performed.
 * Existing programmed data is not overwritten.
 * Fault log self-tests execute entirely in RAM.
 * ========================================================= */

/* Secure Data Flash reservation. */
#define THERMOSEAL_SECURE_FLASH_SIZE (4096U)

/* Hardware-verified Flash geometry. */
#define THERMOSEAL_DF_START      (0x08000000U)
#define THERMOSEAL_DF_END        (0x08000FFFU)
#define THERMOSEAL_DF_ERASE_SIZE (64U)
#define THERMOSEAL_DF_WRITE_SIZE (4U)

/* Dedicated test block and test pattern. */
#define THERMOSEAL_TEST_ADDRESS  (0x08000000U)
#define THERMOSEAL_TEST_SIZE     (64U)
#define THERMOSEAL_TEST_WORD     (0x1234ABCDU)

#define THERMOSEAL_VERSION       (0x00010000U)
#define TEST_NOT_EXECUTED        (0xFFFFFFFFU)

/* =========================================================
 * F08.10E.4 - Adjustable Secure partition reservations.
 *
 * These arrays establish larger generated TrustZone
 * partitions. Reduce their sizes as actual firmware grows.
 *
 * No peripheral access or Data Flash writes.
 * ========================================================= */

#define THERMOSEAL_CODE_RESERVE_BYTES (0x0004U)
#define THERMOSEAL_RAM_RESERVE_BYTES  (0x0500U)

static const uint8_t g_secure_code_reserve[THERMOSEAL_CODE_RESERVE_BYTES]
    __attribute__((section(".rodata.thermoseal_reserve"), used, aligned(4))) = {0U};

static uint8_t g_secure_ram_reserve[THERMOSEAL_RAM_RESERVE_BYTES]
    __attribute__((section(".bss.thermoseal_reserve"), used, aligned(4)));

/* Reserve all 4 KiB of Data Flash for Secure storage. */
static uint8_t g_secure_fault_flash[THERMOSEAL_SECURE_FLASH_SIZE]
    __attribute__((section(".data_flash_noinit"), used, aligned(4)));

/* Protected Secure-side state. */
static volatile uint32_t g_secure_call_count = 0U;

/* Flash initialization diagnostics. */
volatile uint32_t g_flash_open_result = TEST_NOT_EXECUTED;
volatile uint32_t g_flash_info_result = TEST_NOT_EXECUTED;
volatile uint32_t g_flash_close_result = TEST_NOT_EXECUTED;

/* Flash geometry diagnostics. */
volatile uint32_t g_flash_df_regions = 0U;
volatile uint32_t g_flash_df_start = 0U;
volatile uint32_t g_flash_df_end = 0U;
volatile uint32_t g_flash_df_erase_size = 0U;
volatile uint32_t g_flash_df_write_size = 0U;
volatile uint32_t g_flash_init_pass = 0U;
volatile uint32_t g_flash_geometry_pass = 0U;

/* Test block diagnostics. */
volatile uint32_t g_flash_test_address = 0U;
volatile uint32_t g_flash_test_size = 0U;

/* Blank-check diagnostics. */
volatile uint32_t g_flash_blank_api_result = TEST_NOT_EXECUTED;
volatile uint32_t g_flash_blank_raw_result = TEST_NOT_EXECUTED;

/*
 * Blank-check state:
 * 0 = Not executed
 * 1 = Block is blank
 * 2 = Block is not blank
 * 3 = API failure or unexpected result
 */
volatile uint32_t g_flash_blank_state = 0U;
volatile uint32_t g_flash_blank_test_pass = 0U;

/* F08.7: Controlled Flash write diagnostics. */
volatile uint32_t g_flash_write_attempted = 0U;
volatile uint32_t g_flash_write_result = TEST_NOT_EXECUTED;

/* Programmed-word verification diagnostics. */
volatile uint32_t g_flash_word_check_result = TEST_NOT_EXECUTED;
volatile uint32_t g_flash_word_check_raw = TEST_NOT_EXECUTED;
volatile uint32_t g_flash_readback = 0U;
volatile uint32_t g_flash_pattern_pass = 0U;


/* =========================================================
 * Secure Flash initialization, blank check,
 * controlled write and read-back test.
 * ========================================================= */

static void thermoseal_flash_blank_test(void)
{
    flash_info_t info = {0};
    flash_result_t blank_result = FLASH_RESULT_BGO_ACTIVE;
    fsp_err_t err;

    /* Record the selected test address and block size. */
    g_flash_test_address = THERMOSEAL_TEST_ADDRESS;
    g_flash_test_size = THERMOSEAL_TEST_SIZE;

    /* -----------------------------------------------------
     * 1. Initialize the Flash HP driver.
     * ----------------------------------------------------- */

    err = R_FLASH_HP_Open(
        &g_flash0_ctrl,
        &g_flash0_cfg);

    g_flash_open_result = (uint32_t) err;

    if (FSP_SUCCESS != err)
    {
        return;
    }

    /* -----------------------------------------------------
     * 2. Retrieve physical Flash geometry.
     * ----------------------------------------------------- */

    err = R_FLASH_HP_InfoGet(
        &g_flash0_ctrl,
        &info);

    g_flash_info_result = (uint32_t) err;

    if (FSP_SUCCESS == err)
    {
        g_flash_df_regions = info.data_flash.num_regions;

        if ((info.data_flash.num_regions > 0U) &&
            (NULL != info.data_flash.p_block_array))
        {
            const flash_block_info_t *region =
                &info.data_flash.p_block_array[0];

            g_flash_df_start =
                region->block_section_st_addr;

            g_flash_df_end =
                region->block_section_end_addr;

            g_flash_df_erase_size =
                region->block_size;

            g_flash_df_write_size =
                region->block_size_write;

            g_flash_init_pass = 1U;

            /* Verify against hardware-tested geometry. */
            if ((1U == g_flash_df_regions) &&
                (THERMOSEAL_DF_START == g_flash_df_start) &&
                (THERMOSEAL_DF_END == g_flash_df_end) &&
                (THERMOSEAL_DF_ERASE_SIZE ==
                    g_flash_df_erase_size) &&
                (THERMOSEAL_DF_WRITE_SIZE ==
                    g_flash_df_write_size))
            {
                g_flash_geometry_pass = 1U;
            }
        }
    }

    /* -----------------------------------------------------
     * 3. Blank-check the selected 64-byte block.
     * ----------------------------------------------------- */

    if (1U == g_flash_geometry_pass)
    {
        err = R_FLASH_HP_BlankCheck(
            &g_flash0_ctrl,
            THERMOSEAL_TEST_ADDRESS,
            THERMOSEAL_TEST_SIZE,
            &blank_result);

        g_flash_blank_api_result = (uint32_t) err;

        if (FSP_SUCCESS == err)
        {
            g_flash_blank_raw_result =
                (uint32_t) blank_result;

            if (FLASH_RESULT_BLANK == blank_result)
            {
                g_flash_blank_state = 1U;
                g_flash_blank_test_pass = 1U;
            }
            else if (FLASH_RESULT_NOT_BLANK == blank_result)
            {
                g_flash_blank_state = 2U;
                g_flash_blank_test_pass = 1U;
            }
            else
            {
                g_flash_blank_state = 3U;
            }
        }
        else
        {
            g_flash_blank_state = 3U;
        }
    }

    /* -----------------------------------------------------
     * 4. Controlled Flash write.
     *
     * Write only when the entire selected block is blank.
     * Never overwrite existing programmed data.
     * ----------------------------------------------------- */

    if (1U == g_flash_blank_test_pass)
    {
        if (1U == g_flash_blank_state)
        {
            uint32_t test_word = THERMOSEAL_TEST_WORD;

            g_flash_write_attempted = 1U;

            err = R_FLASH_HP_Write(
                &g_flash0_ctrl,
                (uint32_t) (uintptr_t) &test_word,
                THERMOSEAL_TEST_ADDRESS,
                sizeof(test_word));

            g_flash_write_result = (uint32_t) err;
        }

        /* -------------------------------------------------
         * 5. Verify the programmed word.
         *
         * If data already exists, skip programming and
         * verify the existing value instead.
         * ------------------------------------------------- */

        if ((2U == g_flash_blank_state) ||
            ((1U == g_flash_write_attempted) &&
             (FSP_SUCCESS == g_flash_write_result)))
        {
            flash_result_t word_result =
                FLASH_RESULT_BGO_ACTIVE;

            err = R_FLASH_HP_BlankCheck(
                &g_flash0_ctrl,
                THERMOSEAL_TEST_ADDRESS,
                sizeof(uint32_t),
                &word_result);

            g_flash_word_check_result = (uint32_t) err;
            g_flash_word_check_raw = (uint32_t) word_result;

            /* Read only if the selected word is programmed. */
            if ((FSP_SUCCESS == err) &&
                (FLASH_RESULT_NOT_BLANK == word_result))
            {
                __DSB();

                g_flash_readback =
                    *(volatile const uint32_t *)
                    THERMOSEAL_TEST_ADDRESS;

                /* Compare stored value against test pattern. */
                if (THERMOSEAL_TEST_WORD == g_flash_readback)
                {
                    g_flash_pattern_pass = 1U;
                }
            }
        }
    }

    /* -----------------------------------------------------
     * 6. Close the Flash driver.
     * ----------------------------------------------------- */

    err = R_FLASH_HP_Close(&g_flash0_ctrl);

    g_flash_close_result = (uint32_t) err;

    if (FSP_SUCCESS != err)
    {
        g_flash_init_pass = 0U;
        g_flash_blank_test_pass = 0U;
        g_flash_pattern_pass = 0U;
    }
}


/* =========================================================
 * Secure application entry point.
 * ========================================================= */

#if BSP_TZ_SECURE_BUILD
void thermoseal_retained_selftest(void);
#endif

void hal_entry(void)
{
    /* Retain partition reservations during linker GC. */
    __asm volatile ("" : :
                    "r" (g_secure_code_reserve),
                    "r" (g_secure_ram_reserve)
                    : "memory");

    /* Retain the Secure Data Flash reservation. */
    __asm volatile ("" : : "r" (g_secure_fault_flash)
                    : "memory");

    /* Initialize protected Secure state. */
    g_secure_call_count = 0U;

    /* Execute F08.7 once during Secure startup. */
    thermoseal_flash_blank_test();

    /* -----------------------------------------------------
     * F08.10C - Persistent fault record self-test.
     *
     * Verify:
     * 1. Standard CRC32 reference vector.
     * 2. Independent record CRC.
     * 3. Valid record acceptance.
     * 4. Corrupted payload rejection.
     * 5. Uncommitted record rejection.
     * 6. Unsupported format rejection.
     *
     * No additional Flash programming is performed.
     * ----------------------------------------------------- */

    thermoseal_log_selftest();

    /* F08.10E.6 - Retained record validator self-tests. */
#if BSP_TZ_SECURE_BUILD
    thermoseal_retained_selftest();
#endif

    /* F08.10D.1 - Inspect persistent Flash log storage. */
    if ((1U == g_flash_init_pass) &&
        (1U == g_flash_geometry_pass) &&
        (1U == g_flash_pattern_pass))
    {
        thermoseal_log_scan();

        /* F08.10D.2 - Explicitly armed synthetic log test. */
        thermoseal_log_write_test();
    }

    /* Transfer execution to the Non-Secure application. */
#if BSP_TZ_SECURE_BUILD
    R_BSP_NonSecureEnter();
#endif

    while (1)
    {
        __NOP();
    }
}


/* =========================================================
 * TrustZone Non-Secure Callable gateway.
 * ========================================================= */

#if BSP_TZ_SECURE_BUILD

FSP_CPP_HEADER

BSP_CMSE_NONSECURE_ENTRY
uint32_t thermoseal_get_version(void);

BSP_CMSE_NONSECURE_ENTRY
uint32_t thermoseal_get_version(void)
{
    g_secure_call_count++;

    return THERMOSEAL_VERSION;
}

FSP_CPP_FOOTER

#endif


