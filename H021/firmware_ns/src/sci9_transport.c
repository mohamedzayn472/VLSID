#include "sci9_transport.h"
#include "h020_net_config.h"
#include <string.h>
#define QUIET_MS 200U
#ifdef _RA_TZ_NONSECURE
#include "hal_data.h"
#include "sci9_clock.h"
static uint32_t enter(void *p){(void)p;uint32_t k=__get_PRIMASK();__disable_irq();return k;}
static void leave(void *p,uint32_t k){(void)p;__set_PRIMASK(k);}
static uint32_t now_ms(void *p){(void)p;return sci9_now_ms();}
static void wait_ms(void *p){(void)p;R_BSP_SoftwareDelay(1U,BSP_DELAY_UNITS_MILLISECONDS);}
static int write_uart(void *p,const uint8_t *b,size_t n){(void)p;return g_net_uart9.p_api->write(g_net_uart9.p_ctrl,b,(uint32_t)n)!=FSP_SUCCESS;}
static const sci9_ops fixed_ops={NULL,enter,leave,now_ms,wait_ms,write_uart};
static const sci9_ops *ops(sci9_transport *s){(void)s;return &fixed_ops;}
#else
static const sci9_ops *ops(sci9_transport *s){return &s->op;}
#endif
static uint32_t lock(sci9_transport *s){return ops(s)->enter(ops(s)->ctx);}
static void unlock(sci9_transport *s,uint32_t k){ops(s)->leave(ops(s)->ctx,k);}
void sci9_reset(sci9_transport *s){
 uint32_t k=lock(s);
 s->active=0;s->failed=0;s->done=0;s->used=0;
 unlock(s,k);
}
void sci9_rx(sci9_transport *s,uint32_t c){
 uint32_t k=lock(s);
 if(!s->active){
#if !THERMOSEAL_STANDALONE_WIFI
  s->failed=1;
#endif
 } else if(s->used>=sizeof s->bytes-1 || (c!=13 && c!=10 && (c<32 || c>126))){
  s->failed=1;
 } else if(!s->failed){
  s->bytes[s->used++]=(char)c;
 }
 unlock(s,k);
}
void sci9_tx_done(sci9_transport *s){uint32_t k=lock(s);if(!s->active||s->done)s->failed=1;else s->done=1;unlock(s,k);}
void sci9_error(sci9_transport *s){uint32_t k=lock(s);if(s->active)s->failed=1;unlock(s,k);}
static int terminal(const char *b,size_t n,int cid){
 if(!n||b[n-1]!='\n')return 0;
 int ok=0,got=0,err=0;
 for(size_t i=0;i<n;){size_t j=i;while(j<n&&b[j]!='\r'&&b[j]!='\n')++j;
  if(j-i==2&&!memcmp(b+i,"OK",2))ok=1;
  if((j-i==5&&!memcmp(b+i,"ERROR",5))||(j-i>=6&&!memcmp(b+i,"ERROR:",6)))err=1;
  if(j-i==7&&!memcmp(b+i,"+TRTC:",6))got=1;
  i=j+1;
 }return (ok||err)&&(!cid||got||err);
}
int sci9_exchange(void *ctx,const uint8_t *tx,size_t n,char *rx,size_t cap,unsigned timeout){
 sci9_transport *s=ctx;
 if(!s||!tx||!n||!rx||cap<2||timeout<=QUIET_MS||timeout>30000)return -1;
 uint32_t k=lock(s);
 if(s->active||s->failed){unlock(s,k);return -1;}
 s->active=1;s->used=0;s->done=0;
 uint32_t start=ops(s)->now_ms(ops(s)->ctx),changed=start;
 unlock(s,k);
 if(ops(s)->write(ops(s)->ctx,tx,n))goto fail;
 size_t prev=0;
 int cid=n>=8&&!memcmp(tx,"AT+TRTC=",8);
 for(unsigned polls=0;polls<timeout+1000U;polls++){
  uint32_t now=ops(s)->now_ms(ops(s)->ctx);
  k=lock(s);size_t used=s->used;
  if(s->failed || used>=cap || (uint32_t)(now-start)>=timeout){unlock(s,k);goto fail;}
  if(used!=prev){prev=used;changed=now;}
  if(s->done && (uint32_t)(now-changed)>=QUIET_MS && terminal(s->bytes,used,cid)){
   memcpy(rx,s->bytes,used);rx[used]=0;s->active=0;unlock(s,k);return 0;
  }
  unlock(s,k);ops(s)->wait(ops(s)->ctx);
 }
fail:
 k=lock(s);s->failed=1;s->active=0;unlock(s,k);return -1;
}
