#include "sensor_ab_store.h"
#include <string.h>

static void zeroize_mem(void *ptr, size_t len) {
    volatile uint8_t *p = (volatile uint8_t *)ptr;
    while (len--) {
        *p++ = 0U;
    }
}

uint32_t sensor_store_crc32(const void *data, size_t len) {
    const uint8_t *b = (const uint8_t *)data;
    uint32_t c = 0xFFFFFFFFU;
    for (size_t i = 0U; i < len; ++i) {
        c ^= b[i];
        for (int bit = 0; bit < 8; ++bit) {
            c = (c & 1U) ? ((c >> 1) ^ 0xEDB88320U) : (c >> 1);
        }
    }
    return c ^ 0xFFFFFFFFU;
}

static int is_all_zero_key(const uint8_t key[32]) {
    uint8_t acc = 0U;
    for (size_t i = 0U; i < 32U; ++i) {
        acc |= key[i];
    }
    return acc == 0U;
}

static int is_public_fixture_key(const uint8_t key[32]) {
    for (size_t i = 0U; i < 32U; ++i) {
        if (key[i] != (uint8_t)i) {
            return 0;
        }
    }
    return 1;
}

static int validate_boot_slot(const ts_board_boot_slot_t *s) {
    if (s->magic != TS_BOARD_BOOT_MAGIC || s->version != 1U ||
        s->commit != TS_BOARD_BOOT_COMMIT || s->boot_id == 0U ||
        s->generation == 0ULL) {
        return 0;
    }
    return sensor_store_crc32(s, offsetof(ts_board_boot_slot_t, crc32)) == s->crc32;
}

static int validate_prov_slot(const ts_board_prov_slot_t *s) {
    if (s->magic != TS_BOARD_PROV_MAGIC || s->version != 1U ||
        s->commit != TS_BOARD_PROV_COMMIT || s->device_id == 0U ||
        s->key_version == 0U || s->prov_generation == 0ULL) {
        return 0;
    }
    return sensor_store_crc32(s, offsetof(ts_board_prov_slot_t, crc32)) == s->crc32;
}

static sensor_store_err_t commit_64b_slot(const sensor_flash_hal_t *hal,
                                          uint32_t target_addr,
                                          const uint8_t rec[64]) {
    uint8_t rb[64];
    if (hal->erase_64b(hal->ctx, target_addr) != 0) {
        return SENSOR_STORE_ERR_IO;
    }
    /* Write bytes 0..59 (payload + CRC) first, verify, then write commit word 60..63 last. */
    if (hal->write_4b(hal->ctx, target_addr, rec, 60U) != 0) {
        return SENSOR_STORE_ERR_IO;
    }
    if (hal->read(hal->ctx, target_addr, rb, 60U) != 0 || memcmp(rb, rec, 60U) != 0) {
        return SENSOR_STORE_ERR_IO;
    }
    if (hal->write_4b(hal->ctx, target_addr + 60U, rec + 60U, 4U) != 0) {
        return SENSOR_STORE_ERR_IO;
    }
    if (hal->read(hal->ctx, target_addr + 60U, rb + 60U, 4U) != 0 ||
        memcmp(rb + 60U, rec + 60U, 4U) != 0) {
        return SENSOR_STORE_ERR_IO;
    }
    return SENSOR_STORE_OK;
}

