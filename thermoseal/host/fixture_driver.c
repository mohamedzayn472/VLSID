/* Desktop fixture driver. Target builds must exclude this file. */
#include "../firmware/window.h"
#include <stdio.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

int main(void) {
#ifdef _WIN32
    if (_setmode(_fileno(stdout), _O_BINARY) == -1) return 1;
#endif
    ts_health health = {0};
    const ts_fit_config fit = {10000, 3.3, 12, 12};
    const ts_enrollment enrollment = {{10000, 400, 4}, {20, 70, 1}, 4, 0.5, 3};
    unsigned sequence, count;
    int fields;
    while ((fields = scanf("%u %u", &sequence, &count)) == 2) {
        if (!count || count > TS_MAX_SAMPLES) return 2;
        ts_window w = {.device=1, .boot=1, .sequence=sequence, .challenge=sequence,
                       .interval_us=500000, .flags=TS_SYNTHETIC, .count=(uint16_t)count};
        for (unsigned i = 0; i < count; ++i) {
            unsigned drive, adc;
            if (scanf("%u %u", &drive, &adc) != 2 || drive > 4095 || adc > 4095) return 2;
            w.samples[i] = (ts_sample){(uint16_t)drive, (uint16_t)adc};
        }
        ts_analyze(&w, &fit, &enrollment, &health);
        uint8_t payload[TS_MAX_PAYLOAD];
        size_t n = ts_encode(&w, payload, sizeof(payload));
        if (!n || fwrite(payload, 1, n, stdout) != n) return 3;
    }
    return fields == EOF && !ferror(stdin) && fflush(stdout) == 0 ? 0 : 4;
}
