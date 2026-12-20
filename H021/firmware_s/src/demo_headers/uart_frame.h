#ifndef THERMOSEAL_UART_FRAME_H
#define THERMOSEAL_UART_FRAME_H

#include "../../firmware/capture.h"

#define TS_UART_PREFIX_SIZE 2u
#define TS_UART_PACKET_CAPACITY (TS_UART_PREFIX_SIZE + TS_MAX_FRAME)

/* Copy the sealed frame into packet + TS_UART_PREFIX_SIZE before calling.
   Returns the transfer size, or 0 if the complete frame has an invalid shape. */
size_t ts_uart_prefix_frame(uint8_t *packet, size_t capacity, size_t frame_length);

#endif
