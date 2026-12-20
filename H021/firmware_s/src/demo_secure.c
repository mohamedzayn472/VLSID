/* H021 Authenticated Standalone Wi-Fi Secure Application. */
#include "demo_logic.h"
#ifdef THERMOSEAL_DEMO_HAS_ENROLLMENT
#error Enrollment is forbidden in H021 RAM-only profile
#endif
#include "hal_data.h"
#include "volatile_wire.h"
#include "h021_wire.h"
#include "h021_key_table.h"
#include "secure_hmac_sha256.h"
#include <arm_cmse.h>
#include <string.h>

#define DEMO_MISSING_PAIR_TIMEOUT_MS 100U
#define RA6E2_UID_BASE_ADDR          0x01008190UL

int32_t demo_adc_start(const h017_run_cfg_t *cfg);
int32_t demo_adc_next(h017_sample_t *pair);
int demo_adc_finish(unsigned rows);

extern volatile uint32_t g_rstsar_pass;
extern volatile uint32_t g_demo_cleanup_latched;
volatile uint32_t g_demo_local_clear;
volatile uint32_t g_r2_fault_latched;

static ts_alarm_state alarm_state;
static uint32_t monotonic_ms, sequence;
static uint8_t frame[H021_TSA2_BYTES];
static size_t ready_len;
static int capture_alarm = 1, initialized, ready;
static uint32_t busy;
static uint64_t g_h021_device_id;
static uint64_t g_h021_boot_id;

/* Survives warm resets in Secure SRAM without Data Flash wear. */
static uint32_t g_h021_warm_boot_cnt __attribute__((section(".noinit")));

/* Preserve the original reserved SRAM locations untouched. */
static uint8_t reserved_metadata[64] __attribute__((section(".thermoseal_recovery_metadata"), used, aligned(8)));
static uint8_t reserved_record[64] __attribute__((section(".thermoseal_retained"), used, aligned(8)));

static int claim(void) { return __atomic_exchange_n(&busy, 1U, __ATOMIC_ACQUIRE) == 0U; }
static void release(void) { __atomic_store_n(&busy, 0U, __ATOMIC_RELEASE); }

static uint64_t load_le64(const uint8_t *p)
{
    uint64_t v = 0ULL;
    for (unsigned i = 0U; i < 8U; ++i)
    {
        v |= ((uint64_t)p[i]) << (8U * i);
    }
    return v;
}

static void drive_led(void)
{
    (void)R_IOPORT_PinWrite(
        &g_ioport_ctrl,
        BSP_IO_PORT_01_PIN_04,
        demo_alarm_demand(&alarm_state, capture_alarm) ? BSP_IO_LEVEL_HIGH : BSP_IO_LEVEL_LOW);
}

static void report_capture_alarm(int active)
{
    capture_alarm = active;
    drive_led();
}

static void h021_init_session_identity(void)
{
    uint8_t uid[16];
    const volatile uint32_t *uid_reg = (const volatile uint32_t *)RA6E2_UID_BASE_ADDR;
    for (unsigned i = 0U; i < 4U; ++i)
    {
        uint32_t w = uid_reg[i];
        h021_put_u32(uid + (i * 4U), w);
    }

    uint8_t uid_digest[THERMOSEAL_SHA256_BYTES];
    thermoseal_sha256(uid, sizeof(uid), uid_digest);
    g_h021_device_id = load_le64(uid_digest);

    uint32_t warm_cnt = ++g_h021_warm_boot_cnt;
    uint32_t systick_val = SysTick->VAL;
    uint32_t adc_raw = (uint32_t)R_ADC0->ADDR[0] ^ ((uint32_t)R_ADC0->ADDR[1] << 16U);

    uint8_t seed[8U + 16U + 16U];
    memcpy(seed, "H021BOOT", 8U);
    memcpy(seed + 8U, uid, 16U);
    h021_put_u32(seed + 24U, warm_cnt);
    h021_put_u32(seed + 28U, g_rstsar_pass);
    h021_put_u32(seed + 32U, systick_val);
    h021_put_u32(seed + 36U, adc_raw);

    uint8_t boot_mac[THERMOSEAL_SHA256_BYTES];
    thermoseal_hmac_sha256(g_h021_hmac_key, sizeof(g_h021_hmac_key), seed, sizeof(seed), boot_mac);
    g_h021_boot_id = load_le64(boot_mac);
    memset(seed, 0, sizeof(seed));
    memset(boot_mac, 0, sizeof(boot_mac));
}

