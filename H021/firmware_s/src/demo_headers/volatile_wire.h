#ifndef TS_VOLATILE_WIRE_H
#define TS_VOLATILE_WIRE_H
#include <stdint.h>
#include <stddef.h>
#define TSU_COUNT 96U
#define TSU_INTERVAL_US 500000U
#define TSU_HEADER 24U
#define TSU_BYTES (TSU_HEADER + TSU_COUNT * 6U)
#define TSE_BYTES 24U
#define TSF_BYTES 16U
#define TSU_VERSION 0x00030001U
/* Explicit unsigned, unauthenticated, volatile-only protocol. Not TSW2. */
static inline void tsu16(uint8_t *p, uint16_t v) {p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
static inline void tsu32(uint8_t *p, uint32_t v) {tsu16(p,(uint16_t)v);tsu16(p+2,(uint16_t)(v>>16));}
static inline void tsu_header(uint8_t *p,uint32_t seq,uint32_t challenge,uint16_t flags) {
 p[0]='T';p[1]='S';p[2]='U';p[3]='1';tsu32(p+4,seq);tsu32(p+8,challenge);tsu32(p+12,TSU_INTERVAL_US);tsu16(p+16,TSU_COUNT);tsu16(p+18,flags);tsu32(p+20,0U);
}
static inline int tsu_sample(uint8_t *p,unsigned i,uint16_t cmd,uint16_t a0,uint16_t a1) {
 if(i>=TSU_COUNT || cmd>4095U || a0>=4095U || !a1 || a1>=a0) return 0;
 p+=TSU_HEADER+i*6U;tsu16(p,cmd);tsu16(p+2,a0);tsu16(p+4,a1);return 1;
}
static inline uint8_t hs_crc(const uint8_t *p) {
 uint8_t crc=0xffU;for(unsigned i=0;i<4;i++){crc^=p[i];for(unsigned k=0;k<8;k++) crc=(uint8_t)((crc<<1)^((crc&0x80U)?0x1dU:0U));}return crc;
}
static inline int hs_decode(const uint8_t *p,int32_t *mc,uint32_t *mrh) {
 if((p[0]&0xc0U)||(p[2]&0xc0U)||hs_crc(p)!=p[4])return 0;
 uint32_t rh=((uint32_t)p[0]<<8)|p[1], t=((uint32_t)p[2]<<8)|p[3];
 *mrh=(rh*100000U+8191U)/16383U;*mc=(int32_t)((t*165000U+8191U)/16383U)-40000;return 1;
}
#endif
