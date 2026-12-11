#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "demo_fault_policy.h"

#define THERMOSEAL_BOOT_PORF UINT32_C(0x00000001)
#define THERMOSEAL_BOOT_SWRF UINT32_C(0x00000400)
#define THERMOSEAL_BOOT_CWSF UINT32_C(0x01000000)
#define THERMOSEAL_BOOT_INVALID 4U

static struct { uint8_t RSTSR0, RSTSR1, RSTSR2; } registers;
#define R_SYSTEM (&registers)

static uint32_t g_boot_classification_ready = 1U;
static uint32_t g_boot_classification;
static uint32_t g_reset_late_status;
static unsigned writes;
static int ignore_swrf_clear;

static uint32_t thermoseal_reset_status_read(void)
{
    return (uint32_t)registers.RSTSR0 | ((uint32_t)registers.RSTSR1 << 8) |
        ((uint32_t)registers.RSTSR2 << 24);
}

static void register_barrier(void)
{
    ++writes;
    if (registers.RSTSR0 == 0x8EU)
    {
        registers.RSTSR0 = 0U;
    }
    if (ignore_swrf_clear)
    {
        registers.RSTSR1 = 4U;
    }
}

#define __DSB() register_barrier()
#include "demo_reset_prepare.inc"

static void stage_reset_flags(uint32_t value)
{
    registers.RSTSR0 = (uint8_t)value;
    registers.RSTSR1 = (uint8_t)(value >> 8);
    registers.RSTSR2 = (uint8_t)(value >> 24);
    g_reset_late_status = value;
    g_demo_reset_prepare_status = 0U;
    writes = 0U;
}

int main(void)
{
    for (unsigned bit = 0; bit < 32U; ++bit)
    {
        assert(demo_secure_fault_status(UINT32_C(1) << bit) == (bit < 8U && bit != 6U));
    }
    assert(!demo_secure_fault_status(0U));
    puts("PASS SecureFault cause bits and SFARVALID-only classification");

    stage_reset_flags(THERMOSEAL_BOOT_PORF | THERMOSEAL_BOOT_SWRF);
    demo_prepare_next_reset();
    assert(g_demo_reset_prepare_status == 1U && writes == 3U);
    assert(g_reset_late_status == (THERMOSEAL_BOOT_PORF | THERMOSEAL_BOOT_SWRF));
    assert(thermoseal_reset_status_read() == THERMOSEAL_BOOT_CWSF);

    stage_reset_flags(THERMOSEAL_BOOT_CWSF);
    demo_prepare_next_reset();
    assert(g_demo_reset_prepare_status == 1U && writes == 0U);

    stage_reset_flags(0x00000201U);
    demo_prepare_next_reset();
    assert(g_demo_reset_prepare_status == 0U && writes == 0U);

    stage_reset_flags(THERMOSEAL_BOOT_PORF);
    g_reset_late_status = 0U;
    demo_prepare_next_reset();
    assert(g_demo_reset_prepare_status == 0U && writes == 0U);

    stage_reset_flags(THERMOSEAL_BOOT_PORF);
    g_boot_classification = THERMOSEAL_BOOT_INVALID;
    demo_prepare_next_reset();
    assert(g_demo_reset_prepare_status == 0U && writes == 0U);

    stage_reset_flags(THERMOSEAL_BOOT_CWSF | THERMOSEAL_BOOT_SWRF);
    g_boot_classification = 2U;
    ignore_swrf_clear = 1;
    demo_prepare_next_reset();
    assert(g_demo_reset_prepare_status == 2U && writes == 1U);
    puts("PASS reset flag preparation, evidence preservation and readback failure");
    return 0;
}