sensor_store_err_t sensor_boot_reserve(const sensor_flash_hal_t *hal,
                                       uint32_t slot_a_addr,
                                       uint32_t slot_b_addr,
                                       int allow_blank_genesis,
                                       uint32_t *out_boot_id) {
    if (!hal || !hal->read || !hal->blank_check_64b || !hal->erase_64b ||
        !hal->write_4b || !out_boot_id || (slot_a_addr % 64U) != 0U ||
        (slot_b_addr % 64U) != 0U || slot_a_addr == slot_b_addr) {
        return SENSOR_STORE_ERR_INVALID_ARG;
    }
    *out_boot_id = 0U;

    int blank_a = 0, blank_b = 0;
    if (hal->blank_check_64b(hal->ctx, slot_a_addr, &blank_a) != 0 ||
        hal->blank_check_64b(hal->ctx, slot_b_addr, &blank_b) != 0) {
        return SENSOR_STORE_ERR_IO;
    }

    ts_board_boot_slot_t a, b;
    int va = 0, vb = 0;
    if (!blank_a) {
        if (hal->read(hal->ctx, slot_a_addr, &a, sizeof(a)) != 0) {
            return SENSOR_STORE_ERR_IO;
        }
        va = validate_boot_slot(&a);
    }
    if (!blank_b) {
        if (hal->read(hal->ctx, slot_b_addr, &b, sizeof(b)) != 0) {
            return SENSOR_STORE_ERR_IO;
        }
        vb = validate_boot_slot(&b);
    }

    /* Committed-but-corrupt history must not roll a counter backwards. */
    if ((!blank_a && !va && a.commit == TS_BOARD_BOOT_COMMIT) ||
        (!blank_b && !vb && b.commit == TS_BOARD_BOOT_COMMIT)) return SENSOR_STORE_ERR_CORRUPT;
    if (va && vb && ((a.generation == b.generation && memcmp(&a, &b, sizeof(a)) != 0) ||
        (a.generation > b.generation && a.boot_id <= b.boot_id) ||
        (b.generation > a.generation && b.boot_id <= a.boot_id))) return SENSOR_STORE_ERR_CORRUPT;

    ts_board_boot_slot_t next;
    memset(&next, 0, sizeof(next));
    next.magic = TS_BOARD_BOOT_MAGIC;
    next.version = 1U;
    next.commit = TS_BOARD_BOOT_COMMIT;

    uint32_t target = slot_a_addr;
    if (va || vb) {
        const ts_board_boot_slot_t *cur = NULL;
        if (va && (!vb || a.generation >= b.generation)) {
            cur = &a;
            target = slot_b_addr;
        } else {
            cur = &b;
            target = slot_a_addr;
        }
        if (cur->boot_id == UINT32_MAX || cur->generation == UINT64_MAX) {
            return SENSOR_STORE_ERR_EXHAUSTED;
        }
        next.boot_id = cur->boot_id + 1U;
        next.generation = cur->generation + 1ULL;
    } else if (blank_a && blank_b) {
        if (!allow_blank_genesis) {
            return SENSOR_STORE_ERR_UNPROVISIONED;
        }
        next.boot_id = 1U;
        next.generation = 1ULL;
        target = slot_a_addr;
    } else {
        /* Non-blank invalid history in both slots -> fail closed, never reset to 1. */
        return SENSOR_STORE_ERR_CORRUPT;
    }

    next.crc32 = sensor_store_crc32(&next, offsetof(ts_board_boot_slot_t, crc32));
    sensor_store_err_t err = commit_64b_slot(hal, target, (const uint8_t *)&next);
    if (err != SENSOR_STORE_OK) {
        return err;
    }
    *out_boot_id = next.boot_id;
    return SENSOR_STORE_OK;
}

