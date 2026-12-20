/* Standalone-capable H020 review candidate: no hardcoded Wi-Fi credentials. */
#include "hal_data.h"
#include "volatile_wire.h"
#include "h020_net_config.h"
#include <string.h>
int r2_env_measure(int32_t *mc,uint32_t *mrh);
int r2_net_send(const uint8_t *p,size_t n);
static volatile uint32_t env_event;
static uint8_t env_command=0xf5U,env_bytes[5];
void r2_env_event(i2c_master_callback_args_t *a){if(a)env_event=(uint32_t)a->event+1U;}
static int wait_env(uint32_t wanted){for(unsigned i=0;i<100U;i++){if(env_event)return env_event==wanted+1U;R_BSP_SoftwareDelay(1U,BSP_DELAY_UNITS_MILLISECONDS);}return 0;}
int r2_env_measure(int32_t *mc,uint32_t *mrh){
 *mc=0;*mrh=0;
 const i2c_master_api_t *api=g_env_i2c0.p_api;
 if(api->open(g_env_i2c0.p_ctrl,g_env_i2c0.p_cfg)!=FSP_SUCCESS)return -2;
 env_event=0;int ok=api->write(g_env_i2c0.p_ctrl,&env_command,1U,false)==FSP_SUCCESS && wait_env(I2C_MASTER_EVENT_TX_COMPLETE);
 if(ok){R_BSP_SoftwareDelay(10U,BSP_DELAY_UNITS_MILLISECONDS);env_event=0;
  ok=api->read(g_env_i2c0.p_ctrl,env_bytes,sizeof env_bytes,false)==FSP_SUCCESS && wait_env(I2C_MASTER_EVENT_RX_COMPLETE);}
 if(!ok){(void)api->abort(g_env_i2c0.p_ctrl);}
 if(api->close(g_env_i2c0.p_ctrl)!=FSP_SUCCESS)return -3;
 return ok && hs_decode(env_bytes,mc,mrh)?0:-4;
}

#include "sci9_clock.h"
#include "sci9_fsp.inc"
volatile uint8_t g_r2_peer_ip[4]={H020_PEER_IP_0,H020_PEER_IP_1,H020_PEER_IP_2,H020_PEER_IP_3};
volatile uint16_t g_r2_peer_port=H020_PEER_PORT;
static uint8_t initialized;
static int stop_net(void){
 net_reset(&session);
 if(initialized){
  (void)g_net_uart9.p_api->communicationAbort(g_net_uart9.p_ctrl,UART_DIR_TX);
  (void)g_net_uart9.p_api->close(g_net_uart9.p_ctrl);
  initialized=0;
 }
 sci9_reset(&sci9);
 return -1;
}
int r2_net_send(const uint8_t *p,size_t n){
 if(__get_IPSR() || __get_PRIMASK())return -1;
 if(!initialized){
  uint8_t ip[4];for(unsigned i=0;i<4;i++)ip[i]=g_r2_peer_ip[i];
  unsigned port=g_r2_peer_port;
  prepare_sci9();
  sci9_reset(&sci9);
  net_reset(&session);
  if(sci9_clock_init())return stop_net();
  if(g_net_uart9.p_api->open(g_net_uart9.p_ctrl,g_net_uart9.p_cfg)!=FSP_SUCCESS)return stop_net();
  initialized=1;
  if(net_open(&session,ip,port))return stop_net();
 }
 if(sci9.failed || net_send(&session,p,n))return stop_net();
 return 0;
}
