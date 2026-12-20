#ifndef VECTOR_DATA_H
#define VECTOR_DATA_H
#ifdef __cplusplus
extern "C" {
#endif

#define VECTOR_DATA_IRQ_COUNT      (2)
#define BSP_ICU_VECTOR_NUM_ENTRIES (VECTOR_DATA_IRQ_COUNT)

void gpt_counter_overflow_isr(void);
void adc_scan_end_isr(void);

#define VECTOR_NUMBER_GPT0_COUNTER_OVERFLOW ((IRQn_Type)0)
#define GPT0_COUNTER_OVERFLOW_IRQn          ((IRQn_Type)0)
#define VECTOR_NUMBER_ADC0_SCAN_END         ((IRQn_Type)1)
#define ADC0_SCAN_END_IRQn                  ((IRQn_Type)1)

#ifdef __cplusplus
}
#endif
#endif
