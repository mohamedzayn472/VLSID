#include "secure_hmac_sha256.h"
#include <string.h>

typedef struct
{
    uint32_t state[8];
    uint64_t total_bits;
    uint8_t buffer[64];
    size_t buffer_len;
} sha256_ctx_t;

static const uint32_t sha256_k[64] = {
    0x428a2f98U, 0x71374491U, 0xb5c0fbcfU, 0xe9b5dba5U, 0x3956c25bU, 0x59f111f1U, 0x923f82a4U, 0xab1c5ed5U,
    0xd807aa98U, 0x12835b01U, 0x243185beU, 0x550c7dc3U, 0x72be5d74U, 0x80deb1feU, 0x9bdc06a7U, 0xc19bf174U,
    0xe49b69c1U, 0xefbe4786U, 0x0fc19dc6U, 0x240ca1ccU, 0x2de92c6fU, 0x4a7484aaU, 0x5cb0a9dcU, 0x76f988daU,
    0x983e5152U, 0xa831c66dU, 0xb00327c8U, 0xbf597fc7U, 0xc6e00bf3U, 0xd5a79147U, 0x06ca6351U, 0x14292967U,
    0x27b70a85U, 0x2e1b2138U, 0x4d2c6dfcU, 0x53380d13U, 0x650a7354U, 0x766a0abbU, 0x81c2c92eU, 0x92722c85U,
    0xa2bfe8a1U, 0xa81a664bU, 0xc24b8b70U, 0xc76c51a3U, 0xd192e819U, 0xd6990624U, 0xf40e3585U, 0x106aa070U,
    0x19a4c116U, 0x1e376c08U, 0x2748774cU, 0x34b0bcb5U, 0x391c0cb3U, 0x4ed8aa4aU, 0x5b9cca4fU, 0x682e6ff3U,
    0x748f82eeU, 0x78a5636fU, 0x84c87814U, 0x8cc70208U, 0x90befffaU, 0xa4506cebU, 0xbef9a3f7U, 0xc67178f2U
};

static uint32_t rotr32(uint32_t x, unsigned int n)
{
    return (x >> n) | (x << (32U - n));
}

static uint32_t load_be32(const uint8_t * p)
{
    return ((uint32_t) p[0] << 24U) | ((uint32_t) p[1] << 16U) |
           ((uint32_t) p[2] << 8U) | (uint32_t) p[3];
}

static void store_be32(uint8_t * p, uint32_t v)
{
    p[0] = (uint8_t) (v >> 24U);
    p[1] = (uint8_t) (v >> 16U);
    p[2] = (uint8_t) (v >> 8U);
    p[3] = (uint8_t) v;
}

static void __attribute__((noinline)) sha256_transform(sha256_ctx_t * ctx, const uint8_t block[64])
{
    uint32_t w[16];
    for (unsigned int i = 0U; i < 16U; ++i)
    {
        w[i] = load_be32(block + (4U * i));
    }

    uint32_t a = ctx->state[0];
    uint32_t b = ctx->state[1];
    uint32_t c = ctx->state[2];
    uint32_t d = ctx->state[3];
    uint32_t e = ctx->state[4];
    uint32_t f = ctx->state[5];
    uint32_t g = ctx->state[6];
    uint32_t h = ctx->state[7];

    for (unsigned int i = 0U; i < 64U; ++i)
    {
        uint32_t wi;
        if (i < 16U)
        {
            wi = w[i];
        }
        else
        {
            uint32_t w15 = w[(i - 15U) & 15U];
            uint32_t w2 = w[(i - 2U) & 15U];
            uint32_t s0 = rotr32(w15, 7U) ^ rotr32(w15, 18U) ^ (w15 >> 3U);
            uint32_t s1 = rotr32(w2, 17U) ^ rotr32(w2, 19U) ^ (w2 >> 10U);
            wi = w[i & 15U] + s0 + w[(i - 7U) & 15U] + s1;
            w[i & 15U] = wi;
        }

        uint32_t S1 = rotr32(e, 6U) ^ rotr32(e, 11U) ^ rotr32(e, 25U);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t temp1 = h + S1 + ch + sha256_k[i] + wi;
        uint32_t S0 = rotr32(a, 2U) ^ rotr32(a, 13U) ^ rotr32(a, 22U);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t temp2 = S0 + maj;

        h = g;
        g = f;
        f = e;
        e = d + temp1;
        d = c;
        c = b;
        b = a;
        a = temp1 + temp2;
    }

    ctx->state[0] += a;
    ctx->state[1] += b;
    ctx->state[2] += c;
    ctx->state[3] += d;
    ctx->state[4] += e;
    ctx->state[5] += f;
    ctx->state[6] += g;
    ctx->state[7] += h;
    memset(w, 0, sizeof(w));
}

