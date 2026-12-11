#include "test_common.h"
#include "../include/freshness_flash.h"

static ts_flash_layout_t base_layout(void) {
    ts_flash_layout_t l = {
        .region_base = 0x1000u,
        .region_size = 0x1000u,
        .slot_a_addr = 0x1000u,
        .slot_a_size = 256u,
        .slot_b_addr = 0x1100u,
        .slot_b_size = 256u,
        .erase_block_size = 64u,
        .write_unit_size = 4u
    };
    return l;
}

int main(void) {
    ts_mock_flash_ctx_t flash_ctx;
    ts_flash_hal_t hal;
    ts_mock_flash_init_region(&hal, &flash_ctx, 0x1000u, 0x1000u);
    ts_flash_store_t store;
    ts_storage_if_t iface;

    /* 1. Valid non-overlapping slots */
    ts_flash_layout_t valid = base_layout();
    assert(ts_flash_validate_layout(&valid) == TS_FLASH_OK);
    assert(ts_flash_store_init_layout(&store, &iface, &hal, &valid) == TS_FLASH_OK);

    /* 2. Partially overlapping slots (Task 1 example: 0x1000+256 vs 0x1080+256) */
    ts_flash_layout_t partial = base_layout();
    partial.slot_a_addr = 0x1000u;
    partial.slot_b_addr = 0x1080u;
    assert(ts_flash_validate_layout(&partial) == TS_FLASH_ERR_OVERLAP);
    assert(ts_flash_store_init_layout(&store, &iface, &hal, &partial) == TS_FLASH_ERR_OVERLAP);

    /* 3. Completely overlapping / identical starting addresses */
    ts_flash_layout_t identical = base_layout();
    identical.slot_b_addr = 0x1000u;
    assert(ts_flash_validate_layout(&identical) == TS_FLASH_ERR_OVERLAP);

    /* 4. Slot A strictly inside Slot B */
    ts_flash_layout_t a_in_b = base_layout();
    a_in_b.slot_b_addr = 0x1000u;
    a_in_b.slot_b_size = 512u;
    a_in_b.slot_a_addr = 0x1040u;
    a_in_b.slot_a_size = 256u;
    assert(ts_flash_validate_layout(&a_in_b) == TS_FLASH_ERR_OVERLAP);

    /* 5. Slot B strictly inside Slot A */
    ts_flash_layout_t b_in_a = base_layout();
    b_in_a.slot_a_addr = 0x1000u;
    b_in_a.slot_a_size = 512u;
    b_in_a.slot_b_addr = 0x1080u;
    b_in_a.slot_b_size = 256u;
    assert(ts_flash_validate_layout(&b_in_a) == TS_FLASH_ERR_OVERLAP);

    /* 6. Zero-sized and undersized (64-byte) slots */
    ts_flash_layout_t zero_a = base_layout();
    zero_a.slot_a_size = 0u;
    assert(ts_flash_validate_layout(&zero_a) == TS_FLASH_ERR_SLOT_TOO_SMALL);

    ts_flash_layout_t small_64 = base_layout();
    small_64.slot_a_size = 64u;
    assert(ts_flash_validate_layout(&small_64) == TS_FLASH_ERR_SLOT_TOO_SMALL);

    /* 7. Address arithmetic overflow */
    ts_flash_layout_t ovf_slot = base_layout();
    ovf_slot.slot_b_addr = 0xFFFFFF80u;
    ovf_slot.slot_b_size = 256u;
    assert(ts_flash_validate_layout(&ovf_slot) == TS_FLASH_ERR_OVERFLOW);

    ts_flash_layout_t ovf_region = base_layout();
    ovf_region.region_base = 0xFFFFFC00u;
    ovf_region.region_size = 0x800u;
    assert(ts_flash_validate_layout(&ovf_region) == TS_FLASH_ERR_OVERFLOW);

    /* 8. Invalid alignment (unaligned slot address or slot size) */
    ts_flash_layout_t bad_align = base_layout();
    bad_align.slot_b_addr = 0x1104u;
    assert(ts_flash_validate_layout(&bad_align) == TS_FLASH_ERR_ALIGNMENT);

    ts_flash_layout_t bad_sz_align = base_layout();
    bad_sz_align.slot_b_size = 196u; /* >= 148, but not multiple of 64 */
    assert(ts_flash_validate_layout(&bad_sz_align) == TS_FLASH_ERR_ALIGNMENT);

    /* 9. Slots outside permitted flash region */
    ts_flash_layout_t below = base_layout();
    below.slot_a_addr = 0x0F00u;
    assert(ts_flash_validate_layout(&below) == TS_FLASH_ERR_OUT_OF_RANGE);

    ts_flash_layout_t above = base_layout();
    above.slot_b_addr = 0x1F80u;
    above.slot_b_size = 256u;
    assert(ts_flash_validate_layout(&above) == TS_FLASH_ERR_OUT_OF_RANGE);

    /* 10. Convenience ts_flash_store_init also rejects overlapping 0x1000 vs 0x1080 */
    assert(ts_flash_store_init(&store, &iface, &hal, 0x1000u, 0x1080u) != 0);
    assert(ts_flash_store_init(&store, &iface, &hal, 0x1000u, 0x1000u) != 0);

    printf("PASS: test_flash_overlap (10/10 overlap, range, overflow, and alignment cases verified)\n");
    return 0;
}
