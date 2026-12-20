/*
* Copyright (c) 2020 - 2026 Renesas Electronics Corporation and/or its affiliates
*
* SPDX-License-Identifier: BSD-3-Clause
*/

#include "hal_data.h"
#include "thermoseal_diag_policy.h"
#if THERMOSEAL_VALIDATION_DIAGNOSTICS
#error RAM demo requires validation reset controls disabled
#endif

/* =========================================================
 * ThermoSeal Role F
 * F08.10E.2A - Reset status and Secure positive control
 *
 * Early snapshot survives C runtime initialization.
 * Reset flag writes require explicit debugger authorization.
 * No Flash programming.
 * No automatic reset.
 * ========================================================= */

/* Written explicitly before C runtime initialization. */
volatile uint32_t g_reset_early_status
    __attribute__((section(".ram_noinit"), used, aligned(4)));

/* Normal initialized runtime diagnostics. */
volatile uint32_t g_reset_late_status = 0U;
volatile uint32_t g_reset_snapshot_match = 0U;
volatile uint32_t g_reset_snapshot_ready = 0U;

/*
 * RA6E2 FSP 6.6.0 register mapping workaround.
 *
 * RA6E2 Hardware Manual Rev.1.50, Section 5.2.1:
 * RSTSAR = 0x4001E3C4.
 *
 * Installed device header overlaps RSTSAR and LVDSAR
 * at offset 0x3CC. Avoid the incorrect struct member.
 *
 * Reserved bits 31:3 must remain one.
 */
#ifndef THERMOSEAL_RSTSAR_ADDRESS
#define THERMOSEAL_RSTSAR_ADDRESS (0x4001E3C4UL)
#endif
#define THERMOSEAL_RSTSAR_SECURE  (0xFFFFFFF8UL)

volatile uint32_t g_rstsar_before = 0U;
volatile uint32_t g_rstsar_after = 0U;
volatile uint32_t g_rstsar_pass = 0U;

static void thermoseal_reset_security_init(void)
{
    volatile uint32_t * const p_rstsar =
        (volatile uint32_t *) THERMOSEAL_RSTSAR_ADDRESS;

    g_rstsar_before = *p_rstsar;

    R_BSP_RegisterProtectDisable(BSP_REG_PROTECT_SAR);

    *p_rstsar = THERMOSEAL_RSTSAR_SECURE;

    __DSB();

    R_BSP_RegisterProtectEnable(BSP_REG_PROTECT_SAR);

    __DSB();

    g_rstsar_after = *p_rstsar;

    g_rstsar_pass =
        (g_rstsar_after == THERMOSEAL_RSTSAR_SECURE)
        ? 1U : 0U;
}

/*
 * Packed register format:
 * Bits  7:0  - RSTSR0
 * Bits 23:8  - RSTSR1
 * Bits 31:24 - RSTSR2
 */
static uint32_t thermoseal_reset_status_read(void)
{
    uint32_t r0 = (uint32_t) R_SYSTEM->RSTSR0;
    uint32_t r1 = (uint32_t) R_SYSTEM->RSTSR1;
    uint32_t r2 = (uint32_t) R_SYSTEM->RSTSR2;

    return r0 | (r1 << 8U) | (r2 << 24U);
}

/* =========================================================
 * F08.10E.2D - Conservative Secure boot classification.
 *
 * Classification is diagnostic evidence only.
 * No reset register writes, Flash writes or automatic reset.
 * Retained SRAM requires independent validation.
 * ========================================================= */

#define THERMOSEAL_BOOT_UNKNOWN          (0U)
#define THERMOSEAL_BOOT_COLD_COMPATIBLE  (1U)
#define THERMOSEAL_BOOT_WARM_COMPATIBLE  (2U)
#define THERMOSEAL_BOOT_AMBIGUOUS        (3U)
#define THERMOSEAL_BOOT_INVALID          (4U)

