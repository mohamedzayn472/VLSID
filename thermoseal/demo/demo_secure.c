#include "demo_logic.h"
#include "hal_data.h"
#include "sensor_lifecycle.h"
#include <string.h>

#ifdef THERMOSEAL_DEMO_HAS_ENROLLMENT
#include "demo_enrollment.h"
#endif

#define DEMO_FLASH_BLOCK_BYTES 64U
#define DEMO_MISSING_PAIR_TIMEOUT_MS 1000U

int32_t demo_adc_start(const h017_run_cfg_t *cfg);
int32_t demo_adc_next(h017_sample_t *pair);
int demo_adc_finish(unsigned rows);
uint32_t thermoseal_get_version(void);
int32_t thermoseal_demo_capture_nsc(uint32_t challenge);
int32_t thermoseal_demo_copy_nsc(uint8_t *out, size_t capacity, size_t *length);

volatile int32_t g_demo_startup_status;
volatile int32_t g_demo_store_status;
/* Secure-only operator request. Inspect the linked map before board testing. */
volatile uint32_t g_demo_local_clear;
static sensor_lifecycle_t lifecycle;
static ts_alarm_state alarm_state;
static uint32_t monotonic_ms;
static int capture_alarm = 1;

_Static_assert(TS_BOARD_KEY_SLOT_A_ADDR == 0x08000E00U, "Unexpected first demo key slot");
_Static_assert(TS_BOARD_KEY_SLOT_A_ADDR + DEMO_FLASH_BLOCK_BYTES == TS_BOARD_KEY_SLOT_B_ADDR, "Unexpected second key slot");
_Static_assert(TS_BOARD_KEY_SLOT_B_ADDR + DEMO_FLASH_BLOCK_BYTES == TS_BOARD_BOOT_SLOT_A_ADDR, "Key and boot allocation overlap");
_Static_assert(TS_BOARD_BOOT_SLOT_A_ADDR + DEMO_FLASH_BLOCK_BYTES == TS_BOARD_BOOT_SLOT_B_ADDR, "Unexpected second boot slot");
_Static_assert(TS_BOARD_BOOT_SLOT_B_ADDR + DEMO_FLASH_BLOCK_BYTES == 0x08000F00U, "Boot slots must end before the recovery journal");

static void drive_led(void)
{
    (void)R_IOPORT_PinWrite(&g_ioport_ctrl, BSP_IO_PORT_01_PIN_04,
        demo_alarm_demand(&alarm_state, capture_alarm) ? BSP_IO_LEVEL_HIGH : BSP_IO_LEVEL_LOW);
}

static void report_capture_alarm(int active)
{
    capture_alarm = active;
    drive_led();
}

static int readable_slot(uint32_t address)
{
    return address == TS_BOARD_KEY_SLOT_A_ADDR || address == TS_BOARD_KEY_SLOT_B_ADDR ||
           address == TS_BOARD_BOOT_SLOT_A_ADDR || address == TS_BOARD_BOOT_SLOT_B_ADDR;
}

static int boot_slot(uint32_t address)
{
    return address == TS_BOARD_BOOT_SLOT_A_ADDR || address == TS_BOARD_BOOT_SLOT_B_ADDR;
}

static int flash_read(void *context, uint32_t address, void *out, size_t length)
{
    (void)context;
    const uint32_t block = address & ~(DEMO_FLASH_BLOCK_BYTES - 1U);
    const uint32_t offset = address - block;
    const int full_slot = readable_slot(block) && offset == 0U && length == DEMO_FLASH_BLOCK_BYTES;
    const int boot_readback = boot_slot(block) &&
        ((offset == 0U && length == 60U) || (offset == 60U && length == 4U));
    if (!full_slot && !boot_readback) return -1;
    memcpy(out, (const void *)(uintptr_t)address, length);
    return 0;
}

static int flash_blank(void *context, uint32_t address, int *blank)
{
    (void)context;
    if (!readable_slot(address) || R_FLASH_HP_Open(&g_flash0_ctrl, &g_flash0_cfg) != FSP_SUCCESS) return -1;
    flash_result_t result = FLASH_RESULT_BGO_ACTIVE;
    const fsp_err_t rc = R_FLASH_HP_BlankCheck(&g_flash0_ctrl, address, DEMO_FLASH_BLOCK_BYTES, &result);
    const fsp_err_t close_rc = R_FLASH_HP_Close(&g_flash0_ctrl);
    if (rc != FSP_SUCCESS || close_rc != FSP_SUCCESS ||
        (result != FLASH_RESULT_BLANK && result != FLASH_RESULT_NOT_BLANK)) return -1;
    *blank = result == FLASH_RESULT_BLANK;
    return 0;
}

