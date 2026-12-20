/* H021 Authenticated Standalone Wi-Fi Non-Secure Application. */
#include "volatile_wire.h"
#include "h021_wire.h"
#include "h020_local_eval.h"

extern uint32_t thermoseal_get_version(void);
extern int32_t thermoseal_h021_capture_nsc(
    uint32_t challenge,
    int32_t env_mc,
    uint32_t env_mrh,
    uint32_t env_valid);
extern int32_t thermoseal_h021_copy_nsc(uint8_t *out, size_t capacity, size_t *length);
extern int r2_env_measure(int32_t *mc, uint32_t *mrh);
extern int r2_net_send(const uint8_t *p, size_t n);

volatile uint32_t g_demo_challenge, g_demo_trigger, g_demo_gateway_version;
volatile int32_t g_demo_last_status, g_r2_env_status, g_r2_net_status, g_r2_usb_status;
volatile uint32_t g_r2_net_arm;
volatile uint32_t g_h020_state;
h020_eval_result g_h020_eval;

enum {
    H020_STATE_BOOT = 0,
    H020_STATE_READY = 3,
    H020_STATE_ACQUIRING = 4,
    H020_STATE_PROCESSING = 5,
    H020_STATE_LOCAL_ALARM = 6,
    H020_STATE_NET_TX = 7,
    H020_STATE_COOLDOWN = 8,
    H020_STATE_RECOVERY = 9
};

static uint8_t packet[2U + H021_TSA2_BYTES];
static uint32_t request_seq;

static inline void h020_buzzer_set(uint8_t on)
{
    R_PORT4->PCNTR3 = on ? (1UL << 8) : (1UL << 24);
}

static void h020_drive_alarm(uint8_t verdict)
{
    if (verdict == H020_VERDICT_ALARM)
    {
        h020_buzzer_set(1U);
        R_BSP_SoftwareDelay(1000U, BSP_DELAY_UNITS_MILLISECONDS);
    }
    else if (verdict == H020_VERDICT_THERMAL_WARN || verdict == H020_VERDICT_MOISTURE_WARN)
    {
        for (unsigned k = 0U; k < 2U; k++)
        {
            h020_buzzer_set(1U);
            R_BSP_SoftwareDelay(250U, BSP_DELAY_UNITS_MILLISECONDS);
            h020_buzzer_set(0U);
            R_BSP_SoftwareDelay(250U, BSP_DELAY_UNITS_MILLISECONDS);
        }
    }
    h020_buzzer_set(0U);
}

void hal_entry(void)
{
    g_h020_state = H020_STATE_BOOT;
    h020_buzzer_set(0U);
    g_demo_last_status = INT32_MIN;
    g_r2_usb_status = 1;
    g_r2_net_arm = 1U;
    uint32_t gw = thermoseal_get_version();
    g_demo_gateway_version = gw;
    R_BSP_SoftwareDelay(H020_BOOT_SETTLE_MS, BSP_DELAY_UNITS_MILLISECONDS);
    if (gw != H021_GW_VERSION)
    {
        g_demo_last_status = -10;
        g_h020_state = H020_STATE_RECOVERY;
        for (;;)
        {
            R_BSP_SoftwareDelay(H020_COOLDOWN_MS, BSP_DELAY_UNITS_MILLISECONDS);
        }
    }
    g_h020_state = H020_STATE_READY;
    for (;;)
    {
        uint32_t seq = ++request_seq;
        uint32_t challenge = 0xA2100000U | (seq & 0x00FFFFFFU);
        g_demo_challenge = challenge;
        g_h020_state = H020_STATE_ACQUIRING;

        int32_t mc = 0;
        uint32_t mrh = 0U;
        int env_rc = r2_env_measure(&mc, &mrh);
        g_r2_env_status = env_rc;
        int env_valid = (env_rc == 0);

        uint8_t *p = packet + 2U;
        int32_t rc = thermoseal_h021_capture_nsc(challenge, mc, mrh, env_valid ? 1U : 0U);
        size_t length = 0U;
        int32_t copy_rc = thermoseal_h021_copy_nsc(p, H021_TSA2_BYTES, &length);

        g_h020_state = H020_STATE_PROCESSING;
        size_t tx_len = 0U;
        if (copy_rc == 0 && length == H021_TSA2_BYTES && rc == 0)
        {
            h021_put_u16(packet, (uint16_t)H021_TSA2_BYTES);
            tx_len = 2U + H021_TSA2_BYTES;
            uint16_t sec_alarm_flag = h020_u16_le(p + 44U) & (uint16_t)H021_FLAG_SECURE_ALARM_LED;
            (void)h020_eval_samples_body(p + H021_HDR_BYTES, (uint16_t)H021_SAMPLE_COUNT, sec_alarm_flag, env_valid, mc, mrh, &g_h020_eval);
        }
        else if (copy_rc == 0 && length == H021_TSF2_BYTES)
        {
            h021_put_u16(packet, (uint16_t)H021_TSF2_BYTES);
            tx_len = 2U + H021_TSF2_BYTES;
            g_h020_eval.verdict = H020_VERDICT_SENSOR_FAULT;
        }
        else
        {
            if (rc == 0)
            {
                rc = (copy_rc != 0) ? copy_rc : -13;
            }
            g_h020_eval.verdict = H020_VERDICT_SENSOR_FAULT;
        }
        g_demo_last_status = rc;

        g_h020_state = H020_STATE_LOCAL_ALARM;
        h020_drive_alarm(g_h020_eval.verdict);

        g_h020_state = H020_STATE_NET_TX;
        g_r2_net_status = (tx_len > 0U) ? r2_net_send(packet, tx_len) : -1;

        g_h020_state = H020_STATE_COOLDOWN;
        R_BSP_SoftwareDelay(H020_COOLDOWN_MS, BSP_DELAY_UNITS_MILLISECONDS);
    }
}