#define THERMOSEAL_BOOT_PORF             (0x00000001U)
#define THERMOSEAL_BOOT_SWRF             (0x00000400U)
#define THERMOSEAL_BOOT_CWSF             (0x01000000U)

#define THERMOSEAL_BOOT_SELFTEST_EXPECTED (0x00007FFFU)

volatile uint32_t g_boot_classification = 0U;
volatile uint32_t g_boot_classification_ready = 0U;
volatile uint32_t g_boot_selftest_mask = 0U;
volatile uint32_t g_boot_selftest_pass = 0U;

__attribute__((noinline, noclone))
static uint32_t thermoseal_boot_classify(
    uint32_t early,
    uint32_t late,
    uint32_t ready,
    uint32_t match,
    uint32_t attribution)
{
    if ((ready != 1U) ||
        (match != 1U) ||
        (attribution != 1U) ||
        (early != late))
    {
        return THERMOSEAL_BOOT_INVALID;
    }

    switch (early)
    {
        case THERMOSEAL_BOOT_PORF:
            return THERMOSEAL_BOOT_COLD_COMPATIBLE;

        case (THERMOSEAL_BOOT_CWSF | THERMOSEAL_BOOT_SWRF):
            return THERMOSEAL_BOOT_WARM_COMPATIBLE;

        case 0U:
        case THERMOSEAL_BOOT_CWSF:
            return THERMOSEAL_BOOT_UNKNOWN;

        default:
            return THERMOSEAL_BOOT_AMBIGUOUS;
    }
}

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
static void thermoseal_boot_selftest(void)
{
    static const struct
    {
        uint32_t early;
        uint32_t late;
        uint32_t ready;
        uint32_t match;
        uint32_t attribution;
        uint32_t expected;
    } tests[] =
    {
        {0x00000001U, 0x00000001U, 1U, 1U, 1U, 1U},
        {0x01000400U, 0x01000400U, 1U, 1U, 1U, 2U},
        {0x00000401U, 0x00000401U, 1U, 1U, 1U, 3U},
        {0x01000000U, 0x01000000U, 1U, 1U, 1U, 0U},
        {0x00000000U, 0x00000000U, 1U, 1U, 1U, 0U},
        {0x00000400U, 0x00000400U, 1U, 1U, 1U, 3U},
        {0x01000001U, 0x01000001U, 1U, 1U, 1U, 3U},
        {0x01000401U, 0x01000401U, 1U, 1U, 1U, 3U},
        {0x01000200U, 0x01000200U, 1U, 1U, 1U, 3U},
        {0x80000000U, 0x80000000U, 1U, 1U, 1U, 3U},
        {0x00000001U, 0x01000400U, 1U, 1U, 1U, 4U},
        {0x00000001U, 0x00000001U, 1U, 0U, 1U, 4U},
        {0x00000001U, 0x00000001U, 0U, 1U, 1U, 4U},
        {0x00000001U, 0x00000001U, 1U, 1U, 0U, 4U},
        {0x00000001U, 0x00000001U, 2U, 1U, 1U, 4U}
    };

    const uint32_t count =
        (uint32_t) (sizeof(tests) / sizeof(tests[0]));

    uint32_t mask = 0U;

    for (uint32_t i = 0U; i < count; i++)
    {
        uint32_t result = thermoseal_boot_classify(
            tests[i].early,
            tests[i].late,
            tests[i].ready,
            tests[i].match,
            tests[i].attribution);

        if (result == tests[i].expected)
        {
            mask |= (1U << i);
        }
    }

    g_boot_selftest_mask = mask;

    g_boot_selftest_pass =
        (mask == THERMOSEAL_BOOT_SELFTEST_EXPECTED)
        ? THERMOSEAL_DIAG_PASS : THERMOSEAL_DIAG_FAIL;
}
#endif

