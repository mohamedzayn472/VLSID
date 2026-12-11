#include "provision.h"
#include <string.h>

_Static_assert(sizeof(demo_provision_request) == 44U, "Unexpected debugger request size");
_Static_assert(offsetof(demo_provision_mailbox, request) == 8U, "Unexpected mailbox layout");
_Static_assert(sizeof(demo_provision_mailbox) == 52U, "Unexpected mailbox size");
_Static_assert(sizeof(ts_board_prov_slot_t) == 64U && sizeof(ts_board_boot_slot_t) == 64U,
               "Unexpected signer record sizes");
_Static_assert(offsetof(ts_board_prov_slot_t, crc32) == 56U && offsetof(ts_board_boot_slot_t, crc32) == 56U,
               "Unexpected CRC field layout");
_Static_assert(offsetof(ts_board_prov_slot_t, commit) == DEMO_PROVISION_COMMIT_OFFSET &&
               offsetof(ts_board_boot_slot_t, commit) == DEMO_PROVISION_COMMIT_OFFSET,
               "Unexpected commit layout");

void demo_provision_scrub(volatile void *data, size_t size)
{
    volatile uint8_t *bytes = data;
    while (size-- != 0U) *bytes++ = 0U;
}

static int valid_request(const demo_provision_request *request)
{
    if (!request || request->device_id == 0U || request->key_version == 0U ||
        request->initial_boot_id == 0U || request->initial_boot_id >= UINT32_MAX - 1U)
        return 0;
    uint8_t nonzero = 0U;
    uint8_t different = 0U;
    for (uint8_t i = 0U; i < sizeof(request->key); ++i)
    {
        nonzero |= request->key[i];
        different |= request->key[i] ^ i;
    }
    return nonzero != 0U && different != 0U;
}

static int32_t require_blank_slots(const sensor_flash_hal_t *flash)
{
    const uint32_t slots[] = {TS_BOARD_KEY_SLOT_A_ADDR, TS_BOARD_KEY_SLOT_B_ADDR,
                              TS_BOARD_BOOT_SLOT_A_ADDR, TS_BOARD_BOOT_SLOT_B_ADDR};
    for (size_t i = 0U; i < sizeof(slots) / sizeof(slots[0]); ++i)
    {
        int blank = 0;
        if (flash->blank_check_64b(flash->ctx, slots[i], &blank) != 0)
            return DEMO_PROVISION_IO;
        if (!blank) return DEMO_PROVISION_OCCUPIED;
    }
    return DEMO_PROVISION_DONE;
}

static int32_t commit_record(const sensor_flash_hal_t *flash, uint32_t addr, const void *record)
{
    const size_t payload = DEMO_PROVISION_COMMIT_OFFSET;
    const size_t commit_size = DEMO_PROVISION_BLOCK_SIZE - payload;
    const uint8_t *data = record;
    uint8_t check[DEMO_PROVISION_BLOCK_SIZE] = {0};
    int32_t result = DEMO_PROVISION_IO;
    if (flash->write_4b(flash->ctx, addr, data, payload) == 0 &&
        flash->read(flash->ctx, addr, check, sizeof(check)) == 0)
    {
        const uint8_t blank_commit[] = {0xffU, 0xffU, 0xffU, 0xffU};
        if (memcmp(data, check, payload) != 0 || memcmp(check + payload, blank_commit, commit_size) != 0)
            result = DEMO_PROVISION_READBACK;
        else if (flash->write_4b(flash->ctx, addr + payload, data + payload, commit_size) == 0 &&
                 flash->read(flash->ctx, addr, check, sizeof(check)) == 0)
            result = memcmp(data, check, sizeof(check)) == 0 ? DEMO_PROVISION_DONE : DEMO_PROVISION_READBACK;
    }
    demo_provision_scrub(check, sizeof(check));
    return result;
}

int32_t demo_provision_new(const sensor_flash_hal_t *flash, const demo_provision_request *request)
{
    if (!flash || !flash->read || !flash->blank_check_64b || !flash->write_4b || !valid_request(request))
        return DEMO_PROVISION_INVALID;
    int32_t status = require_blank_slots(flash);
    if (status != DEMO_PROVISION_DONE) return status;

    ts_board_boot_slot_t boot = {0};
    boot.magic = TS_BOARD_BOOT_MAGIC;
    boot.version = 1U;
    boot.boot_id = request->initial_boot_id;
    boot.generation = 1U;
    boot.commit = TS_BOARD_BOOT_COMMIT;
    boot.crc32 = sensor_store_crc32(&boot, offsetof(ts_board_boot_slot_t, crc32));
    status = commit_record(flash, TS_BOARD_BOOT_SLOT_A_ADDR, &boot);
    if (status != DEMO_PROVISION_DONE) return status;

    /* Activate the identity only after the initial boot counter is committed. */
    ts_board_prov_slot_t key = {0};
    key.magic = TS_BOARD_PROV_MAGIC;
    key.version = 1U;
    key.device_id = request->device_id;
    key.key_version = request->key_version;
    key.prov_generation = 1U;
    key.commit = TS_BOARD_PROV_COMMIT;
    memcpy(key.key, request->key, sizeof(key.key));
    key.crc32 = sensor_store_crc32(&key, offsetof(ts_board_prov_slot_t, crc32));
    status = commit_record(flash, TS_BOARD_KEY_SLOT_A_ADDR, &key);
    demo_provision_scrub(&key, sizeof(key));
    return status;
}
