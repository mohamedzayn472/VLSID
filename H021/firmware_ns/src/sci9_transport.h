#ifndef SCI9_TRANSPORT_H
#define SCI9_TRANSPORT_H
#include <stddef.h>
#include <stdint.h>
typedef struct {
 void *ctx;
 uint32_t (*enter)(void *);
 void (*leave)(void *,uint32_t);
 uint32_t (*now_ms)(void *);
 void (*wait)(void *);
 int (*write)(void *,const uint8_t *,size_t);
} sci9_ops;
typedef struct {
 sci9_ops op;
 volatile unsigned active, failed, done;
 volatile size_t used;
 char bytes[1024];
} sci9_transport;
void sci9_reset(sci9_transport *);
void sci9_rx(sci9_transport *,uint32_t);
void sci9_tx_done(sci9_transport *);
void sci9_error(sci9_transport *);
int sci9_exchange(void *,const uint8_t *,size_t,char *,size_t,unsigned);
#endif