static void thermoseal_boot_initialize(void)
{
    g_boot_classification_ready = 0U;

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
    thermoseal_boot_selftest();
#else
    /* Startup self-test omitted in deployment builds; never fabricate PASS. */
    g_boot_selftest_mask = 0U;
    g_boot_selftest_pass = THERMOSEAL_DIAG_NOT_RUN;
#endif

    if (THERMOSEAL_DIAG_GATE_OK(g_boot_selftest_pass))
    {
        g_boot_classification = thermoseal_boot_classify(
            g_reset_early_status,
            g_reset_late_status,
            g_reset_snapshot_ready,
            g_reset_snapshot_match,
            g_rstsar_pass);
    }
    else
    {
        g_boot_classification = THERMOSEAL_BOOT_INVALID;
    }

    __DMB();

    g_boot_classification_ready = 1U;
}


#if THERMOSEAL_VALIDATION_DIAGNOSTICS
/* F08.10E.2A - Debug-only Secure positive control. */

#define RESET_CONTROL_ARM_KEY (0xA55A20A1U)

volatile uint32_t g_reset_control_arm = 0U;
volatile uint32_t g_reset_control_before = 0U;
volatile uint32_t g_reset_control_after = 0U;
volatile uint32_t g_reset_control_mask = 0U;
volatile uint32_t g_reset_control_stage = 0U;

__attribute__((noinline))
static void thermoseal_reset_positive_control(void)
{
    if (RESET_CONTROL_ARM_KEY != g_reset_control_arm)
    {
        return;
    }

    /* Consume authorization before any register modification. */
    g_reset_control_arm = 0U;
    g_reset_control_mask = 0U;
    g_reset_control_stage = 1U;

    g_reset_control_before = thermoseal_reset_status_read();
    g_reset_control_after = g_reset_control_before;

    /* Require exact known bench conditions. */
    if ((1U != g_rstsar_pass) ||
        (1U != g_reset_snapshot_ready) ||
        (1U != g_reset_snapshot_match) ||
        (0x00000401U != g_reset_control_before))
    {
        g_reset_control_stage = 9U;
        return;
    }

    /* Test 1: Set CWSF from Secure execution. */
    R_SYSTEM->RSTSR2 = 1U;
    __DSB();

    g_reset_control_after = thermoseal_reset_status_read();

    if (0x01000401U != g_reset_control_after)
    {
        g_reset_control_stage = 10U;
        return;
    }

    g_reset_control_mask |= 1U;
    g_reset_control_stage = 2U;

    /* Test 2: Clear PORF after reading it as asserted.
     * Preserve other defined flags; reserved bits remain zero.
     */
    if (1U != R_SYSTEM->RSTSR0)
    {
        g_reset_control_stage = 11U;
        return;
    }

    R_SYSTEM->RSTSR0 = 0x8EU;
    __DSB();

    g_reset_control_after = thermoseal_reset_status_read();

    if (0x01000400U != g_reset_control_after)
    {
        g_reset_control_stage = 12U;
        return;
    }

    g_reset_control_mask |= 2U;
    g_reset_control_stage = 3U;

    /* Test 3: Clear SWRF.
     * Other flags must be absent before writing zero.
     */
    if (4U != R_SYSTEM->RSTSR1)
    {
        g_reset_control_stage = 13U;
        return;
    }

    R_SYSTEM->RSTSR1 = 0U;
    __DSB();

    g_reset_control_after = thermoseal_reset_status_read();

    if (0x01000000U != g_reset_control_after)
    {
        g_reset_control_stage = 14U;
        return;
    }

    g_reset_control_mask |= 4U;

    __DMB();
    g_reset_control_stage = 4U;
}

/* F08.10E.2B - Controlled Secure software reset. */

#define RESET_REQUEST_ARM_KEY (0xA55A20B1U)

volatile uint32_t g_reset_request_arm = 0U;
volatile uint32_t g_reset_request_stage = 0U;

