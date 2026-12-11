#include "provision.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define BASE 0x08000000U
#define SIZE 4096U

typedef struct
{
    uint8_t bytes[SIZE];
    unsigned reads, blanks, writes, erases;
    unsigned stop_write, persist_bytes, fail_read, fail_blank;
    int corrupt_write;
    int normal_startup;
} mock_flash;

static const uint32_t expected_addresses[] = {
    TS_BOARD_BOOT_SLOT_A_ADDR, TS_BOARD_BOOT_SLOT_A_ADDR + 60U,
    TS_BOARD_KEY_SLOT_A_ADDR, TS_BOARD_KEY_SLOT_A_ADDR + 60U
};

static void seed(mock_flash *flash)
{
    memset(flash, 0, sizeof(*flash));
    /* Nonempty legacy log, journal and adjacent blocks throughout the backup. */
    for (unsigned i = 0U; i < SIZE; ++i) flash->bytes[i] = (uint8_t)(i * 17U + 3U);
    memset(flash->bytes + (TS_BOARD_KEY_SLOT_A_ADDR - BASE), 0xff, 4U * 64U);
}

static int read_flash(void *context, uint32_t addr, void *out, size_t size)
{
    mock_flash *flash = context;
    assert(addr >= TS_BOARD_KEY_SLOT_A_ADDR && addr + size <= TS_BOARD_BOOT_SLOT_B_ADDR + 64U);
    if (++flash->reads == flash->fail_read) return -1;
    memcpy(out, flash->bytes + (addr - BASE), size);
    return 0;
}

static int blank_flash(void *context, uint32_t addr, int *blank)
{
    mock_flash *flash = context;
    assert(addr >= TS_BOARD_KEY_SLOT_A_ADDR && addr <= TS_BOARD_BOOT_SLOT_B_ADDR && addr % 64U == 0U);
    if (++flash->blanks == flash->fail_blank) return -1;
    *blank = 1;
    for (unsigned i = 0U; i < 64U; ++i)
        if (flash->bytes[addr - BASE + i] != 0xffU) *blank = 0;
    return 0;
}

static int write_flash(void *context, uint32_t addr, const void *value, size_t size)
{
    mock_flash *flash = context;
    if (!flash->normal_startup)
    {
        assert(flash->writes < 4U && addr == expected_addresses[flash->writes]);
        assert(size == (flash->writes % 2U == 0U ? 60U : 4U));
    }
    else
        assert(addr == TS_BOARD_BOOT_SLOT_B_ADDR || addr == TS_BOARD_BOOT_SLOT_B_ADDR + 60U);
    ++flash->writes;
    const uint8_t *bytes = value;
    const int cut = flash->writes == flash->stop_write;
    unsigned limit = cut && flash->persist_bytes < size ? flash->persist_bytes : (unsigned)size;
    for (unsigned i = 0U; i < limit; ++i)
    {
        uint8_t *target = &flash->bytes[addr - BASE + i];
        assert((*target & bytes[i]) == bytes[i]);
        *target = bytes[i];
    }
    if (flash->corrupt_write) flash->bytes[addr - BASE] ^= 1U;
    return cut ? -1 : 0;
}

static int erase_flash(void *context, uint32_t addr)
{
    mock_flash *flash = context;
    assert(flash->normal_startup && addr == TS_BOARD_BOOT_SLOT_B_ADDR);
    ++flash->erases;
    memset(flash->bytes + (addr - BASE), 0xff, 64U);
    return 0;
}

static sensor_flash_hal_t hal(mock_flash *flash)
{
    const sensor_flash_hal_t io = {read_flash, blank_flash, erase_flash, write_flash, flash};
    return io;
}

static void check_protected(const mock_flash *before, const mock_flash *after)
{
    assert(memcmp(before->bytes, after->bytes, 0xe00U) == 0);
    assert(memcmp(before->bytes + 0xe40U, after->bytes + 0xe40U, 64U) == 0);
    assert(memcmp(before->bytes + 0xec0U, after->bytes + 0xec0U, SIZE - 0xec0U) == 0);
    assert(after->erases == 0U);
}

static void save(const char *path, const mock_flash *flash)
{
    FILE *file = fopen(path, "wb");
    assert(file && fwrite(flash->bytes, 1, SIZE, file) == SIZE && fclose(file) == 0);
}

