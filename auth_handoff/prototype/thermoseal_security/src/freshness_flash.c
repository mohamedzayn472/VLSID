#include "freshness_flash.h"
#include <string.h>

static void put_le16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}

static void put_le32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

static void put_le64(uint8_t *p, uint64_t v) {
    put_le32(p, (uint32_t)v);
    put_le32(p + 4u, (uint32_t)(v >> 32));
}

static uint16_t get_le16(const uint8_t *p) {
    return (uint16_t)((uint32_t)p[0] | ((uint32_t)p[1] << 8));
}

static uint32_t get_le32(const uint8_t *p) {
    return (uint32_t)p[0] |
           ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static uint64_t get_le64(const uint8_t *p) {
    return (uint64_t)get_le32(p) | ((uint64_t)get_le32(p + 4u) << 32);
}

static uint32_t crc32_bytes(const uint8_t *bytes, size_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0u; i < len; ++i) {
        crc ^= bytes[i];
        for (int bit = 0; bit < 8; ++bit) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u));
            crc = (crc >> 1) ^ (0xEDB88320u & mask);
        }
    }
    return ~crc;
}

const char *ts_flash_err_str(ts_flash_err_t err) {
    switch (err) {
        case TS_FLASH_OK:             return "FLASH_OK";
        case TS_FLASH_ERR_INVALID_ARG:return "FLASH_INVALID_ARG";
        case TS_FLASH_ERR_OVERLAP:    return "FLASH_SLOT_OVERLAP";
        case TS_FLASH_ERR_OUT_OF_RANGE:return "FLASH_OUT_OF_RANGE";
        case TS_FLASH_ERR_OVERFLOW:   return "FLASH_ADDRESS_OVERFLOW";
        case TS_FLASH_ERR_ALIGNMENT:  return "FLASH_ALIGNMENT_ERROR";
        case TS_FLASH_ERR_SLOT_TOO_SMALL:return "FLASH_SLOT_TOO_SMALL";
        case TS_FLASH_ERR_IO:         return "FLASH_IO_ERROR";
        case TS_FLASH_ERR_CORRUPT:    return "FLASH_RECORD_CORRUPT";
        case TS_FLASH_ERR_ROLLBACK:   return "FLASH_ROLLBACK_DETECTED";
        default:                      return "FLASH_UNKNOWN_ERROR";
    }
}

ts_flash_err_t ts_flash_validate_layout(const ts_flash_layout_t *layout) {
    if (!layout) {
        return TS_FLASH_ERR_INVALID_ARG;
    }
    if (layout->erase_block_size == 0u ||
        layout->write_unit_size == 0u ||
        (layout->erase_block_size % layout->write_unit_size) != 0u) {
        return TS_FLASH_ERR_ALIGNMENT;
    }
    if (layout->region_size == 0u) {
        return TS_FLASH_ERR_OUT_OF_RANGE;
    }
    if (layout->slot_a_size == 0u || layout->slot_b_size == 0u ||
        layout->slot_a_size < TS_FRESHNESS_SERIALIZED_SIZE ||
        layout->slot_b_size < TS_FRESHNESS_SERIALIZED_SIZE) {
        return TS_FLASH_ERR_SLOT_TOO_SMALL;
    }
    if ((layout->slot_a_addr % layout->erase_block_size) != 0u ||
        (layout->slot_b_addr % layout->erase_block_size) != 0u ||
        (layout->slot_a_size % layout->erase_block_size) != 0u ||
        (layout->slot_b_size % layout->erase_block_size) != 0u) {
        return TS_FLASH_ERR_ALIGNMENT;
    }

    /* Overflow-safe end address computations. */
    if (layout->region_base > UINT32_MAX - layout->region_size ||
        layout->slot_a_addr > UINT32_MAX - layout->slot_a_size ||
        layout->slot_b_addr > UINT32_MAX - layout->slot_b_size) {
        return TS_FLASH_ERR_OVERFLOW;
    }

    uint32_t region_end = layout->region_base + layout->region_size;
    uint32_t a_start = layout->slot_a_addr;
    uint32_t a_end   = a_start + layout->slot_a_size;
    uint32_t b_start = layout->slot_b_addr;
    uint32_t b_end   = b_start + layout->slot_b_size;

    if (a_start < layout->region_base || a_end > region_end ||
        b_start < layout->region_base || b_end > region_end) {
        return TS_FLASH_ERR_OUT_OF_RANGE;
    }

    /* Reject identical starts, partial overlap, A inside B, or B inside A. */
    if (!(a_end <= b_start || b_end <= a_start)) {
        return TS_FLASH_ERR_OVERLAP;
    }

    return TS_FLASH_OK;
}

