#ifndef DEMO_P3_H
#define DEMO_P3_H
#include <stdint.h>
/* Pure sequencing core shared by the target adapter and native tests. */
typedef struct {
    uint32_t starts, pairs;
    uint16_t kept0;
    uint8_t stage, busy;
} demo_p3_t;
static inline int demo_p3_begin(volatile demo_p3_t *p) {
    if (p->busy) return 0;
    p->stage = 0U; p->busy = 1U; return 1;
}
static inline uint16_t demo_p3_mask(const volatile demo_p3_t *p) {
    return p->stage < 2U ? 1U : 2U;
}
/* Return -1 for an unexpected callback, 0 for another conversion, 1 for a pair. */
static inline int demo_p3_accept(volatile demo_p3_t *p, uint16_t v, uint16_t *a0, uint16_t *a1) {
    if (!p->busy || p->stage > 3U) return -1;
    if (p->stage == 1U) p->kept0 = v;
    if (p->stage == 3U) {
        *a0 = p->kept0; *a1 = v; p->busy = 0U; ++p->pairs; return 1;
    }
    ++p->stage; return 0;
}
#endif
