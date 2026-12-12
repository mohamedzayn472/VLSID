#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <windows.h>

#include "demo_secure.c"

#define DF_BASE 0x08000000U
#define DF_SIZE 4096U
#define DEMO_FRAME_SIZE (TS_HEADER_SIZE + 4U * DEMO_SAMPLE_COUNT + TS_TAG_SIZE)

int g_flash0_ctrl, g_flash0_cfg, g_ioport_ctrl;
static int led;
static uint8_t *flash_memory;
static unsigned boot_writes;
static int g_h017_uart0_ctrl, g_h017_uart0_cfg;
static int uart_open, uart_failure;
static uint8_t serial[2U + DEMO_FRAME_SIZE];
static size_t serial_length;

static fsp_err_t R_SCI_UART_Open(int *ctrl, const int *cfg);
static fsp_err_t R_SCI_UART_Close(int *ctrl);
static int uart_write_blocking_ns(const char *data, size_t size, uint32_t *errors, uint32_t *timeouts);

#define hal_entry demo_ns_entry
#include "demo_ns.inc"
#undef hal_entry

static h017_diag_ctx_t g_h017;
static unsigned clock_ms;
static double thermal_state;
static uint16_t adc_code;
static int missing_ticks, skip_scan, low_adc_at = -1, request_clear_at = -1;

static int32_t demo_h017_configure(const h017_run_cfg_t *cfg)
{
    clock_ms = 0U;
    thermal_state = 0.0;
    return h017_diag_init(&g_h017, cfg, NULL, NULL);
}

static int32_t demo_h017_arm(void)
{
    return FSP_SUCCESS;
}

static void h017_disarm_and_close_internal(uint8_t clean)
{
    h017_finish_run(&g_h017, clean);
}

#include "demo_adc.inc"

void R_BSP_SoftwareDelay(unsigned ms, int units)
{
    assert(ms == 1U && units == BSP_DELAY_UNITS_MILLISECONDS);
    ++clock_ms;
    if (missing_ticks || clock_ms % (H017_PERIOD_US / 1000U) != 0U) return;
    const uint64_t now_us = clock_ms * 1000U;
    if (h017_on_timer_tick(&g_h017, now_us, NULL, NULL) != H017_TICK_START_ADC) return;
    const unsigned index = g_h017.pending_sample_index;
    const uint16_t drive = g_h017.pending_dac_code;
    if (skip_scan && index == 2U) return;
    if (index % DEMO_TICKS_PER_SAMPLE == 0U)
    {
        const double resistance = 10000.0 - 400.0 * thermal_state;
        adc_code = (uint16_t)lround(drive * resistance / (4720.0 + resistance));
        const double voltage = adc_code * 3.3 / 4095.0;
        const double measured = 4720.0 * adc_code / (drive - adc_code);
        thermal_state += -expm1(-0.5 / 4.0) * (1000.0 * voltage * voltage / measured - thermal_state);
    }
    if ((int)index == request_clear_at) g_demo_local_clear = 1U;
    const uint16_t measured_adc = (int)index == low_adc_at ? 0U : adc_code;
    if (h017_on_adc_scan_end(&g_h017, drive, measured_adc, now_us + 5U, NULL, NULL))
        h017_finish_run(&g_h017, 1U);
}

fsp_err_t R_IOPORT_PinWrite(int *ctrl, int pin, int level)
{
    assert(ctrl == &g_ioport_ctrl && pin == BSP_IO_PORT_01_PIN_04);
    led = level;
    return FSP_SUCCESS;
}

fsp_err_t R_FLASH_HP_Open(int *ctrl, const int *cfg)
{
    assert(ctrl == &g_flash0_ctrl && cfg == &g_flash0_cfg && *ctrl == 0);
    *ctrl = 1;
    return FSP_SUCCESS;
}

fsp_err_t R_FLASH_HP_Close(int *ctrl)
{
    assert(*ctrl == 1);
    *ctrl = 0;
    return FSP_SUCCESS;
}

fsp_err_t R_FLASH_HP_BlankCheck(int *ctrl, uint32_t address, size_t size, flash_result_t *result)
{
    assert(*ctrl == 1 && readable_slot(address) && size == DEMO_FLASH_BLOCK_BYTES);
    *result = FLASH_RESULT_BLANK;
    for (size_t i = 0; i < size; ++i)
        if (flash_memory[address - DF_BASE + i] != 0xffU) *result = FLASH_RESULT_NOT_BLANK;
    return FSP_SUCCESS;
}