BSP_CMSE_NONSECURE_ENTRY uint32_t thermoseal_get_version(void);
BSP_CMSE_NONSECURE_ENTRY int32_t thermoseal_h021_session_info_nsc(uint8_t *out16, size_t cap);
BSP_CMSE_NONSECURE_ENTRY int32_t thermoseal_h021_capture_nsc(
    uint32_t challenge,
    int32_t env_mc,
    uint32_t env_mrh,
    uint32_t env_valid);
BSP_CMSE_NONSECURE_ENTRY int32_t thermoseal_h021_copy_nsc(uint8_t *dst, size_t cap, size_t *len);

static int acquire(uint32_t challenge, uint8_t *output_frame)
{
    g_demo_local_clear = 0U;
    alarm_state.healthy_run = 0U;
    h017_run_cfg_t cfg;
    if (!demo_prepare_probe(challenge, &cfg) || demo_adc_start(&cfg) != 0)
    {
        return 0;
    }
    unsigned rows = 0U;
    unsigned step = 0U;
    while (rows < DEMO_PAIR_COUNT)
    {
        h017_sample_t pair;
        unsigned waited_ms = 0U;
        int32_t result;
        do
        {
            result = demo_adc_next(&pair);
            if (result != 0)
            {
                break;
            }
            R_BSP_SoftwareDelay(1U, BSP_DELAY_UNITS_MILLISECONDS);
        } while (++waited_ms < DEMO_MISSING_PAIR_TIMEOUT_MS);

        if (result != 1 || pair.sample_index != rows ||
            (pair.status_id != H017_STATUS_OK && pair.status_id != H017_STATUS_TRANSITION))
        {
            monotonic_ms += waited_ms;
            demo_observe_pair(&alarm_state, NULL, monotonic_ms);
            drive_led();
            break;
        }
        while (step + 1U < cfg.step_count && rows >= cfg.steps[step + 1U].start_sample_index)
        {
            ++step;
        }
        const ts_sample measured = {pair.dac_code, pair.adc_excitation, pair.adc_thermistor};
        if (pair.dac_code != cfg.steps[step].dac_code || pair.phase_id != cfg.steps[step].phase_id)
        {
            demo_observe_pair(&alarm_state, NULL, monotonic_ms);
            report_capture_alarm(1);
            break;
        }
        monotonic_ms += H017_PERIOD_US / 1000U;
        demo_observe_pair(&alarm_state, &pair, monotonic_ms);
        if (!ts_sample_valid(measured))
        {
            report_capture_alarm(1);
            break;
        }
        if (g_demo_local_clear != 0U)
        {
            g_demo_local_clear = 0U;
            (void)ts_alarm_request_clear(&alarm_state, monotonic_ms);
        }
        drive_led();
        if (rows % DEMO_TICKS_PER_SAMPLE == 0U)
        {
            if (!tsu_sample(output_frame, rows / DEMO_TICKS_PER_SAMPLE, measured.command, measured.excitation, measured.adc))
            {
                break;
            }
        }
        ++rows;
    }
    return demo_adc_finish(rows);
}

void hal_entry(void)
{
    ts_alarm_config config;
    ts_alarm_config_default(&config);
    initialized = ts_alarm_init(&alarm_state, &config) && (g_rstsar_pass == 1U);
    h021_init_session_identity();
    report_capture_alarm(1);
    R_BSP_NonSecureEnter();
    for (;;)
    {
        __NOP();
    }
}

static void *ns_ram(void *p, size_t n)
{
    uintptr_t a = (uintptr_t)p;
    if (a < 0x20002000U || a >= 0x2000A000U || !n || n > 0x2000A000U - a)
    {
        return NULL;
    }
    return cmse_check_address_range(p, n, CMSE_NONSECURE | CMSE_MPU_READWRITE);
}

BSP_CMSE_NONSECURE_ENTRY uint32_t thermoseal_get_version(void)
{
    return H021_GW_VERSION;
}

BSP_CMSE_NONSECURE_ENTRY int32_t thermoseal_h021_session_info_nsc(uint8_t *out16, size_t cap)
{
    if (!claim())
    {
        return -1;
    }
    if (!initialized || cap < 16U)
    {
        release();
        return -2;
    }
    uint8_t *checked = (uint8_t *)ns_ram(out16, 16U);
    if (!checked)
    {
        release();
        return -2;
    }
    h021_put_u64(checked, g_h021_device_id);
    h021_put_u64(checked + 8U, g_h021_boot_id);
    release();
    return 0;
}

