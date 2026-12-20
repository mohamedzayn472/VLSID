#ifndef H020_NET_CONFIG_H
#define H020_NET_CONFIG_H

#ifndef THERMOSEAL_STANDALONE_WIFI
#define THERMOSEAL_STANDALONE_WIFI 1
#endif

/* Default Ubuntu hotspot receiver endpoint (no Wi-Fi credentials stored). */
#define H020_PEER_IP_0 10U
#define H020_PEER_IP_1 42U
#define H020_PEER_IP_2 0U
#define H020_PEER_IP_3 1U
#define H020_PEER_PORT 5000U

/* H021 Rev 2: 5000 ms cold-boot settle + 500 ms cooldown (~2.5 s cadence with 1.92 s acquisition). */
#define H020_BOOT_SETTLE_MS 5000U
#define H020_COOLDOWN_MS    500U

#endif
