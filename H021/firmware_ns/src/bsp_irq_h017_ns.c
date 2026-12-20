#define bsp_irq_cfg bsp_irq_cfg_generic
void bsp_irq_cfg_generic(void);
#include "../ra/fsp/src/bsp/mcu/all/bsp_irq.c"
#undef bsp_irq_cfg

#if !defined(_RA_TZ_NONSECURE) || BSP_ICU_VECTOR_NUM_ENTRIES != 12
#error R2 requires the Non-Secure twelve-slot vector configuration.
#endif

void bsp_irq_cfg(void);
void bsp_irq_cfg(void)
{
    /* Slots 0 and 1 are configured by Secure startup. */
    R_ICU->IELSR[VECTOR_NUMBER_SCI0_TXI] = g_interrupt_event_link_select[VECTOR_NUMBER_SCI0_TXI];
    R_ICU->IELSR[VECTOR_NUMBER_SCI0_TEI] = g_interrupt_event_link_select[VECTOR_NUMBER_SCI0_TEI];
    for (uint32_t slot = 4U; slot < 12U; ++slot)
    {
        R_ICU->IELSR[slot] = g_interrupt_event_link_select[slot];
    }
}