int main(int argc, char **argv)
{
    assert(argc == 4);
    demo_provision_request request = {.device_id = 42U, .key_version = 7U, .initial_boot_id = 21U};
    FILE *key = fopen(argv[1], "rb");
    assert(key && fread(request.key, 1, sizeof(request.key), key) == sizeof(request.key));
    assert(fgetc(key) == EOF && fclose(key) == 0);
    mock_flash baseline, flash;
    seed(&baseline);
    sensor_flash_hal_t io = hal(&flash);

    flash = baseline;
    demo_provision_request bad = request;
    memset(bad.key, 0, sizeof(bad.key));
    assert(demo_provision_new(&io, &bad) == DEMO_PROVISION_INVALID);
    for (uint8_t i = 0U; i < sizeof(bad.key); ++i) bad.key[i] = i;
    assert(demo_provision_new(&io, &bad) == DEMO_PROVISION_INVALID);
    bad = request;
    bad.initial_boot_id = UINT32_MAX;
    assert(demo_provision_new(&io, &bad) == DEMO_PROVISION_INVALID);
    assert(!flash.blanks && !flash.writes);
    for (unsigned slot = 0U; slot < 4U; ++slot)
    {
        flash = baseline;
        flash.bytes[0xe00U + 64U * slot] = 0x00U;
        assert(demo_provision_new(&io, &request) == DEMO_PROVISION_OCCUPIED && flash.writes == 0U);
        flash = baseline;
        flash.fail_blank = slot + 1U;
        assert(demo_provision_new(&io, &request) == DEMO_PROVISION_IO && flash.writes == 0U);
    }
    puts("PASS every occupied signer slot, physical blank-check failure and invalid key rejected before writes");

    unsigned scenarios = 0U;
    for (unsigned stop = 1U; stop <= 4U; ++stop)
    {
        const unsigned size = stop % 2U ? 60U : 4U;
        for (unsigned persisted = 0U; persisted <= size; persisted += 2U)
        {
            flash = baseline;
            flash.stop_write = stop;
            flash.persist_bytes = persisted;
            assert(demo_provision_new(&io, &request) == DEMO_PROVISION_IO && flash.writes == stop);
            check_protected(&baseline, &flash);
            ts_board_prov_slot_t selected;
            const sensor_store_err_t result = sensor_key_load_active(
                &io, TS_BOARD_KEY_SLOT_A_ADDR, TS_BOARD_KEY_SLOT_B_ADDR, 0, &selected);
            /* Only a physically completed final commit can leave an active key. */
            assert((result == SENSOR_STORE_OK) == (stop == 4U && persisted == size));
            if (stop > 1U || persisted > 0U)
                assert(demo_provision_new(&io, &request) == DEMO_PROVISION_OCCUPIED && flash.writes == stop);
            demo_provision_scrub(&selected, sizeof(selected));
            ++scenarios;
        }
    }
    for (unsigned read = 1U; read <= 4U; ++read)
    {
        flash = baseline;
        flash.fail_read = read;
        assert(demo_provision_new(&io, &request) == DEMO_PROVISION_IO && flash.writes == read);
        check_protected(&baseline, &flash);
    }
    flash = baseline;
    flash.corrupt_write = 1;
    assert(demo_provision_new(&io, &request) == DEMO_PROVISION_READBACK && flash.writes == 1U);
    check_protected(&baseline, &flash);
    printf("PASS %u interrupted-write cases, four failed readbacks and corruption preserve all protected bytes\n", scenarios);

    flash = baseline;
    assert(demo_provision_new(&io, &request) == DEMO_PROVISION_DONE && flash.writes == 4U);
    check_protected(&baseline, &flash);
    save(argv[2], &baseline);
    save(argv[3], &flash);
    flash.normal_startup = 1;
    sensor_runtime_auth_t auth;
    assert(sensor_startup_prepare(&io, 0, 0, &auth) == SENSOR_STORE_OK);
    assert(auth.signing_enabled && auth.boot_id == 22U && auth.device_id == request.device_id &&
           auth.key_version == request.key_version && memcmp(auth.key, request.key, 32U) == 0);
    assert(memcmp(baseline.bytes, flash.bytes, 0xe00U) == 0);
    assert(memcmp(baseline.bytes + 0xf00U, flash.bytes + 0xf00U, SIZE - 0xf00U) == 0);
    sensor_auth_scrub(&auth);
    demo_provision_scrub(&request, sizeof(request));
    puts("PASS completed records load in real signer and first normal boot reserves the next ID");
    return 0;
}