BSP_CMSE_NONSECURE_ENTRY int32_t thermoseal_h021_capture_nsc(
    uint32_t challenge,
    int32_t env_mc,
    uint32_t env_mrh,
    uint32_t env_valid)
{
    if (!claim())
    {
        return -2;
    }
    ready = 0;
    ready_len = 0U;
    memset(frame, 0, sizeof(frame));
    if (!initialized || g_demo_cleanup_latched || !challenge || sequence == UINT32_MAX)
    {
        report_capture_alarm(1);
        release();
        return -1;
    }
    report_capture_alarm(1);
    int ok = acquire(challenge, frame + (H021_HDR_BYTES - TSU_HEADER));
    ++sequence;

    int32_t rc;
    int32_t safe_env_mc = env_valid ? env_mc : 0;
    uint32_t safe_env_mrh = env_valid ? env_mrh : 0U;
    if (ok && !g_demo_cleanup_latched)
    {
        report_capture_alarm(0);
        uint16_t flags = (uint16_t)((demo_alarm_demand(&alarm_state, capture_alarm) ? H021_FLAG_SECURE_ALARM_LED : 0U) |
                                    (env_valid ? H021_FLAG_ENV_VALID : 0U));
        h021_write_hdr(
            frame,
            H021_MAGIC_TSA2,
            H021_MSG_TSA2,
            g_h021_device_id,
            g_h021_boot_id,
            sequence,
            challenge,
            0,
            safe_env_mc,
            safe_env_mrh,
            flags,
            (uint16_t)H021_SAMPLE_COUNT);
        thermoseal_hmac_sha256(
            g_h021_hmac_key,
            sizeof(g_h021_hmac_key),
            frame,
            H021_HDR_BYTES + H021_SAMPLES_BYTES,
            frame + H021_HDR_BYTES + H021_SAMPLES_BYTES);
        ready_len = H021_TSA2_BYTES;
        ready = 1;
        rc = 0;
    }
    else
    {
        memset(frame, 0, sizeof(frame));
        report_capture_alarm(1);
        uint16_t flags = (uint16_t)(H021_FLAG_SECURE_ALARM_LED |
                                    H021_FLAG_SENSOR_FAULT |
                                    (env_valid ? H021_FLAG_ENV_VALID : 0U));
        h021_write_hdr(
            frame,
            H021_MAGIC_TSF2,
            H021_MSG_TSF2,
            g_h021_device_id,
            g_h021_boot_id,
            sequence,
            challenge,
            -3,
            safe_env_mc,
            safe_env_mrh,
            flags,
            0U);
        thermoseal_hmac_sha256(
            g_h021_hmac_key,
            sizeof(g_h021_hmac_key),
            frame,
            H021_HDR_BYTES,
            frame + H021_HDR_BYTES);
        ready_len = H021_TSF2_BYTES;
        ready = 1;
        rc = -3;
    }
    release();
    return rc;
}

BSP_CMSE_NONSECURE_ENTRY int32_t thermoseal_h021_copy_nsc(uint8_t *dst, size_t cap, size_t *len)
{
    if (!claim())
    {
        return -1;
    }
    if (!ready || (ready_len != H021_TSA2_BYTES && ready_len != H021_TSF2_BYTES))
    {
        release();
        return -1;
    }
    if (cap < ready_len || ((uintptr_t)len % _Alignof(size_t)))
    {
        release();
        return -2;
    }
    uint8_t *checked_dst = (uint8_t *)ns_ram(dst, ready_len);
    size_t *checked_len = (size_t *)ns_ram(len, sizeof(*len));
    if (!checked_dst || !checked_len)
    {
        release();
        return -2;
    }
    uintptr_t a = (uintptr_t)checked_dst;
    uintptr_t b = (uintptr_t)checked_len;
    if (a < b + sizeof(*len) && b < a + ready_len)
    {
        release();
        return -2;
    }
    size_t n = ready_len;
    ready = 0;
    ready_len = 0U;
    memcpy(checked_dst, frame, n);
    *checked_len = n;
    memset(frame, 0, sizeof(frame));
    release();
    return 0;
}
