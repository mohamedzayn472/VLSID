#ifndef NET_CORE_H
#define NET_CORE_H
#include <stddef.h>
#include <stdint.h>
typedef int (*net_exchange)(void *ctx, const uint8_t *tx, size_t n,
                           char *rx, size_t cap, unsigned timeout_ms);
typedef struct {
 net_exchange exchange; void *ctx; unsigned cid; int ready, failed;
 char rx[1024]; uint8_t tx[1400];
} net_session;
int net_open(net_session *s, const uint8_t ip[4], unsigned port);
int net_send(net_session *s, const uint8_t *p, size_t n);
int net_close(net_session *s);
void net_invalidate(net_session *s);
void net_reset(net_session *s);
#endif
