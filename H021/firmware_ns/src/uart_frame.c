#include "uart_frame.h"
#include <string.h>

size_t ts_uart_prefix_frame(uint8_t *packet, size_t capacity, size_t frame_length) {
    const size_t frame_overhead = TS_HEADER_SIZE + TS_TAG_SIZE;
    if (!packet || capacity < TS_UART_PREFIX_SIZE ||
        frame_length > capacity - TS_UART_PREFIX_SIZE ||
        frame_length < frame_overhead + TS_SAMPLE_SIZE || frame_length > TS_MAX_FRAME) {
        return 0;
    }

    const uint8_t *frame = packet + TS_UART_PREFIX_SIZE;
    if (memcmp(frame, "TSW2", 4) != 0 || frame[4] != 2) return 0;

    size_t count = frame[6] | ((size_t)frame[7] << 8);
    if (count == 0 || count > TS_MAX_SAMPLES || frame_length != frame_overhead + TS_SAMPLE_SIZE * count) {
        return 0;
    }

    packet[0] = (uint8_t)frame_length;
    packet[1] = (uint8_t)(frame_length >> 8);
    return TS_UART_PREFIX_SIZE + frame_length;
}
