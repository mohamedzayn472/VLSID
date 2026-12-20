#include "net_core.h"
/* Only validated IPv4 octets, ports and record lengths, at most five digits. */
static char *decimal(char *p,unsigned n){
 char digits[10];
 unsigned count=0;
 do{digits[count++]=(char)('0'+n%10U);n/=10U;}while(n);
 while(count)*p++=digits[--count];
 return p;
}
static char *peer_text(char *p,const uint8_t ip[4],unsigned port){
 for(unsigned i=0;i<4;i++){
  p=decimal(p,ip[i]);*p++=i==3?',':'.';
 }
 return decimal(p,port);
}
#include <string.h>
#ifdef _RA_TZ_NONSECURE
#include "sci9_transport.h"
#endif
#define RX_CAP 1024U
/* Maximum header 13 bytes, 658 hex-encoded bytes (1316 chars) and one newline = 1330 bytes. */
typedef char tx_capacity_check[sizeof(((net_session *)0)->tx)>=1330U?1:-1];
static int fail(net_session *s){s->ready=0;s->failed=1;return -1;}
void net_invalidate(net_session *s){if(s) (void)fail(s);}
static int exchange(net_session *s,const uint8_t *tx,size_t n,char rx[RX_CAP],unsigned timeout){
#ifdef _RA_TZ_NONSECURE
 /* The fixed transport always writes a bounded, NUL-terminated response on success. */
 if(sci9_exchange(s->ctx,tx,n,rx,RX_CAP,timeout))return fail(s);
#else
 memset(rx,0,RX_CAP);
 if(!s->exchange || s->exchange(s->ctx,tx,n,rx,RX_CAP,timeout)!=0 || !memchr(rx,0,RX_CAP))return fail(s);
#endif
 return 0;
}
/* Strict ASCII lines, no blank mid-line tricks. Adapter must reject embedded NUL
 * and any unsolicited binary RX before returning a NUL-terminated transcript. */