static void sha256_init(sha256_ctx_t * ctx)
{
    ctx->state[0] = 0x6a09e667U;
    ctx->state[1] = 0xbb67ae85U;
    ctx->state[2] = 0x3c6ef372U;
    ctx->state[3] = 0xa54ff53aU;
    ctx->state[4] = 0x510e527fU;
    ctx->state[5] = 0x9b05688cU;
    ctx->state[6] = 0x1f83d9abU;
    ctx->state[7] = 0x5be0cd19U;
    ctx->total_bits = 0U;
    ctx->buffer_len = 0U;
}

static void sha256_update(sha256_ctx_t * ctx, const uint8_t * data, size_t len)
{
    if ((NULL == data) || (0U == len))
    {
        return;
    }

    ctx->total_bits += ((uint64_t) len) * 8U;
    size_t pos = 0U;

    if (ctx->buffer_len > 0U)
    {
        size_t take = 64U - ctx->buffer_len;
        if (take > len)
        {
            take = len;
        }
        memcpy(ctx->buffer + ctx->buffer_len, data, take);
        ctx->buffer_len += take;
        pos += take;
        if (64U == ctx->buffer_len)
        {
            sha256_transform(ctx, ctx->buffer);
            ctx->buffer_len = 0U;
        }
    }

    while ((pos + 64U) <= len)
    {
        sha256_transform(ctx, data + pos);
        pos += 64U;
    }

    if (pos < len)
    {
        ctx->buffer_len = len - pos;
        memcpy(ctx->buffer, data + pos, ctx->buffer_len);
    }
}

static void sha256_final(sha256_ctx_t * ctx, uint8_t out[THERMOSEAL_SHA256_BYTES])
{
    ctx->buffer[ctx->buffer_len++] = 0x80U;
    if (ctx->buffer_len > 56U)
    {
        memset(ctx->buffer + ctx->buffer_len, 0, 64U - ctx->buffer_len);
        sha256_transform(ctx, ctx->buffer);
        ctx->buffer_len = 0U;
    }
    memset(ctx->buffer + ctx->buffer_len, 0, 56U - ctx->buffer_len);
    store_be32(ctx->buffer + 56U, (uint32_t) (ctx->total_bits >> 32U));
    store_be32(ctx->buffer + 60U, (uint32_t) ctx->total_bits);
    sha256_transform(ctx, ctx->buffer);

    for (unsigned int i = 0U; i < 8U; ++i)
    {
        store_be32(out + (4U * i), ctx->state[i]);
    }
    memset(ctx, 0, sizeof(*ctx));
}

void thermoseal_sha256(
    const uint8_t * data,
    size_t length,
    uint8_t out_digest[THERMOSEAL_SHA256_BYTES])
{
    sha256_ctx_t ctx;
    sha256_init(&ctx);
    sha256_update(&ctx, data, length);
    sha256_final(&ctx, out_digest);
}

static void hmac_hash_pad_block(
    sha256_ctx_t * ctx,
    const uint8_t * eff_key,
    size_t eff_len,
    uint8_t pad_byte)
{
    sha256_init(ctx);
    for (size_t i = 0U; i < 64U; ++i)
    {
        uint8_t kb = ((NULL != eff_key) && (i < eff_len)) ? eff_key[i] : 0U;
        ctx->buffer[i] = (uint8_t) (kb ^ pad_byte);
    }
    ctx->total_bits = 512U;
    sha256_transform(ctx, ctx->buffer);
    memset(ctx->buffer, 0, sizeof(ctx->buffer));
}

void thermoseal_hmac_sha256(
    const uint8_t * key,
    size_t key_length,
    const uint8_t * data,
    size_t data_length,
    uint8_t out_mac[THERMOSEAL_SHA256_BYTES])
{
    uint8_t key_digest[THERMOSEAL_SHA256_BYTES];
    sha256_ctx_t ctx;
    const uint8_t * eff_key = key;
    size_t eff_len = key_length;

    if ((NULL != key) && (key_length > 64U))
    {
        /* Reuse the existing SHA-256 context so long keys never nest a second 128 B context. */
        sha256_init(&ctx);
        sha256_update(&ctx, key, key_length);
        sha256_final(&ctx, key_digest);
        eff_key = key_digest;
        eff_len = sizeof(key_digest);
    }
    else if (NULL == key)
    {
        eff_len = 0U;
    }

    hmac_hash_pad_block(&ctx, eff_key, eff_len, 0x36U);
    sha256_update(&ctx, data, data_length);
    sha256_final(&ctx, out_mac);

    hmac_hash_pad_block(&ctx, eff_key, eff_len, 0x5CU);
    sha256_update(&ctx, out_mac, THERMOSEAL_SHA256_BYTES);
    sha256_final(&ctx, out_mac);

    memset(key_digest, 0, sizeof(key_digest));
}

bool thermoseal_ct_equal(const uint8_t * a, const uint8_t * b, size_t length)
{
    if ((NULL == a) || (NULL == b))
    {
        return false;
    }
    uint8_t diff = 0U;
    for (size_t i = 0U; i < length; ++i)
    {
        diff |= (uint8_t) (a[i] ^ b[i]);
    }
    return 0U == diff;
}
