#include "test_common.h"
#include "../include/freshness_flash.h"

static ts_freshness_record_t make_record(uint32_t device_id,
                                         uint32_t boot,
                                         uint32_t seq,
                                         uint32_t chal,
                                         uint64_t gen,
                                         uint64_t epoch) {
    ts_freshness_record_t r;
    memset(&r, 0, sizeof r);
    r.magic = TS_FRESHNESS_MAGIC;
    r.version = TS_FRESHNESS_VERSION;
    r.device_id = device_id;
    r.synthetic = 0u;
    r.last_boot = boot;
    r.last_sequence = seq;
    r.last_challenge = chal;
    r.record_generation = gen;
    r.controller_epoch = epoch;
    for (size_t i = 0u; i < TS_AUTH_DIGEST_SIZE; ++i) {
        r.last_frame_hash[i] = (uint8_t)(i + (size_t)gen);
    }
    r.boot_history[0] = boot;
    r.boot_history_count = 1u;
    r.boot_history_head = 1u;
    r.crc32 = ts_freshness_record_crc32(&r);
    return r;
}

static void test_sizes_and_serialization(void) {
    /* Confirm host C struct size (152 B with ABI padding) vs deterministic flash layout (148 B). */
    assert(sizeof(ts_freshness_record_t) == 152u);
    assert(TS_FRESHNESS_PAYLOAD_CRC_SIZE == 144u);
    assert(TS_FRESHNESS_SERIALIZED_SIZE == 148u);
    assert(TS_FLASH_ERASE_BLOCK_SIZE == 64u);
    assert(TS_FLASH_WRITE_UNIT_SIZE == 4u);
    assert(TS_FLASH_SLOT_SIZE == 256u);
    assert(TS_FLASH_SLOT_SIZE >= TS_FRESHNESS_SERIALIZED_SIZE);
    assert((TS_FLASH_SLOT_SIZE % TS_FLASH_ERASE_BLOCK_SIZE) == 0u);

    ts_freshness_record_t in = make_record(1u, 3u, 42u, 0xCAFEBABEu, 7u, 11u);
    uint8_t slot_img[TS_FRESHNESS_SERIALIZED_SIZE];
    assert(ts_freshness_serialize(&in, slot_img) == 0);

    /* Without commit marker, deserialization MUST fail. */
    memset(slot_img + TS_FRESHNESS_PAYLOAD_CRC_SIZE, 0xFF, 4u);
    ts_freshness_record_t out;
    assert(ts_freshness_deserialize(slot_img, &out) != 0);

    /* Add commit marker -> succeeds and matches every field including controller_epoch. */
    slot_img[144] = 0x31u; /* '1' */
    slot_img[145] = 0x54u; /* 'T' */
    slot_img[146] = 0x4Du; /* 'M' */
    slot_img[147] = 0x43u; /* 'C' */
    assert(ts_freshness_deserialize(slot_img, &out) == 0);
    assert(out.device_id == 1u && out.last_boot == 3u && out.last_sequence == 42u);
    assert(out.last_challenge == 0xCAFEBABEu && out.record_generation == 7u);
    assert(out.controller_epoch == 11u);
    assert(memcmp(out.last_frame_hash, in.last_frame_hash, TS_AUTH_DIGEST_SIZE) == 0);

    /* Bit flip in serialized payload fails CRC check. */
    slot_img[40] ^= 0x01u;
    assert(ts_freshness_deserialize(slot_img, &out) != 0);
}