sensor_store_err_t sensor_key_load_active(const sensor_flash_hal_t *hal,
                                          uint32_t slot_a_addr,
                                          uint32_t slot_b_addr,
                                          int allow_public_fixture_key,
                                          ts_board_prov_slot_t *out_slot) {
    if (!hal || !hal->read || !hal->blank_check_64b || !out_slot ||
        (slot_a_addr % 64U) != 0U || (slot_b_addr % 64U) != 0U ||
        slot_a_addr == slot_b_addr) {
        return SENSOR_STORE_ERR_INVALID_ARG;
    }
    zeroize_mem(out_slot, sizeof(*out_slot));

    int blank_a = 0, blank_b = 0;
    if (hal->blank_check_64b(hal->ctx, slot_a_addr, &blank_a) != 0 ||
        hal->blank_check_64b(hal->ctx, slot_b_addr, &blank_b) != 0) {
        return SENSOR_STORE_ERR_IO;
    }

    ts_board_prov_slot_t a, b;
    memset(&a, 0, sizeof(a));
    memset(&b, 0, sizeof(b));
    int va = 0, vb = 0;
    if (!blank_a) {
        if (hal->read(hal->ctx, slot_a_addr, &a, sizeof(a)) != 0) {
            zeroize_mem(&a, sizeof(a));
            return SENSOR_STORE_ERR_IO;
        }
        va = validate_prov_slot(&a);
    }
    if (!blank_b) {
        if (hal->read(hal->ctx, slot_b_addr, &b, sizeof(b)) != 0) {
            zeroize_mem(&a, sizeof(a));
            zeroize_mem(&b, sizeof(b));
            return SENSOR_STORE_ERR_IO;
        }
        vb = validate_prov_slot(&b);
    }

    sensor_store_err_t res = SENSOR_STORE_OK;
    ts_board_prov_slot_t sel;
    memset(&sel, 0, sizeof(sel));

    /* A committed corrupt or ambiguous key must not silently select an older key. */
    if ((!blank_a && !va && a.commit == TS_BOARD_PROV_COMMIT) ||
        (!blank_b && !vb && b.commit == TS_BOARD_PROV_COMMIT) ||
        (va && vb && a.prov_generation == b.prov_generation && memcmp(&a, &b, sizeof(a)) != 0)) {
        res = SENSOR_STORE_ERR_CORRUPT;
    } else if (!va && !vb) {
        res = (blank_a && blank_b) ? SENSOR_STORE_ERR_UNPROVISIONED : SENSOR_STORE_ERR_CORRUPT;
    } else {
        if (va && (!vb || a.prov_generation >= b.prov_generation)) {
            sel = a;
        } else {
            sel = b;
        }
        if (sel.revoked != 0U) {
            /* Newer revoked record MUST block fallback to older unrevoked slot. */
            res = SENSOR_STORE_ERR_KEY_REVOKED;
        } else if (is_all_zero_key(sel.key) ||
                   (!allow_public_fixture_key && is_public_fixture_key(sel.key))) {
            res = SENSOR_STORE_ERR_KEY_INVALID;
        } else {
            *out_slot = sel;
        }
    }

    zeroize_mem(&a, sizeof(a));
    zeroize_mem(&b, sizeof(b));
    zeroize_mem(&sel, sizeof(sel));
    return res;
}

sensor_store_err_t sensor_startup_prepare(const sensor_flash_hal_t *hal,
                                          int allow_blank_genesis,
                                          int allow_public_fixture_key,
                                          sensor_runtime_auth_t *out_auth) {
    if (!hal || !out_auth) {
        return SENSOR_STORE_ERR_INVALID_ARG;
    }
    sensor_auth_scrub(out_auth);

    ts_board_prov_slot_t key_slot;
    sensor_store_err_t kerr = sensor_key_load_active(
        hal, TS_BOARD_KEY_SLOT_A_ADDR, TS_BOARD_KEY_SLOT_B_ADDR,
        allow_public_fixture_key, &key_slot);
    if (kerr != SENSOR_STORE_OK) {
        zeroize_mem(&key_slot, sizeof(key_slot));
        return kerr;
    }

    uint32_t boot_id = 0U;
    sensor_store_err_t berr = sensor_boot_reserve(
        hal, TS_BOARD_BOOT_SLOT_A_ADDR, TS_BOARD_BOOT_SLOT_B_ADDR,
        allow_blank_genesis, &boot_id);
    if (berr != SENSOR_STORE_OK || boot_id == 0U) {
        zeroize_mem(&key_slot, sizeof(key_slot));
        return (berr != SENSOR_STORE_OK) ? berr : SENSOR_STORE_ERR_CORRUPT;
    }

    out_auth->device_id = key_slot.device_id;
    out_auth->key_version = key_slot.key_version;
    out_auth->boot_id = boot_id;
    memcpy(out_auth->key, key_slot.key, 32U);
    out_auth->signing_enabled = 1U;
    zeroize_mem(&key_slot, sizeof(key_slot));
    return SENSOR_STORE_OK;
}

void sensor_auth_scrub(sensor_runtime_auth_t *auth) {
    if (auth) {
        zeroize_mem(auth, sizeof(*auth));
    }
}
