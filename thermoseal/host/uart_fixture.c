/* Native interoperability fixture. Do not include in either target image. */
#include "../ra6e2_trustzone/non_secure/uart_frame.h"
#include <stdio.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

int main(void) {
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) == -1 ||
        _setmode(_fileno(stdout), _O_BINARY) == -1) return 1;
#endif

    uint8_t packet[TS_UART_PACKET_CAPACITY + 1u];
    size_t n = fread(packet + TS_UART_PREFIX_SIZE, 1,
                     sizeof packet - TS_UART_PREFIX_SIZE, stdin);
    if (ferror(stdin)) return 1;

    size_t transfer = ts_uart_prefix_frame(packet, TS_UART_PACKET_CAPACITY, n);
    if (!transfer) return 2;
    return fwrite(packet, 1, transfer, stdout) == transfer && fflush(stdout) == 0 ? 0 : 1;
}