int ts_freshness_serialize(const ts_freshness_record_t *rec,
                           uint8_t out_buf[TS_FRESHNESS_PAYLOAD_CRC_SIZE]) {
    if (!rec || !out_buf) {
        return -1;
    }
    memset(out_buf, 0, TS_FRESHNESS_PAYLOAD_CRC_SIZE);
    put_le32(out_buf + 0u, TS_FRESHNESS_MAGIC);
    put_le16(out_buf + 4u, (uint16_t)TS_FRESHNESS_FORMAT_V2);
    out_buf[6] = rec->synthetic ? 1u : 0u;
    out_buf[7] = (rec->device_id != 0u) ? 1u : 0u;
    put_le32(out_buf + 8u, rec->device_id);
    put_le32(out_buf + 12u, rec->last_boot);
    put_le32(out_buf + 16u, rec->last_sequence);
    put_le32(out_buf + 20u, rec->last_challenge);
    put_le64(out_buf + 24u, rec->record_generation);
    put_le64(out_buf + 32u, rec->controller_epoch);
    memcpy(out_buf + 40u, rec->last_frame_hash, TS_AUTH_DIGEST_SIZE);
    for (size_t i = 0u; i < TS_BOOT_HISTORY_CAP; ++i) {
        put_le32(out_buf + 72u + 4u * i, rec->boot_history[i]);
    }
    put_le16(out_buf + 136u, rec->boot_history_count);
    put_le16(out_buf + 138u, rec->boot_history_head);
    uint32_t crc = crc32_bytes(out_buf, 140u);
    put_le32(out_buf + 140u, crc);
    return 0;
}

int ts_freshness_deserialize(const uint8_t in_buf[TS_FRESHNESS_SERIALIZED_SIZE],
                             ts_freshness_record_t *out_rec) {
    if (!in_buf || !out_rec) {
        return -1;
    }
    if (get_le32(in_buf + 144u) != TS_FRESHNESS_COMMIT_MAGIC) {
        return -1;
    }
    if (get_le32(in_buf + 0u) != TS_FRESHNESS_MAGIC ||
        get_le16(in_buf + 4u) != (uint16_t)TS_FRESHNESS_FORMAT_V2) {
        return -1;
    }
    uint32_t expected_crc = crc32_bytes(in_buf, 140u);
    uint32_t stored_crc = get_le32(in_buf + 140u);
    if (expected_crc != stored_crc) {
        return -1;
    }

    memset(out_rec, 0, sizeof *out_rec);
    out_rec->magic = TS_FRESHNESS_MAGIC;
    out_rec->version = TS_FRESHNESS_VERSION;
    out_rec->synthetic = in_buf[6] ? 1u : 0u;
    out_rec->device_id = get_le32(in_buf + 8u);
    out_rec->last_boot = get_le32(in_buf + 12u);
    out_rec->last_sequence = get_le32(in_buf + 16u);
    out_rec->last_challenge = get_le32(in_buf + 20u);
    out_rec->record_generation = get_le64(in_buf + 24u);
    out_rec->controller_epoch = get_le64(in_buf + 32u);
    memcpy(out_rec->last_frame_hash, in_buf + 40u, TS_AUTH_DIGEST_SIZE);
    for (size_t i = 0u; i < TS_BOOT_HISTORY_CAP; ++i) {
        out_rec->boot_history[i] = get_le32(in_buf + 72u + 4u * i);
    }
    out_rec->boot_history_count = get_le16(in_buf + 136u);
    out_rec->boot_history_head = get_le16(in_buf + 138u);
    if (out_rec->record_generation == 0u ||
        out_rec->boot_history_count > TS_BOOT_HISTORY_CAP ||
        out_rec->boot_history_head >= TS_BOOT_HISTORY_CAP) {
        memset(out_rec, 0, sizeof *out_rec);
        return -1;
    }
    out_rec->crc32 = ts_freshness_record_crc32(out_rec);
    return 0;
}

