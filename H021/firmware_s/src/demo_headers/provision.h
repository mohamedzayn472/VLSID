#ifndef THERMOSEAL_DEMO_PROVISION_H
#define THERMOSEAL_DEMO_PROVISION_H

#include "sensor_ab_store.h"

enum demo_provision_status
{
    DEMO_PROVISION_INVALID = -1,
    DEMO_PROVISION_OCCUPIED = -2,
    DEMO_PROVISION_IO = -3,
    DEMO_PROVISION_READBACK = -4,
    DEMO_PROVISION_READY = 0x52454144,
    DEMO_PROVISION_BUSY = 0x42555359,
    DEMO_PROVISION_DONE = 0x444F4E45
};

#define DEMO_PROVISION_START 0x50525631U
#define DEMO_PROVISION_BLOCK_SIZE 64U
#define DEMO_PROVISION_COMMIT_OFFSET 60U

typedef struct
{
    uint32_t device_id;
    uint32_t key_version;
    uint32_t initial_boot_id;
    uint8_t key[32];
} demo_provision_request;

typedef struct
{
    int32_t status;
    uint32_t trigger;
    demo_provision_request request;
} demo_provision_mailbox;

void demo_provision_scrub(volatile void *data, size_t size);
int32_t demo_provision_new(const sensor_flash_hal_t *flash, const demo_provision_request *request);

#endif