static int flash_erase_boot(void *context, uint32_t address)
{
    (void)context;
    if (!boot_slot(address) || R_FLASH_HP_Open(&g_flash0_ctrl, &g_flash0_cfg) != FSP_SUCCESS) return -1;
    const fsp_err_t rc = R_FLASH_HP_Erase(&g_flash0_ctrl, address, 1U);
    const fsp_err_t close_rc = R_FLASH_HP_Close(&g_flash0_ctrl);
    return rc == FSP_SUCCESS && close_rc == FSP_SUCCESS ? 0 : -1;
}

static int flash_write_boot(void *context, uint32_t address, const void *data, size_t length)
{
    (void)context;
    const uint32_t block = address & ~(DEMO_FLASH_BLOCK_BYTES - 1U);
    const uint32_t offset = address - block;
    if (!boot_slot(block) ||
        !((offset == 0U && length == 60U) || (offset == 60U && length == 4U)) ||
        R_FLASH_HP_Open(&g_flash0_ctrl, &g_flash0_cfg) != FSP_SUCCESS) return -1;
    const fsp_err_t rc = R_FLASH_HP_Write(&g_flash0_ctrl, (uintptr_t)data, address, (uint32_t)length);
    const fsp_err_t close_rc = R_FLASH_HP_Close(&g_flash0_ctrl);
    return rc == FSP_SUCCESS && close_rc == FSP_SUCCESS ? 0 : -1;
}

static int acquire(uint32_t challenge, uint32_t interval_us, ts_sample *samples, uint16_t count)
{
    /* A local clear belongs only to the current active acquisition. */
    g_demo_local_clear = 0U;
    alarm_state.healthy_run = 0U;
    h017_run_cfg_t cfg;
    if (interval_us != DEMO_SAMPLE_PERIOD_US || count != DEMO_SAMPLE_COUNT ||
        !demo_prepare_probe(challenge, &cfg) || demo_adc_start(&cfg) != 0)
    {
        return 0;
    }
    unsigned rows = 0;
    while (rows < DEMO_PAIR_COUNT)
    {
        h017_sample_t pair;
        unsigned waited_ms = 0U;
        int32_t result;
        do
        {
            result = demo_adc_next(&pair);
            if (result != 0) break;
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
        monotonic_ms += H017_PERIOD_US / 1000U;
        demo_observe_pair(&alarm_state, &pair, monotonic_ms);
        if (g_demo_local_clear != 0U)
        {
            g_demo_local_clear = 0U;
            (void)ts_alarm_request_clear(&alarm_state, monotonic_ms);
        }
        drive_led();
        if (rows % DEMO_TICKS_PER_SAMPLE == 0U)
        {
            samples[rows / DEMO_TICKS_PER_SAMPLE] = (ts_sample){pair.dac_code, pair.adc_thermistor};
        }
        ++rows;
    }
    return demo_adc_finish(rows);
}

static void demo_initialize(const ts_enrollment *enrollment, ts_ns_range_ok_fn ns_check)
{
    ts_alarm_config alarm_config;
    ts_alarm_config_default(&alarm_config);
    (void)ts_alarm_init(&alarm_state, &alarm_config);
    report_capture_alarm(1);
    const sensor_flash_hal_t flash = {flash_read, flash_blank, flash_erase_boot, flash_write_boot, NULL};
    const sensor_lifecycle_hw_t hardware = {acquire, report_capture_alarm};
    /* Prior resistor reading and nominal reference. Pending buffered-run calibration. */
    const ts_fit_config fit = {4720.0, 3.3, 12.0, 12.0};
    sensor_store_err_t store_status = SENSOR_STORE_OK;
    g_demo_startup_status = (int32_t)sensor_lifecycle_init(
        &lifecycle, &flash, 0, 0, &hardware, &fit, enrollment, ns_check, &store_status);
    g_demo_store_status = (int32_t)store_status;
}

void hal_entry(void)
{
#ifdef THERMOSEAL_DEMO_HAS_ENROLLMENT
    demo_initialize(&demo_enrollment, NULL);
#else
    demo_initialize(NULL, NULL);
#endif
    R_BSP_NonSecureEnter();
    for (;;) { __NOP(); }
}

BSP_CMSE_NONSECURE_ENTRY
uint32_t thermoseal_get_version(void)
{
    return 0x00010000U;
}

BSP_CMSE_NONSECURE_ENTRY
int32_t thermoseal_demo_capture_nsc(uint32_t challenge)
{
    if (!lifecycle.initialized || !lifecycle.auth.signing_enabled) return (int32_t)TS_GW_ERR_STATE;
    return (int32_t)ts_gw_run_probe_challenge(&lifecycle.gw, challenge,
                                             DEMO_SAMPLE_PERIOD_US, DEMO_SAMPLE_COUNT);
}

BSP_CMSE_NONSECURE_ENTRY
int32_t thermoseal_demo_copy_nsc(uint8_t *out, size_t capacity, size_t *length)
{
    if (!lifecycle.initialized || !lifecycle.auth.signing_enabled) return (int32_t)TS_GW_ERR_STATE;
    return (int32_t)ts_gw_copy_frame(&lifecycle.gw, out, capacity, length);
}
