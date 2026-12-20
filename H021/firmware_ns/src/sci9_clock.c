#include "bsp_api.h"
#include "sci9_clock.h"

#ifndef _RA_TZ_NONSECURE
#error Non-secure build required
#endif

void SysTick_Handler(void);
static volatile uint32_t milliseconds;

void SysTick_Handler(void)
{
    ++milliseconds;
}

uint32_t sci9_now_ms(void)
{
    return milliseconds;
}

uint32_t sci9_clock_init(void)
{
    if (__get_IPSR() != 0U ||
        __get_PRIMASK() != 0U)
    {
        return 1U;
    }

    if (SystemCoreClock != 200000000U)
    {
        return 2U;
    }

    if (SysTick->CTRL &
        (SysTick_CTRL_ENABLE_Msk |
         SysTick_CTRL_TICKINT_Msk))
    {
        return 3U;
    }

    if (SCB->ICSR & SCB_ICSR_PENDSTSET_Msk)
    {
        return 4U;
    }

    milliseconds = 0U;

    if (SysTick_Config(SystemCoreClock / 1000U))
    {
        return 5U;
    }

    return 0U;
}