static void test_power_cut_every_write_stage(void) {
    ts_mock_flash_ctx_t flash_ctx;
    ts_flash_hal_t hal;
    ts_mock_flash_init(&hal, &flash_ctx);

    ts_flash_store_t store;
    ts_storage_if_t storage_if;
    assert(ts_flash_store_init(&store, &storage_if, &hal, 0u, TS_FLASH_SLOT_SIZE) == 0);

    /* Blank flash: both slots invalid -> found == 0 */
    ts_freshness_record_t loaded;
    int found = 1;
    assert(ts_flash_store_load(&store, 1u, 0u, &loaded, &found) == 0);
    assert(found == 0);

    /* Commit generation 1 (Slot A) and generation 2 (Slot B). */
    ts_freshness_record_t r1 = make_record(1u, 1u, 10u, 0x1111u, 1u, 1u);
    ts_freshness_record_t r2 = make_record(1u, 1u, 11u, 0x2222u, 2u, 1u);
    assert(ts_flash_store_save(&store, &r1) == 0);
    assert(ts_flash_store_save(&store, &r2) == 0);

    /* Count exact flash ops needed for one full slot save:
       4 block erases + 36 payload 4-byte writes + 1 commit 4-byte write = 41 ops. */
    flash_ctx.op_count = 0u;
    ts_freshness_record_t r3 = make_record(1u, 1u, 12u, 0x3333u, 3u, 1u);
    assert(ts_flash_store_save(&store, &r3) == 0);
    uint32_t total_ops = flash_ctx.op_count;
    assert(total_ops == 41u);

    uint8_t baseline_flash[TS_MOCK_FLASH_MAX_SIZE];
    memcpy(baseline_flash, flash_ctx.memory, TS_FLASH_TOTAL_SIZE);

    ts_freshness_record_t r4 = make_record(1u, 2u, 0u, 0x4444u, 4u, 2u);
    for (uint32_t cut = 1u; cut <= total_ops; ++cut) {
        memcpy(flash_ctx.memory, baseline_flash, TS_FLASH_TOTAL_SIZE);
        flash_ctx.op_count = 0u;
        flash_ctx.power_cut_after_ops = cut;

        int rc = ts_flash_store_save(&store, &r4);
        if (cut < total_ops) {
            assert(rc != 0);
            flash_ctx.power_cut_after_ops = 0u;
            found = 0;
            assert(ts_flash_store_load(&store, 1u, 0u, &loaded, &found) == 0);
            assert(found == 1);
            assert(loaded.record_generation == 3u);
            assert(loaded.last_boot == 1u && loaded.last_sequence == 12u);
            assert(loaded.last_challenge == 0x3333u);
        } else {
            flash_ctx.power_cut_after_ops = 0u;
            found = 0;
            assert(ts_flash_store_load(&store, 1u, 0u, &loaded, &found) == 0);
            assert(found == 1);
            assert(loaded.record_generation == 3u || loaded.record_generation == 4u);
        }
    }

    /* Recovery after interrupted write completes cleanly when power returns. */
    flash_ctx.power_cut_after_ops = 0u;
    assert(ts_flash_store_save(&store, &r4) == 0);
    assert(ts_flash_store_load(&store, 1u, 0u, &loaded, &found) == 0);
    assert(found == 1 && loaded.record_generation == 4u && loaded.last_boot == 2u);

    /* Rollback attempt (generation <= 4) rejected. */
    ts_freshness_record_t r_rollback = make_record(1u, 1u, 0u, 0x5555u, 4u, 2u);
    assert(ts_flash_store_save(&store, &r_rollback) != 0);

    /* Double corruption (both slots invalid and non-erased) -> load returns error (< 0). */
    flash_ctx.memory[TS_FLASH_SLOT_SIZE + 144u] = 0x00u;
    flash_ctx.memory[0u + 144u] = 0x00u;
    assert(ts_flash_store_load(&store, 1u, 0u, &loaded, &found) != 0);
}

static void test_auth_engine_over_flash_storage(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_mock_flash_ctx_t flash_ctx;
    ts_flash_hal_t hal;
    ts_mock_flash_init(&hal, &flash_ctx);

    ts_flash_store_t store;
    assert(ts_flash_store_init(&store, &env.platform.storage, &hal, 0u, TS_FLASH_SLOT_SIZE) == 0);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    ts_auth_engine_t engine;
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);
    assert(engine.controller_epoch == 1ULL);

    ts_auth_challenge_t c1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t frame[TS_MAX_FRAME];
    size_t len = test_build_valid_response(
        &env, 1u, 1u, 0u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);

    /* Simulated full controller reboot (RAM store wiped, only flash_ctx survives):
       epoch increments 1 -> 2 and replay of frame is still rejected! */
    assert(ts_auth_engine_deinit(&engine) == TS_AUTH_OK);
    memset(&store, 0, sizeof store);
    assert(ts_flash_store_init(&store, &env.platform.storage, &hal, 0u, TS_FLASH_SLOT_SIZE) == 0);
    assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_OK);
    assert(engine.controller_epoch == 2ULL);

    ts_auth_challenge_t c2;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c2) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_ERR_DUPLICATE_RESPONSE);
}

int main(void) {
    test_sizes_and_serialization();
    test_power_cut_every_write_stage();
    test_auth_engine_over_flash_storage();
    printf("PASS: test_freshness_flash (sizeof=%zu, serialized=%u, slot=%u, 41 power-cut points verified)\n",
           sizeof(ts_freshness_record_t), TS_FRESHNESS_SERIALIZED_SIZE, TS_FLASH_SLOT_SIZE);
    return 0;
}
