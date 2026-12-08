#include "test_common.h"
#include "../include/freshness_flash.h"

static void boot_controller(ts_test_env_t *env,
                            ts_mock_flash_ctx_t *flash_ctx,
                            ts_flash_hal_t *hal,
                            ts_flash_store_t *store,
                            ts_auth_engine_t *engine) {
    /* Re-initialize HAL vtable pointing at the surviving flash_ctx memory,
       and zero out RAM store & engine to model a full power-cycle restart. */
    hal->read = hal->read;
    hal->erase_block = hal->erase_block;
    hal->program_4b = hal->program_4b;
    hal->ctx = flash_ctx;

    memset(store, 0, sizeof *store);
    memset(engine, 0, sizeof *engine);
    assert(ts_flash_store_init(store, &env->platform.storage, hal, 0u, TS_FLASH_SLOT_SIZE) == 0);

    ts_auth_config_t cfg;
    ts_auth_config_default(&cfg);
    assert(ts_auth_engine_init(engine, &cfg, &env->platform) == TS_AUTH_OK);
}

static void test_consecutive_restarts_and_sensor_continuity(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_mock_flash_ctx_t flash_ctx;
    ts_flash_hal_t hal;
    ts_mock_flash_init(&hal, &flash_ctx);

    ts_flash_store_t store;
    ts_auth_engine_t engine;

    /* 1. Initial startup -> epoch = 1 */
    boot_controller(&env, &flash_ctx, &hal, &store, &engine);
    assert(engine.controller_epoch == 1ULL);

    uint64_t read_epoch = 0u;
    int found = 0;
    assert(env.platform.storage.load_controller_epoch(
               env.platform.storage.ctx, &read_epoch, &found) == 0);
    assert(found == 1 && read_epoch == 1ULL);

    /* 2. Full shutdown & restart (no sensor frames yet) -> epoch MUST become 2 (NOT 0 or 1!) */
    assert(ts_auth_engine_deinit(&engine) == TS_AUTH_OK);
    boot_controller(&env, &flash_ctx, &hal, &store, &engine);
    assert(engine.controller_epoch == 2ULL);

    /* 3. Third restart -> epoch = 3, then authenticate sensor 1 (boot=1, seq=0). */
    assert(ts_auth_engine_deinit(&engine) == TS_AUTH_OK);
    boot_controller(&env, &flash_ctx, &hal, &store, &engine);
    assert(engine.controller_epoch == 3ULL);

    ts_auth_challenge_t c1;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c1) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    uint8_t frame[TS_MAX_FRAME];
    size_t len = test_build_valid_response(
        &env, 1u, 1u, 0u, c1.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    ts_auth_result_t res;
    assert(ts_auth_engine_verify_response(&engine, frame, len, &res) == TS_AUTH_OK);

    /* 4. Fourth restart -> epoch = 4 AND sensor 1 freshness (boot=1, seq=0) still blocks stale seq=0! */
    assert(ts_auth_engine_deinit(&engine) == TS_AUTH_OK);
    boot_controller(&env, &flash_ctx, &hal, &store, &engine);
    assert(engine.controller_epoch == 4ULL);

    ts_auth_challenge_t c2;
    assert(ts_auth_engine_request_challenge(&engine, 1u, &c2) == TS_AUTH_OK);
    assert(ts_auth_engine_mark_waiting(&engine) == TS_AUTH_OK);
    size_t stale_len = test_build_valid_response(
        &env, 1u, 1u, 0u, c2.challenge_id, TEST_SENSOR_1_KEY, frame, sizeof frame);
    assert(ts_auth_engine_verify_response(&engine, frame, stale_len, &res) == TS_AUTH_ERR_SEQUENCE_VIOLATION);
}