__attribute__((noinline))
static void thermoseal_controlled_software_reset(void)
{
    if (RESET_REQUEST_ARM_KEY != g_reset_request_arm)
    {
        return;
    }

    /* Consume authorization before requesting a reset. */
    g_reset_request_arm = 0U;
    g_reset_request_stage = 1U;

    __DSB();

    /* Require a verified reset-flag baseline. */
    if ((1U != g_rstsar_pass) ||
        (1U != g_reset_snapshot_ready) ||
        (1U != g_reset_snapshot_match) ||
        (4U != g_reset_control_stage) ||
        (7U != g_reset_control_mask) ||
        (0x01000000U != g_reset_control_after) ||
        (0x01000000U != thermoseal_reset_status_read()))
    {
        g_reset_request_stage = 9U;
        return;
    }

    /* All checks passed. Reset is explicitly authorized. */
    g_reset_request_stage = 2U;

    __DSB();

    NVIC_SystemReset();
}
#endif

#if BSP_TZ_SECURE_BUILD
void thermoseal_retained_lifecycle_init(void);
#endif

FSP_CPP_HEADER
void R_BSP_WarmStart(bsp_warm_start_event_t event);

FSP_CPP_FOOTER

/*******************************************************************************************************************//**
 * This function is called at various points during the startup process.  This implementation uses the event that is
 * called right before main() to set up the pins.
 *
 * @param[in]  event    Where at in the start up process the code is currently at
 **********************************************************************************************************************/
/* RAM demo: no reset preparation or diagnostic reset control. */

void R_BSP_WarmStart (bsp_warm_start_event_t event)
{
    if (BSP_WARM_START_RESET == event)
    {

        /* Capture reset status before C runtime initialization. */
        g_reset_early_status = thermoseal_reset_status_read();
        __DSB();

#if BSP_FEATURE_FLASH_LP_VERSION != 0

        /* Enable reading from data flash. */
        R_FACI_LP->DFLCTL = 1U;

        /* Would normally have to wait tDSTOP(6us) for data flash recovery. Placing the enable here, before clock and
         * C runtime initialization, should negate the need for a delay since the initialization will typically take more than 6us. */
#endif
    }

#if BSP_CFG_OSPI_B_STARTUP_ENABLED && defined(BSP_CFG_OSPI_B_STARTUP_FN)
    if (BSP_WARM_START_POST_CLOCK == event)
    {
        /* Setup OSPI_B SiP flash and initialize it. */
        R_BSP_OspiBInit(BSP_CFG_OSPI_B_STARTUP_FN, true);
    }
#endif

    if (BSP_WARM_START_POST_C == event)
    {

        /* Capture status after C runtime initialization. */
        g_reset_late_status = thermoseal_reset_status_read();

        g_reset_snapshot_match =
            (g_reset_early_status == g_reset_late_status)
            ? 1U : 0U;

        __DMB();
        g_reset_snapshot_ready = 1U;

        /* Correct reset-status security attribution
         * after FSP security initialization. */
        thermoseal_reset_security_init();

        /* Classify captured reset evidence. */
        thermoseal_boot_initialize();

        /* F08.10E.7B - Retained memory lifecycle. */
#if BSP_TZ_SECURE_BUILD
        /* RAM demo: leave reserved metadata and record untouched. */
#endif

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
        /* Debug-only test, disabled unless explicitly armed. */
        thermoseal_reset_positive_control();

        /* Debug-only, one-shot software reset test. */
        thermoseal_controlled_software_reset();
#endif

        /* C runtime environment and system clocks are setup. */

        /* RAM demo: do not alter reset evidence. */

        /* Configure pins. */
        R_IOPORT_Open(&IOPORT_CFG_CTRL, &IOPORT_CFG_NAME);

#if BSP_CFG_SDRAM_ENABLED

        /* Setup SDRAM and initialize it. Must configure pins first. */
        R_BSP_SdramInit(true);
#endif
    }
}