static int read_slot_valid(const ts_flash_store_t *store,
                           uint32_t slot_addr,
                           ts_freshness_record_t *out_rec,
                           int *out_valid,
                           int *out_is_erased) {
    uint8_t raw[TS_FRESHNESS_SERIALIZED_SIZE];
    *out_valid = 0;
    if (out_is_erased) *out_is_erased = 0;
    if (store->hal.read(store->hal.ctx, slot_addr, raw, sizeof raw) != 0) {
        return -1;
    }
    if (out_is_erased) {
        int all_ff = 1;
        for (size_t i = 0u; i < sizeof raw; ++i) {
            if (raw[i] != 0xFFu) {
                all_ff = 0;
                break;
            }
        }
        *out_is_erased = all_ff;
    }
    if (ts_freshness_deserialize(raw, out_rec) == 0) {
        *out_valid = 1;
    }
    return 0;
}

static int select_active_slot(const ts_flash_store_t *store,
                              ts_freshness_record_t *out_active,
                              int *out_slot_idx,
                              int *out_both_corrupt) {
    ts_freshness_record_t rec_a, rec_b;
    int valid_a = 0, valid_b = 0;
    int erased_a = 0, erased_b = 0;
    if (out_both_corrupt) *out_both_corrupt = 0;

    if (read_slot_valid(store, store->layout.slot_a_addr, &rec_a, &valid_a, &erased_a) != 0 ||
        read_slot_valid(store, store->layout.slot_b_addr, &rec_b, &valid_b, &erased_b) != 0) {
        return -1;
    }

    if (valid_a && valid_b) {
        if (rec_b.record_generation >= rec_a.record_generation) {
            *out_active = rec_b;
            *out_slot_idx = 1;
        } else {
            *out_active = rec_a;
            *out_slot_idx = 0;
        }
    } else if (valid_a) {
        *out_active = rec_a;
        *out_slot_idx = 0;
    } else if (valid_b) {
        *out_active = rec_b;
        *out_slot_idx = 1;
    } else {
        memset(out_active, 0, sizeof *out_active);
        *out_slot_idx = -1;
        if (out_both_corrupt && !erased_a && !erased_b) {
            *out_both_corrupt = 1;
        }
    }
    return 0;
}

int ts_flash_store_load(ts_flash_store_t *store,
                        uint32_t device_id,
                        uint8_t synthetic,
                        ts_freshness_record_t *out_rec,
                        int *out_found) {
    if (!store || !out_rec || !out_found) {
        return -1;
    }
    *out_found = 0;
    memset(out_rec, 0, sizeof *out_rec);

    ts_freshness_record_t active;
    int active_idx = -1;
    int both_corrupt = 0;
    if (select_active_slot(store, &active, &active_idx, &both_corrupt) != 0) {
        return -1;
    }
    if (both_corrupt) {
        return -1;
    }
    if (active_idx >= 0 &&
        active.device_id != 0u &&
        active.device_id == device_id &&
        active.synthetic == (synthetic ? 1u : 0u)) {
        *out_rec = active;
        *out_found = 1;
    }
    return 0;
}