fsp_err_t R_FLASH_HP_Erase(int *ctrl, uint32_t address, size_t blocks)
{
    assert(*ctrl == 1 && boot_slot(address) && blocks == 1U);
    memset(flash_memory + address - DF_BASE, 0xff, DEMO_FLASH_BLOCK_BYTES);
    return FSP_SUCCESS;
}

fsp_err_t R_FLASH_HP_Write(int *ctrl, uintptr_t source, uint32_t address, uint32_t length)
{
    assert(*ctrl == 1 && boot_slot(address & ~63U));
    assert((source % 4U) == 0U && (length == 60U || length == 4U));
    uint8_t *target = flash_memory + address - DF_BASE;
    const uint8_t *input = (const uint8_t *)source;
    for (unsigned i = 0; i < length; ++i)
    {
        assert((target[i] & input[i]) == input[i]);
        target[i] = input[i];
    }
    ++boot_writes;
    return FSP_SUCCESS;
}

static fsp_err_t R_SCI_UART_Open(int *ctrl, const int *cfg)
{
    assert(ctrl == &g_h017_uart0_ctrl && cfg == &g_h017_uart0_cfg && !uart_open);
    serial_length = 0;
    uart_open = 1;
    return FSP_SUCCESS;
}

static fsp_err_t R_SCI_UART_Close(int *ctrl)
{
    assert(ctrl == &g_h017_uart0_ctrl && uart_open);
    uart_open = 0;
    return FSP_SUCCESS;
}

static int uart_write_blocking_ns(const char *data, size_t size, uint32_t *errors, uint32_t *timeouts)
{
    assert(uart_open && size <= sizeof(serial) - serial_length && !*errors && !*timeouts);
    if (uart_failure)
    {
        ++*timeouts;
        return -1;
    }
    memcpy(serial + serial_length, data, size);
    serial_length += size;
    return 0;
}

static int model_nonsecure_ram(const void *ptr, size_t size, int write)
{
    const uintptr_t start = (uintptr_t)ptr;
    assert(write);
    return size > 0U && (start < DF_BASE || start >= DF_BASE + DF_SIZE);
}

static void seed_store(const char *key_path)
{
    ts_board_prov_slot_t key = {.magic = TS_BOARD_PROV_MAGIC, .version = 1U,
        .device_id = 42U, .key_version = 1U, .prov_generation = 1U, .commit = TS_BOARD_PROV_COMMIT};
    FILE *file = fopen(key_path, "rb");
    assert(file && fread(key.key, 1, sizeof(key.key), file) == sizeof(key.key) && fgetc(file) == EOF);
    assert(fclose(file) == 0);
    key.crc32 = sensor_store_crc32(&key, offsetof(ts_board_prov_slot_t, crc32));
    memcpy(flash_memory + TS_BOARD_KEY_SLOT_A_ADDR - DF_BASE, &key, sizeof(key));
    ts_board_boot_slot_t boot = {.magic = TS_BOARD_BOOT_MAGIC, .version = 1U,
        .boot_id = 10U, .generation = 1U, .commit = TS_BOARD_BOOT_COMMIT};
    boot.crc32 = sensor_store_crc32(&boot, offsetof(ts_board_boot_slot_t, crc32));
    memcpy(flash_memory + TS_BOARD_BOOT_SLOT_A_ADDR - DF_BASE, &boot, sizeof(boot));
}

