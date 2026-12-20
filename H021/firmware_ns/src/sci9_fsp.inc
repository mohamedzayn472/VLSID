/* One static session, bound to the SCI9 transport before UART open. */
#include "sci9_transport.h"
#include "net_core.h"
static sci9_transport sci9;
static net_session session;
static void prepare_sci9(void){
 session.ctx=&sci9;
}
void r2_net_event(uart_callback_args_t *a){
 if(!a){sci9_error(&sci9);return;}
 switch(a->event){
 case UART_EVENT_RX_CHAR:sci9_rx(&sci9,a->data);break;
 case UART_EVENT_TX_COMPLETE:sci9_tx_done(&sci9);break;
 case UART_EVENT_TX_DATA_EMPTY:break;
 default:sci9_error(&sci9);break;
 }
}
