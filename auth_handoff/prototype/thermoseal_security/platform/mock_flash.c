#include "mock_platform.h"
#include "../include/freshness_flash.h"
#include <string.h>

static int translate_offset(const ts_mock_flash_ctx_t *f, uint32_t addr, size_t len, uint32_t *out_idx) {
    if (!f || addr < f->region_base) {
        return -1;
    }
    uint32_t rel = addr - f->region_base;
    if (rel > f->region_size || len > (size_t)(f->region_size - rel)) {
        return -1;
    }
    *out_idx = rel;
    return 0;
}

static int sim_flash_read(void *ctx, uint32_t offset, uint8_t *out, size_t len) {
    ts_mock_flash_ctx_t *f = (ts_mock_flash_ctx_t *)ctx;
    uint32_t rel = 0u;
    if (!f || !out || len == 0u || f->fail_read ||
        translate_offset(f, offset, len, &rel) != 0) {
        return -1;
    }
    memcpy(out, f->memory + rel, len);
    return 0;
}

static int sim_flash_erase_block(void *ctx, uint32_t block_offset) {
    ts_mock_flash_ctx_t *f = (ts_mock_flash_ctx_t *)ctx;
    uint32_t rel = 0u;
    if (!f || (block_offset % TS_FLASH_ERASE_BLOCK_SIZE) != 0u ||
        translate_offset(f, block_offset, TS_FLASH_ERASE_BLOCK_SIZE, &rel) != 0) {
        return -1;
    }
    f->op_count += 1u;
    if (f->power_cut_after_ops > 0u && f->op_count >= f->power_cut_after_ops) {
        memset(f->memory + rel, 0xFF, 16u);
        return -1;
    }
    memset(f->memory + rel, 0xFF, TS_FLASH_ERASE_BLOCK_SIZE);
    return 0;
}

static int sim_flash_program_4b(void *ctx, uint32_t offset, const uint8_t data[4]) {
    ts_mock_flash_ctx_t *f = (ts_mock_flash_ctx_t *)ctx;
    uint32_t rel = 0u;
    if (!f || !data || (offset % TS_FLASH_WRITE_UNIT_SIZE) != 0u ||
        translate_offset(f, offset, TS_FLASH_WRITE_UNIT_SIZE, &rel) != 0) {
        return -1;
    }
    for (size_t i = 0u; i < 4u; ++i) {
        if ((f->memory[rel + i] & data[i]) != data[i]) {
            return -1;
        }
    }
    f->op_count += 1u;
    if (f->power_cut_after_ops > 0u && f->op_count >= f->power_cut_after_ops) {
        f->memory[rel + 0u] &= data[0];
        f->memory[rel + 1u] &= data[1];
        return -1;
    }
    for (size_t i = 0u; i < 4u; ++i) {
        f->memory[rel + i] &= data[i];
    }
    return 0;
}

void ts_mock_flash_init_region(ts_flash_hal_t *hal,
                               ts_mock_flash_ctx_t *ctx,
                               uint32_t region_base,
                               uint32_t region_size) {
    if (!hal || !ctx) {
        return;
    }
    if (region_size == 0u || region_size > TS_MOCK_FLASH_MAX_SIZE) {
        region_size = TS_MOCK_FLASH_MAX_SIZE;
    }
    memset(ctx, 0, sizeof *ctx);
    memset(ctx->memory, 0xFF, sizeof ctx->memory);
    ctx->region_base = region_base;
    ctx->region_size = region_size;
    hal->read = sim_flash_read;
    hal->erase_block = sim_flash_erase_block;
    hal->program_4b = sim_flash_program_4b;
    hal->ctx = ctx;
}

void ts_mock_flash_init(ts_flash_hal_t *hal, ts_mock_flash_ctx_t *ctx) {
    ts_mock_flash_init_region(hal, ctx, 0u, TS_FLASH_TOTAL_SIZE);
}