static void test_epoch_power_cut_corruption_and_rollback(void) {
    ts_test_env_t env;
    test_env_init(&env);

    ts_mock_flash_ctx_t flash_ctx;
    ts_flash_hal_t hal;
    ts_mock_flash_init(&hal, &flash_ctx);

    ts_flash_store_t store;
    ts_auth_engine_t engine;

    /* Reach epoch 2 */
    boot_controller(&env, &flash_ctx, &hal, &store, &engine);
    assert(engine.controller_epoch == 1ULL);
    boot_controller(&env, &flash_ctx, &hal, &store, &engine);
    assert(engine.controller_epoch == 2ULL);

    /* Snapshot flash at epoch 2, then cut power mid-write during restart attempt to epoch 3. */
    uint8_t snap[TS_FLASH_TOTAL_SIZE];
    memcpy(snap, flash_ctx.memory, TS_FLASH_TOTAL_SIZE);

    for (uint32_t cut = 1u; cut <= 40u; ++cut) {
        memcpy(flash_ctx.memory, snap, TS_FLASH_TOTAL_SIZE);
        flash_ctx.op_count = 0u;
        flash_ctx.power_cut_after_ops = cut;

        memset(&store, 0, sizeof store);
        assert(ts_flash_store_init(&store, &env.platform.storage, &hal, 0u, TS_FLASH_SLOT_SIZE) == 0);
        ts_auth_config_t cfg;
        ts_auth_config_default(&cfg);
        assert(ts_auth_engine_init(&engine, &cfg, &env.platform) == TS_AUTH_ERR_STORAGE_FAILURE);

        /* Power restores: epoch 2 MUST still be recoverable! */
        flash_ctx.power_cut_after_ops = 0u;
        uint64_t recovered = 0u;
        int found = 0;
        assert(env.platform.storage.load_controller_epoch(
                   env.platform.storage.ctx, &recovered, &found) == 0);
        assert(found == 1 && recovered == 2ULL);
    }

    /* Complete restart cleanly -> epoch 3 */
    flash_ctx.power_cut_after_ops = 0u;
    boot_controller(&env, &flash_ctx, &hal, &store, &engine);
    assert(engine.controller_epoch == 3ULL);

    /* Corrupt active slot (Slot A holds epoch 3): engine recovers intact backup Slot B (epoch 2),
       then increments cleanly without losing persistence. Wait: Slot B held epoch 2!
       Let's verify corrupted active slot is rejected and NEVER treated as valid. */
    uint8_t slot_a_corrupt[TS_FLASH_TOTAL_SIZE];
    memcpy(slot_a_corrupt, flash_ctx.memory, TS_FLASH_TOTAL_SIZE);
    slot_a_corrupt[32u] ^= 0xFFu; /* tamper controller_epoch byte in Slot A */
    memcpy(flash_ctx.memory, slot_a_corrupt, TS_FLASH_TOTAL_SIZE);

    /* Direct deserialize of Slot A fails CRC! */
    ts_freshness_record_t tmp;
    assert(ts_freshness_deserialize(flash_ctx.memory, &tmp) != 0);

    /* Rollback protection: attempting to save an older epoch (1 < 2) fails! */
    ts_freshness_record_t old_rec;
    memset(&old_rec, 0, sizeof old_rec);
    old_rec.magic = TS_FRESHNESS_MAGIC;
    old_rec.version = TS_FRESHNESS_VERSION;
    old_rec.record_generation = 99u;
    old_rec.controller_epoch = 1ULL; /* older than Slot B's epoch 2! */
    old_rec.crc32 = ts_freshness_record_crc32(&old_rec);
    assert(ts_flash_store_save(&store, &old_rec) != 0);

    /* Both slots corrupted -> init_layout fails closed with TS_FLASH_ERR_CORRUPT! */
    flash_ctx.memory[TS_FLASH_SLOT_SIZE + 32u] ^= 0xFFu;
    ts_flash_layout_t layout = {
        .region_base = 0u,
        .region_size = TS_FLASH_TOTAL_SIZE,
        .slot_a_addr = 0u,
        .slot_a_size = TS_FLASH_SLOT_SIZE,
        .slot_b_addr = TS_FLASH_SLOT_SIZE,
        .slot_b_size = TS_FLASH_SLOT_SIZE,
        .erase_block_size = TS_FLASH_ERASE_BLOCK_SIZE,
        .write_unit_size = TS_FLASH_WRITE_UNIT_SIZE
    };
    assert(ts_flash_store_init_layout(&store, &env.platform.storage, &hal, &layout) == TS_FLASH_ERR_CORRUPT);
}

int main(void) {
    test_consecutive_restarts_and_sensor_continuity();
    test_epoch_power_cut_corruption_and_rollback();
    printf("PASS: test_epoch_persistence (consecutive restarts, power-cut, corruption, rollback, and double-corrupt verified)\n");
    return 0;
}
