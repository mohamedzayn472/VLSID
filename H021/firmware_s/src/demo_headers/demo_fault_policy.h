#ifndef THERMOSEAL_DEMO_FAULT_POLICY_H
#define THERMOSEAL_DEMO_FAULT_POLICY_H

#include <stdint.h>

/* Cortex-M33 SFSR bits 0-7 describe SecureFault causes except SFARVALID (bit 6). */
static inline int demo_secure_fault_status(uint32_t sfsr)
{
    return (sfsr & UINT32_C(0xBF)) != 0U;
}

#endif
