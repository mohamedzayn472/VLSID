#include "bsp_api.h"
#include "vector_data.h"

#if VECTOR_DATA_IRQ_COUNT > 0
BSP_DONT_REMOVE const fsp_vector_t g_vector_table[BSP_ICU_VECTOR_NUM_ENTRIES] BSP_PLACE_IN_SECTION(BSP_SECTION_APPLICATION_VECTORS) = {
    [0] = gpt_counter_overflow_isr,
    [1] = adc_scan_end_isr,
};
#if BSP_FEATURE_ICU_HAS_IELSR
const bsp_interrupt_event_t g_interrupt_event_link_select[BSP_ICU_VECTOR_NUM_ENTRIES] = {
    [0] = BSP_PRV_VECT_ENUM(EVENT_GPT0_COUNTER_OVERFLOW, GROUP0),
    [1] = BSP_PRV_VECT_ENUM(EVENT_ADC0_SCAN_END, GROUP1),
};
#endif
#endif