static char *line(char **cursor){
 char *p=*cursor;while(*p=='\r'||*p=='\n')++p;if(!*p){*cursor=p;return NULL;}
 char *q=p;while(*q && *q!='\r' && *q!='\n')++q;
 if(*q)*q++=0;
 *cursor=q;return p;
}
static int exact_ok(char *rx){char *p=rx,*l=line(&p);return l && !strcmp(l,"OK") && !line(&p);}
static int at_boot_ok(char *rx){
 char *p=rx,*l;
 while((l=line(&p))){
  if(!strcmp(l,"OK"))return !line(&p);
  if(l[0]!='+')return 0;
 }
 return 0;
}
static int wifi_ok(char *rx){
 char *p=rx,*l;int sta=0,completed=0,ok=0;
 while((l=line(&p))){
  if(ok)return 0;
  if(!strcmp(l,"+WFSTAT:sta0") && !sta){sta=1;continue;}
  if(!sta)return 0;
  if(!strcmp(l,"wpa_state=COMPLETED") && !completed){completed=1;continue;}
  if(!strcmp(l,"OK")){ok=1;continue;}
  /* Standalone: accept status lines between +WFSTAT:sta0 and OK. */
 }
 return sta&&completed&&ok;
}
static int cid_ok(char *rx,unsigned *cid){
 char *p=rx,*l;int got=0,ok=0;
 while((l=line(&p))){
  if(!strcmp(l,"OK")&&!ok){ok=1;continue;}
  if(!got && strlen(l)==7 && !strncmp(l,"+TRTC:",6) && l[6]>='0' && l[6]<='7' && l[6]!='0' && l[6]!='2') {*cid=(unsigned)(l[6]-'0');got=1;continue;}
  return 0;
 }return got&&ok;
}
static void best_effort_cleanup(net_session *s,char rx[RX_CAP]){
#ifdef _RA_TZ_NONSECURE
 if(sci9_exchange(s->ctx,(const uint8_t*)"AT+TRTRM=0\r\n",12,rx,RX_CAP,2000)!=0){sci9_reset(s->ctx);}
#else
 memset(rx,0,RX_CAP);
 if(s->exchange){(void)s->exchange(s->ctx,(const uint8_t*)"AT+TRTRM=0\r\n",12,rx,RX_CAP,2000);}
#endif
}
static int endpoint_ok(char *rx,unsigned cid,const uint8_t ip[4],unsigned port){
 /* 14 prefix + 15 IPv4 + comma + 5 port + comma = 36 bytes maximum. */
 char expected[40]="+TRPALL:0,TCP,";
 expected[8]=(char)('0'+cid);
 char *end=peer_text(expected+14,ip,port);
 *end++=',';
 size_t n=(size_t)(end-expected);
 char *p=rx,*l=line(&p);if(!l||strncmp(l,expected,(size_t)n))return 0;
 char *q=l+n;unsigned local=0;unsigned digits=0;while(*q){if(*q<'0'||*q>'9'||++digits>5)return 0;local=local*10U+(unsigned)(*q++-'0');}
 if(!local||local>65535U)return 0;
 /* Exclusive test radio: any additional session is a failure. */
 l=line(&p);return l&&!strcmp(l,"OK")&&!line(&p);
}
int net_open(net_session *s,const uint8_t ip[4],unsigned port){
 if(!s||s->failed||s->ready||!ip||!port||port>65535U)return -1;
 if(ip[0]==0||ip[0]==127||ip[0]>=224)return -1;
 char *rx=s->rx; char *cmd=(char*)s->tx;unsigned cid=0;
 if(exchange(s,(const uint8_t*)"AT\r\n",4,rx,2000)||!at_boot_ok(rx))return fail(s);
 if(exchange(s,(const uint8_t*)"AT+WFSTAT\r\n",11,rx,5000)||!wifi_ok(rx))return fail(s);
 /* Best-effort cleanup of any stale TCP CID left from a prior session/reset without latching failed=1. */
 best_effort_cleanup(s,rx);
 memcpy(cmd,"AT+TRTC=",8);
 char *end=peer_text(cmd+8,ip,port);
 *end++='\r';*end++='\n';
 size_t n=(size_t)(end-cmd);
 if(exchange(s,(const uint8_t*)cmd,(size_t)n,rx,30000)||!cid_ok(rx,&cid))return fail(s);
 if(exchange(s,(const uint8_t*)"AT+TRPALL\r\n",11,rx,5000)||!endpoint_ok(rx,cid,ip,port))return fail(s);
 s->cid=cid;s->ready=1;return 0;
}
static int record_ok(const uint8_t *p,size_t n){
 if(!p||n<6||n>658||((size_t)p[0]|((size_t)p[1]<<8))!=n-2)return 0;
 return (n==658&&!memcmp(p+2,"TSA2",4))||(n==82&&!memcmp(p+2,"TSF2",4));
}
int net_send(net_session *s,const uint8_t *p,size_t n){
 if(!s||s->failed||!s->ready||s->cid>7U||!record_ok(p,n))return -1;
 uint8_t *tx=s->tx;char *rx=s->rx;static const char hex[]="0123456789abcdef";
 tx[0]=27;tx[1]='S';tx[2]=(uint8_t)('0'+s->cid);
 char *end=decimal((char*)tx+3,(unsigned)(2*n+1));
 memcpy(end,",0,0,",5);
 size_t h=(size_t)(end-(char*)tx)+5;
 for(size_t i=0;i<n;i++){tx[(size_t)h+2*i]=(uint8_t)hex[p[i]>>4];tx[(size_t)h+2*i+1]=(uint8_t)hex[p[i]&15];}
 tx[(size_t)h+2*n]='\n';
 if(exchange(s,tx,(size_t)h+2*n+1,rx,5000)||!exact_ok(rx))return fail(s);
 return 0;
}
int net_close(net_session *s){
 if(!s||s->failed||!s->ready)return -1;
 memcpy(s->tx,"AT+TRTRM=0\r\n",12);
 s->tx[9]=(uint8_t)('0'+s->cid);
 if(exchange(s,s->tx,12,s->rx,5000)||!exact_ok(s->rx))return fail(s);
 s->ready=0;return 0;
}

void net_reset(net_session *s){if(s){s->ready=0;s->failed=0;s->cid=0;}}