int ts_flash_store_save(ts_flash_store_t *store, const ts_freshness_record_t *rec) {
    if (!store || !rec) {
        return -1;
    }
    ts_freshness_record_t active;
    int active_idx = -1;
    if (select_active_slot(store, &active, &active_idx, NULL) != 0) {
        return -1;
    }
    if (rec->record_generation == 0u) {
        return -1;
    }
    if (active_idx >= 0) {
        if (rec->record_generation <= active.record_generation ||
            rec->controller_epoch < active.controller_epoch) {
            return -1;
        }
    } else if (store->has_persisted_state &&
               (rec->record_generation <= store->last_generation ||
                rec->controller_epoch < store->controller_epoch)) {
        return -1;
    }

    uint32_t target_addr = (active_idx == 0)
                           ? store->layout.slot_b_addr
                           : store->layout.slot_a_addr;
    uint32_t target_size = (active_idx == 0)
                           ? store->layout.slot_b_size
                           : store->layout.slot_a_size;
    uint32_t blocks = target_size / store->layout.erase_block_size;

    for (uint32_t b = 0u; b < blocks; ++b) {
        if (store->hal.erase_block(store->hal.ctx,
                                   target_addr + b * store->layout.erase_block_size) != 0) {
            return -1;
        }
    }

    uint8_t payload[TS_FRESHNESS_PAYLOAD_CRC_SIZE];
    if (ts_freshness_serialize(rec, payload) != 0) {
        return -1;
    }

    for (uint32_t off = 0u; off < TS_FRESHNESS_PAYLOAD_CRC_SIZE; off += TS_FLASH_WRITE_UNIT_SIZE) {
        if (store->hal.program_4b(store->hal.ctx, target_addr + off, payload + off) != 0) {
            return -1;
        }
    }

    uint8_t verify_buf[TS_FRESHNESS_PAYLOAD_CRC_SIZE];
    if (store->hal.read(store->hal.ctx, target_addr, verify_buf, sizeof verify_buf) != 0 ||
        memcmp(verify_buf, payload, sizeof payload) != 0) {
        return -1;
    }

    uint8_t commit_bytes[4];
    put_le32(commit_bytes, TS_FRESHNESS_COMMIT_MAGIC);
    if (store->hal.program_4b(store->hal.ctx,
                              target_addr + TS_FRESHNESS_PAYLOAD_CRC_SIZE,
                              commit_bytes) != 0) {
        return -1;
    }

    ts_freshness_record_t check;
    int valid = 0;
    if (read_slot_valid(store, target_addr, &check, &valid, NULL) != 0 || !valid) {
        return -1;
    }
    store->controller_epoch = check.controller_epoch;
    store->last_generation = check.record_generation;
    store->has_persisted_state = 1;
    return 0;
}

static int storage_load_cb(void *ctx,
                           uint32_t device_id,
                           uint8_t synthetic,
                           ts_freshness_record_t *out_rec,
                           int *out_found) {
    return ts_flash_store_load((ts_flash_store_t *)ctx, device_id, synthetic, out_rec, out_found);
}

static int storage_save_cb(void *ctx, const ts_freshness_record_t *rec) {
    ts_flash_store_t *s = (ts_flash_store_t *)ctx;
    if (!s || !rec) return -1;

    ts_freshness_record_t copy = *rec;
    ts_freshness_record_t active;
    int active_idx = -1;
    if (select_active_slot(s, &active, &active_idx, NULL) != 0) {
        return -1;
    }
    if (copy.controller_epoch == 0u) {
        copy.controller_epoch = s->controller_epoch;
    }
    if (active_idx >= 0 && active.device_id == 0u && copy.device_id != 0u) {
        /* First sensor write after epoch-only initialization advances past epoch generation. */
        if (copy.record_generation <= active.record_generation) {
            copy.record_generation = active.record_generation + 1u;
        }
    }
    copy.crc32 = ts_freshness_record_crc32(&copy);
    return ts_flash_store_save(s, &copy);
}

static int storage_load_epoch_cb(void *ctx, uint64_t *out_epoch, int *out_found) {
    ts_flash_store_t *s = (ts_flash_store_t *)ctx;
    if (!s || !out_epoch || !out_found) return -1;

    ts_freshness_record_t active;
    int active_idx = -1;
    int both_corrupt = 0;
    if (select_active_slot(s, &active, &active_idx, &both_corrupt) != 0 || both_corrupt) {
        return -1;
    }
    if (active_idx >= 0 && active.controller_epoch > 0u) {
        if (s->has_persisted_state && active.controller_epoch < s->controller_epoch) {
            return -1;
        }
        s->controller_epoch = active.controller_epoch;
        s->last_generation = active.record_generation;
        s->has_persisted_state = 1;
        *out_epoch = active.controller_epoch;
        *out_found = 1;
    } else {
        *out_epoch = 0u;
        *out_found = 0;
    }
    return 0;
}