int main(int argc, char **argv)
{
    const uint32_t challenge = 0x12345678U;
    assert(argc == 3);
    flash_memory = VirtualAlloc((void *)(uintptr_t)DF_BASE, DF_SIZE, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    assert((uintptr_t)flash_memory == DF_BASE);
    memset(flash_memory, 0xff, DF_SIZE);

    demo_initialize(NULL, model_nonsecure_ram);
    assert(g_demo_startup_status == TS_GW_ERR_STATE && led && !boot_writes);
    assert(capture_and_send(challenge) == TS_GW_ERR_STATE && !serial_length);
    seed_store(argv[1]);
    demo_initialize(NULL, model_nonsecure_ram);
    assert(g_demo_startup_status == TS_GW_OK && lifecycle.auth.boot_id == 11U && boot_writes == 2U);
    assert(capture_and_send(challenge) == TS_GW_OK && led && (serial[7] & TS_UNENROLLED));
    assert(g_h017.meta.scheduled_scans == 2400U && g_h017.meta.emitted_pair_count == 2400U);
    assert(g_h017.meta.applied_dac_count == 5U && g_h017.meta.incomplete_scans == 0U);
    assert(serial_length == sizeof(serial) && serial[0] == 0xc8U && serial[1] == 0x01U);
    size_t length;
    assert(thermoseal_demo_copy_nsc(serial, sizeof(serial), &length) == TS_GW_ERR_NO_FRAME);
    FILE *uart = fopen(argv[2], "wb");
    assert(uart && fwrite(serial, 1, serial_length, uart) == serial_length);
    assert(fclose(uart) == 0);
    puts("PASS blank startup, A/B boot readback, 2400 pairs, 96-sample TSW1 export and consume-once");

    const ts_enrollment simulated_enrollment = {{10000.0, 400.0, 4.0}, {50.0, 100.0, 1.0}, 4.0, 0.5, 3.0};
    demo_initialize(&simulated_enrollment, model_nonsecure_ram);
    assert(g_demo_startup_status == TS_GW_OK && lifecycle.auth.boot_id == 12U && boot_writes == 4U);
    assert(capture_and_send(challenge) == TS_GW_OK && !led && serial[7] == TS_PROBE);
    low_adc_at = 26;
    assert(capture_and_send(challenge) == TS_GW_OK && led && serial[7] == TS_PROBE);
    assert(alarm_state.latch == TS_ALARM_LATCHED);
    low_adc_at = -1;
    g_demo_local_clear = 1U;
    assert(capture_and_send(challenge) == TS_GW_OK && led && !g_demo_local_clear);
    request_clear_at = 0;
    assert(capture_and_send(challenge) == TS_GW_OK && led && !g_demo_local_clear);
    puts("PASS stale and first-pair clear requests cannot release the latch");
    low_adc_at = 1;
    request_clear_at = 3;
    assert(capture_and_send(challenge) == TS_GW_OK && led);
    request_clear_at = 4;
    assert(capture_and_send(challenge) == TS_GW_OK && !led);
    low_adc_at = 25;
    request_clear_at = 28;
    assert(capture_and_send(challenge) == TS_GW_OK && led && (serial[7] & TS_DROPOUT));
    assert(alarm_state.latch == TS_ALARM_CLEAR);
    puts("PASS simulated enrolled baseline, dropout latch, early clear denial and independent capture alarm");

    low_adc_at = request_clear_at = -1;
    skip_scan = 1;
    assert(capture_and_send(challenge) == TS_GW_ERR_CAPTURE && led && !serial_length);
    assert(g_h017.meta.incomplete_scans == 1U && !g_h017.active);
    skip_scan = 0;
    missing_ticks = 1;
    assert(capture_and_send(challenge) == TS_GW_ERR_CAPTURE && led && !serial_length);
    assert(clock_ms == DEMO_MISSING_PAIR_TIMEOUT_MS && !g_h017.active && !uart_open);
    missing_ticks = 0;
    assert(capture_and_send(0U) == TS_GW_ERR_CAPTURE && led && !serial_length);
    assert(thermoseal_demo_capture_nsc(challenge) == TS_GW_OK);
    assert(thermoseal_demo_copy_nsc(flash_memory, DEMO_FRAME_SIZE, &length) == TS_GW_ERR_BAD_PTR);
    assert(thermoseal_demo_copy_nsc(serial, DEMO_FRAME_SIZE - 1U, &length) == TS_GW_ERR_CAPACITY);
    assert(thermoseal_demo_copy_nsc(serial, sizeof(serial), &length) == TS_GW_OK && length == DEMO_FRAME_SIZE);
    uart_failure = 1;
    assert(capture_and_send(challenge) == -2 && !uart_open && !serial_length);
    puts("PASS missed scan, trigger timeout and no export, zero challenge, copy bounds, UART TX error");
    assert(VirtualFree(flash_memory, 0U, MEM_RELEASE));
    return 0;
}
