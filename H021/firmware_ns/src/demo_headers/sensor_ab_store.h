#ifndef THERMOSEAL_SENSOR_AB_STORE_H
#define THERMOSEAL_SENSOR_AB_STORE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define TS_BOARD_KEY_SLOT_A_ADDR   (0x08000E00UL)
#define TS_BOARD_KEY_SLOT_B_ADDR   (0x08000E40UL)
#define TS_BOARD_BOOT_SLOT_A_ADDR  (0x08000E80UL)
#define TS_BOARD_BOOT_SLOT_B_ADDR  (0x08000EC0UL)

#define TS_BOARD_BOOT_MAGIC        (0x54534249UL) /* "TSBI" */
#define TS_BOARD_BOOT_COMMIT       (0x42434D54UL) /* "BCMT" */
#define TS_BOARD_PROV_MAGIC        (0x54534B50UL) /* "TSKP" */
#define TS_BOARD_PROV_COMMIT       (0x4B434D54UL) /* "KCMT" */

typedef enum {
    SENSOR_STORE_OK = 0,
    SENSOR_STORE_ERR_INVALID_ARG = -1,
    SENSOR_STORE_ERR_IO = -2,
    SENSOR_STORE_ERR_UNPROVISIONED = -3,
    SENSOR_STORE_ERR_CORRUPT = -4,
    SENSOR_STORE_ERR_EXHAUSTED = -5,
    SENSOR_STORE_ERR_KEY_REVOKED = -6,
    SENSOR_STORE_ERR_KEY_INVALID = -7
} sensor_store_err_t;

typedef struct {
    uint32_t magic;
    uint16_t version;
    uint16_t reserved;
    uint32_t boot_id;
    uint32_t pad;
    uint64_t generation;
    uint8_t  unused[32];
    uint32_t crc32;
    uint32_t commit;
} ts_board_boot_slot_t;

typedef struct {
    uint32_t magic;
    uint16_t version;
    uint8_t  revoked;
    uint8_t  reserved;
    uint32_t device_id;
    uint32_t key_version;
    uint64_t prov_generation;
    uint8_t  key[32];
    uint32_t crc32;
    uint32_t commit;
} ts_board_prov_slot_t;

typedef struct {
    int (*read)(void *ctx, uint32_t addr, void *out, size_t len);
    int (*blank_check_64b)(void *ctx, uint32_t block_addr, int *out_is_blank);
    int (*erase_64b)(void *ctx, uint32_t block_addr);
    int (*write_4b)(void *ctx, uint32_t addr, const void *data, size_t len);
    void *ctx;
} sensor_flash_hal_t;

typedef struct {
    uint32_t device_id;
    uint32_t key_version;
    uint32_t boot_id;
    uint8_t  key[32];
    uint8_t  signing_enabled;
} sensor_runtime_auth_t;

uint32_t sensor_store_crc32(const void *data, size_t len);

sensor_store_err_t sensor_boot_reserve(const sensor_flash_hal_t *hal,
                                       uint32_t slot_a_addr,
                                       uint32_t slot_b_addr,
                                       int allow_blank_genesis,
                                       uint32_t *out_boot_id);

sensor_store_err_t sensor_key_load_active(const sensor_flash_hal_t *hal,
                                          uint32_t slot_a_addr,
                                          uint32_t slot_b_addr,
                                          int allow_public_fixture_key,
                                          ts_board_prov_slot_t *out_slot);

sensor_store_err_t sensor_startup_prepare(const sensor_flash_hal_t *hal,
                                          int allow_blank_genesis,
                                          int allow_public_fixture_key,
                                          sensor_runtime_auth_t *out_auth);

void sensor_auth_scrub(sensor_runtime_auth_t *auth);

#ifdef __cplusplus
}
#endif

#endif /* THERMOSEAL_SENSOR_AB_STORE_H */
