#ifndef VECTOR_DATA_H
#define VECTOR_DATA_H
#ifdef __cplusplus
extern "C" {
#endif

/* Slots 0..1 are Secure-owned (GPT0_COUNTER_OVERFLOW, ADC0_SCAN_END).
 * Non-Secure SCI0 uses slots 2..3 so IELSR/NVIC->ITNS[0] never collide. */
#define VECTOR_DATA_IRQ_COUNT      (12)
#define BSP_ICU_VECTOR_NUM_ENTRIES (VECTOR_DATA_IRQ_COUNT)

void sci_uart_txi_isr(void);
void sci_uart_tei_isr(void);

#define VECTOR_NUMBER_SCI0_TXI ((IRQn_Type)2)
#define SCI0_TXI_IRQn          ((IRQn_Type)2)
#define VECTOR_NUMBER_SCI0_TEI ((IRQn_Type)3)
#define SCI0_TEI_IRQn          ((IRQn_Type)3)

void iic_b_master_rxi_isr(void);
#define VECTOR_NUMBER_IICB0_RXI ((IRQn_Type)4)
#define IICB0_RXI_IRQn VECTOR_NUMBER_IICB0_RXI
void iic_b_master_txi_isr(void);
#define VECTOR_NUMBER_IICB0_TXI ((IRQn_Type)5)
#define IICB0_TXI_IRQn VECTOR_NUMBER_IICB0_TXI
void iic_b_master_tei_isr(void);
#define VECTOR_NUMBER_IICB0_TEI ((IRQn_Type)6)
#define IICB0_TEI_IRQn VECTOR_NUMBER_IICB0_TEI
void iic_b_master_eri_isr(void);
#define VECTOR_NUMBER_IICB0_ERI ((IRQn_Type)7)
#define IICB0_ERI_IRQn VECTOR_NUMBER_IICB0_ERI

void sci_uart_rxi_isr(void);
#define VECTOR_NUMBER_SCI9_RXI ((IRQn_Type)8)
#define SCI9_RXI_IRQn VECTOR_NUMBER_SCI9_RXI
#define VECTOR_NUMBER_SCI9_TXI ((IRQn_Type)9)
#define SCI9_TXI_IRQn VECTOR_NUMBER_SCI9_TXI
#define VECTOR_NUMBER_SCI9_TEI ((IRQn_Type)10)
#define SCI9_TEI_IRQn VECTOR_NUMBER_SCI9_TEI
void sci_uart_eri_isr(void);
#define VECTOR_NUMBER_SCI9_ERI ((IRQn_Type)11)
#define SCI9_ERI_IRQn VECTOR_NUMBER_SCI9_ERI

#ifdef __cplusplus
}
#endif
#endif
