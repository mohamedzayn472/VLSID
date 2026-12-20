#include "bsp_api.h"
#include "vector_data.h"

#if VECTOR_DATA_IRQ_COUNT > 0
BSP_DONT_REMOVE const fsp_vector_t g_vector_table[BSP_ICU_VECTOR_NUM_ENTRIES] BSP_PLACE_IN_SECTION(BSP_SECTION_APPLICATION_VECTORS) = {
    [0] = NULL,             /* Secure-owned: GPT0_COUNTER_OVERFLOW */
    [1] = NULL,             /* Secure-owned: ADC0_SCAN_END */
    [2] = sci_uart_txi_isr, /* Non-Secure: SCI0_TXI */
    [3] = sci_uart_tei_isr, /* Non-Secure: SCI0_TEI */
    [4] = iic_b_master_rxi_isr,
    [5] = iic_b_master_txi_isr,
    [6] = iic_b_master_tei_isr,
    [7] = iic_b_master_eri_isr,
    [8] = sci_uart_rxi_isr,
    [9] = sci_uart_txi_isr,
    [10] = sci_uart_tei_isr,
    [11] = sci_uart_eri_isr,
};
#if BSP_FEATURE_ICU_HAS_IELSR
const bsp_interrupt_event_t g_interrupt_event_link_select[BSP_ICU_VECTOR_NUM_ENTRIES] = {
    [0] = (bsp_interrupt_event_t)0,
    [1] = (bsp_interrupt_event_t)0,
    [2] = BSP_PRV_VECT_ENUM(EVENT_SCI0_TXI, GROUP2),
    [3] = BSP_PRV_VECT_ENUM(EVENT_SCI0_TEI, GROUP3),
    [4] = BSP_PRV_VECT_ENUM(EVENT_IICB0_RXI, GROUP4),
    [5] = BSP_PRV_VECT_ENUM(EVENT_IICB0_TXI, GROUP5),
    [6] = BSP_PRV_VECT_ENUM(EVENT_IICB0_TEI, GROUP6),
    [7] = BSP_PRV_VECT_ENUM(EVENT_IICB0_ERI, GROUP7),
    [8] = BSP_PRV_VECT_ENUM(EVENT_SCI9_RXI, GROUP8),
    [9] = BSP_PRV_VECT_ENUM(EVENT_SCI9_TXI, GROUP9),
    [10] = BSP_PRV_VECT_ENUM(EVENT_SCI9_TEI, GROUP10),
    [11] = BSP_PRV_VECT_ENUM(EVENT_SCI9_ERI, GROUP11),
};
#endif
#endif
