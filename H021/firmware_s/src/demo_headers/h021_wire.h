#ifndef H021_WIRE_H
#define H021_WIRE_H

#include <stdint.h>
#include <stddef.h>

#define H021_GW_VERSION      0x00040001U
#define H021_PROTO_VER       0x0201U
#define H021_MSG_TSA2        1U
#define H021_MSG_TSF2        2U
#define H021_MAGIC_TSA2      0x32415354U /* "TSA2" little-endian */
#define H021_MAGIC_TSF2      0x32465354U /* "TSF2" little-endian */

#define H021_HDR_BYTES       48U
#define H021_SAMPLE_COUNT    96U
#define H021_SAMPLES_BYTES   (H021_SAMPLE_COUNT * 6U) /* 576U */
#define H021_TAG_BYTES       32U
#define H021_TSA2_BYTES      (H021_HDR_BYTES + H021_SAMPLES_BYTES + H021_TAG_BYTES) /* 656U */
#define H021_TSF2_BYTES      (H021_HDR_BYTES + H021_TAG_BYTES)                     /* 80U  */

#define H021_FLAG_SECURE_ALARM_LED (1U << 0)
#define H021_FLAG_ENV_VALID        (1U << 1)
#define H021_FLAG_SENSOR_FAULT     (1U << 2)
#define H021_FLAG_LOCAL_WARN       (1U << 3)
#define H021_FLAG_LOCAL_ALARM      (1U << 4)
#define H021_FLAG_MOISTURE_WARN    (1U << 5)

static inline void h021_put_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t) (v & 0xFFU);
    p[1] = (uint8_t) ((v >> 8U) & 0xFFU);
}

static inline void h021_put_u32(uint8_t *p, uint32_t v)
{
    h021_put_u16(p, (uint16_t) (v & 0xFFFFU));
    h021_put_u16(p + 2U, (uint16_t) ((v >> 16U) & 0xFFFFU));
}

static inline void h021_put_u64(uint8_t *p, uint64_t v)
{
    h021_put_u32(p, (uint32_t) (v & 0xFFFFFFFFULL));
    h021_put_u32(p + 4U, (uint32_t) ((v >> 32U) & 0xFFFFFFFFULL));
}

static inline void h021_write_hdr(
    uint8_t *dst,
    uint32_t magic,
    uint16_t msg_type,
    uint64_t device_id,
    uint64_t boot_id,
    uint32_t seq,
    uint32_t challenge,
    int32_t  acq_status,
    int32_t  env_temp_mc,
    uint32_t env_rh_mrh,
    uint16_t flags,
    uint16_t sample_count)
{
    h021_put_u32(dst + 0U, magic);
    h021_put_u16(dst + 4U, (uint16_t) H021_PROTO_VER);
    h021_put_u16(dst + 6U, msg_type);
    h021_put_u64(dst + 8U, device_id);
    h021_put_u64(dst + 16U, boot_id);
    h021_put_u32(dst + 24U, seq);
    h021_put_u32(dst + 28U, challenge);
    h021_put_u32(dst + 32U, (uint32_t) acq_status);
    h021_put_u32(dst + 36U, (uint32_t) env_temp_mc);
    h021_put_u32(dst + 40U, env_rh_mrh);
    h021_put_u16(dst + 44U, flags);
    h021_put_u16(dst + 46U, sample_count);
}

#endif /* H021_WIRE_H */
