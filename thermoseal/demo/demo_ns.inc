/* Included beside the proven SCI0 blocking TX helper. */
#include "uart_frame.h"

extern uint32_t thermoseal_get_version(void);
extern int32_t thermoseal_demo_capture_nsc(uint32_t challenge);
extern int32_t thermoseal_demo_copy_nsc(uint8_t *out, size_t capacity, size_t *length);

#define DEMO_STATUS_IDLE INT32_MIN
#define DEMO_STATUS_RUNNING (INT32_MIN + 1)

volatile uint32_t g_demo_challenge;
volatile uint32_t g_demo_trigger;
volatile uint32_t g_demo_gateway_version;
volatile int32_t g_demo_last_status;
static uint8_t packet[TS_UART_PACKET_CAPACITY];

static int32_t capture_and_send(uint32_t challenge)
{
    if (R_SCI_UART_Open(&g_h017_uart0_ctrl, &g_h017_uart0_cfg) != FSP_SUCCESS) return -1;
    int32_t status = thermoseal_demo_capture_nsc(challenge);
    if (status == 0)
    {
        size_t length = 0U;
        status = thermoseal_demo_copy_nsc(packet + TS_UART_PREFIX_SIZE,
                                          sizeof(packet) - TS_UART_PREFIX_SIZE, &length);
        if (status == 0)
        {
            uint32_t errors = 0U;
            uint32_t timeouts = 0U;
            const size_t packet_size = ts_uart_prefix_frame(packet, sizeof(packet), length);
            if (packet_size == 0U ||
                uart_write_blocking_ns((const char *)packet, packet_size, &errors, &timeouts))
                status = -2;
        }
    }
    const fsp_err_t close_status = R_SCI_UART_Close(&g_h017_uart0_ctrl);
    return status == 0 && close_status != FSP_SUCCESS ? -3 : status;
}

void hal_entry(void)
{
    g_demo_last_status = DEMO_STATUS_IDLE;
    g_demo_gateway_version = thermoseal_get_version();
    for (;;)
    {
        if (g_demo_trigger == 1U)
        {
            const uint32_t challenge = g_demo_challenge;
            g_demo_last_status = DEMO_STATUS_RUNNING;
            g_demo_trigger = 0U;
            g_demo_last_status = capture_and_send(challenge);
        }
    }
}