static int storage_inc_epoch_cb(void *ctx, uint64_t *out_new_epoch) {
    ts_flash_store_t *s = (ts_flash_store_t *)ctx;
    if (!s || !out_new_epoch) return -1;

    ts_freshness_record_t rec;
    int active_idx = -1;
    int both_corrupt = 0;
    if (select_active_slot(s, &rec, &active_idx, &both_corrupt) != 0 || both_corrupt) {
        return -1;
    }

    if (active_idx >= 0) {
        if (s->has_persisted_state && rec.controller_epoch < s->controller_epoch) {
            return -1;
        }
        if (rec.controller_epoch == UINT64_MAX || rec.record_generation == UINT64_MAX) {
            return -1;
        }
        rec.controller_epoch += 1u;
        rec.record_generation += 1u;
    } else {
        if (s->has_persisted_state && s->controller_epoch > 0u) {
            /* Previously known valid state vanished -> refuse silent reset to 1. */
            return -1;
        }
        memset(&rec, 0, sizeof rec);
        rec.magic = TS_FRESHNESS_MAGIC;
        rec.version = TS_FRESHNESS_VERSION;
        rec.controller_epoch = 1u;
        rec.record_generation = 1u;
    }
    rec.crc32 = ts_freshness_record_crc32(&rec);

    if (ts_flash_store_save(s, &rec) != 0) {
        return -1;
    }
    *out_new_epoch = rec.controller_epoch;
    return 0;
}

ts_flash_err_t ts_flash_store_init_layout(ts_flash_store_t *store,
                                          ts_storage_if_t *iface,
                                          const ts_flash_hal_t *hal,
                                          const ts_flash_layout_t *layout) {
    if (!store || !iface || !hal || !hal->read || !hal->erase_block || !hal->program_4b) {
        return TS_FLASH_ERR_INVALID_ARG;
    }
    ts_flash_err_t v = ts_flash_validate_layout(layout);
    if (v != TS_FLASH_OK) {
        return v;
    }

    memset(store, 0, sizeof *store);
    store->hal = *hal;
    store->layout = *layout;

    /* Restore persisted epoch & generation from flash immediately on startup. */
    ts_freshness_record_t active;
    int active_idx = -1;
    int both_corrupt = 0;
    if (select_active_slot(store, &active, &active_idx, &both_corrupt) != 0) {
        return TS_FLASH_ERR_IO;
    }
    if (both_corrupt) {
        return TS_FLASH_ERR_CORRUPT;
    }
    if (active_idx >= 0) {
        store->controller_epoch = active.controller_epoch;
        store->last_generation = active.record_generation;
        store->has_persisted_state = 1;
    }

    iface->load_freshness = storage_load_cb;
    iface->save_freshness = storage_save_cb;
    iface->load_controller_epoch = storage_load_epoch_cb;
    iface->increment_controller_epoch = storage_inc_epoch_cb;
    iface->ctx = store;
    return TS_FLASH_OK;
}

int ts_flash_store_init(ts_flash_store_t *store,
                        ts_storage_if_t *iface,
                        const ts_flash_hal_t *hal,
                        uint32_t slot_a_offset,
                        uint32_t slot_b_offset) {
    uint32_t min_off = (slot_a_offset < slot_b_offset) ? slot_a_offset : slot_b_offset;
    uint32_t max_off = (slot_a_offset > slot_b_offset) ? slot_a_offset : slot_b_offset;
    if (max_off > UINT32_MAX - TS_FLASH_SLOT_SIZE) {
        return -1;
    }
    uint32_t span = (max_off + TS_FLASH_SLOT_SIZE) - min_off;
    ts_flash_layout_t layout = {
        .region_base = min_off,
        .region_size = span,
        .slot_a_addr = slot_a_offset,
        .slot_a_size = TS_FLASH_SLOT_SIZE,
        .slot_b_addr = slot_b_offset,
        .slot_b_size = TS_FLASH_SLOT_SIZE,
        .erase_block_size = TS_FLASH_ERASE_BLOCK_SIZE,
        .write_unit_size = TS_FLASH_WRITE_UNIT_SIZE
    };
    return (ts_flash_store_init_layout(store, iface, hal, &layout) == TS_FLASH_OK) ? 0 : -1;
}
