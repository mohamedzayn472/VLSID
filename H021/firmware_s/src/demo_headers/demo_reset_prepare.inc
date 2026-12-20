/* Included in the archived RA6E2 warm-start translation unit. */
volatile uint32_t g_demo_reset_prepare_status;

static void demo_prepare_next_reset(void)
{
    const uint32_t current = thermoseal_reset_status_read();
    const uint32_t supported_flags =
        THERMOSEAL_BOOT_PORF | THERMOSEAL_BOOT_SWRF | THERMOSEAL_BOOT_CWSF;
    if (g_boot_classification_ready != 1U || g_boot_classification == THERMOSEAL_BOOT_INVALID ||
        current != g_reset_late_status || (current & ~supported_flags) != 0U)
    {
        return;
    }

    /* Current-boot evidence has already been captured and consumed. Use the
     * register writes previously used by the RA6E2 Secure positive control. */
    uint32_t expected = current | THERMOSEAL_BOOT_CWSF;
    if ((current & THERMOSEAL_BOOT_CWSF) == 0U)
    {
        R_SYSTEM->RSTSR2 = 1U;
        __DSB();
    }
    if (thermoseal_reset_status_read() == expected && (expected & THERMOSEAL_BOOT_PORF) != 0U)
    {
        R_SYSTEM->RSTSR0 = 0x8EU;
        __DSB();
        expected &= ~THERMOSEAL_BOOT_PORF;
    }
    if (thermoseal_reset_status_read() == expected && (expected & THERMOSEAL_BOOT_SWRF) != 0U)
    {
        R_SYSTEM->RSTSR1 = 0U;
        __DSB();
    }

    g_demo_reset_prepare_status = thermoseal_reset_status_read() == THERMOSEAL_BOOT_CWSF ? 1U : 2U;
}
